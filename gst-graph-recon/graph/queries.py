"""
graph/queries.py
────────────────
Centralised repository of all Cypher queries used by the application.

Design principles:
  • No raw Cypher anywhere else in the codebase - it all lives here.
  • Queries are parameterized (never string-interpolated).
  • Each function returns plain Python dicts for easy JSON serialisation.
"""

from graph.connection import Neo4jConnection


# ════════════════════════════════════════════════════════════════════════════════
# SUMMARY QUERIES
# ════════════════════════════════════════════════════════════════════════════════

def get_graph_summary() -> dict:
    """High-level statistics about the graph."""
    cypher = """
    MATCH (i:Invoice) WITH count(i) AS total_invoices
    OPTIONAL MATCH (m:Invoice {mismatch_flag: true})
    WITH total_invoices, count(m) AS mismatch_count
    OPTIONAL MATCH (t:Taxpayer)
    RETURN total_invoices,
           mismatch_count,
           count(t) AS total_taxpayers
    """
    result = Neo4jConnection.run_query(cypher)
    return result[0] if result else {}


def get_itc_at_risk() -> dict:
    """Total ITC at risk from mismatched invoices."""
    cypher = """
    MATCH (i:Invoice)
    WHERE i.mismatch_flag = true
    RETURN
        count(i)                             AS mismatch_count,
        sum(coalesce(i.igst, 0) +
            coalesce(i.cgst, 0) +
            coalesce(i.sgst, 0))             AS total_itc_at_risk,
        sum(coalesce(i.invoice_value, 0))    AS total_invoice_value_at_risk
    """
    result = Neo4jConnection.run_query(cypher)
    return result[0] if result else {"mismatch_count": 0, "total_itc_at_risk": 0}


# ════════════════════════════════════════════════════════════════════════════════
# MISMATCH DETECTION QUERIES  (multi-hop traversal)
# ════════════════════════════════════════════════════════════════════════════════

def find_all_mismatches() -> list[dict]:
    """
    Retrieve all flagged mismatch invoices with their root-cause labels,
    involved GSTINs, risk score, and risk tier.
    """
    cypher = """
    MATCH (i:Invoice)
    WHERE i.mismatch_flag = true
    OPTIONAL MATCH (supplier:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(buyer:Taxpayer)
    RETURN
        i.invoice_id                AS invoice_id,
        i.invoice_value             AS invoice_value,
        i.taxable_value             AS taxable_value,
        i.igst                      AS igst,
        i.cgst                      AS cgst,
        i.sgst                      AS sgst,
        i.filing_period             AS filing_period,
        i.mismatch_type             AS mismatch_type,
        i.risk_score                AS risk_score,
        i.risk_tier                 AS risk_tier,
        supplier.gstin              AS supplier_gstin,
        supplier.name               AS supplier_name,
        buyer.gstin                 AS buyer_gstin,
        buyer.name                  AS buyer_name
    ORDER BY i.risk_score DESC
    """
    return Neo4jConnection.run_query(cypher)


def find_mismatches_by_tier(tier: str) -> list[dict]:
    """Return mismatches filtered by risk tier (High / Medium / Low)."""
    cypher = """
    MATCH (i:Invoice {risk_tier: $tier, mismatch_flag: true})
    OPTIONAL MATCH (supplier:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(buyer:Taxpayer)
    RETURN
        i.invoice_id    AS invoice_id,
        i.invoice_value AS invoice_value,
        i.taxable_value AS taxable_value,
        i.igst          AS igst,
        i.cgst          AS cgst,
        i.sgst          AS sgst,
        i.mismatch_type AS mismatch_type,
        i.risk_score    AS risk_score,
        i.risk_tier     AS risk_tier,
        supplier.gstin  AS supplier_gstin,
        supplier.name   AS supplier_name,
        buyer.gstin     AS buyer_gstin,
        buyer.name      AS buyer_name
    ORDER BY i.risk_score DESC
    """
    return Neo4jConnection.run_query(cypher, {"tier": tier})


def find_gstr1_not_gstr3b_mismatches() -> list[dict]:
    """
    Multi-hop: Supplier filed GSTR-1 but never filed GSTR-3B
    for the same period → ITC claim is unsupported.

    Traversal: Invoice → supplier GSTIN → Return(GSTR-1) but NO Return(GSTR-3B)
    """
    cypher = """
    MATCH (i:Invoice)<-[:SUPPLIED]-(supplier:Taxpayer)
    WHERE i.in_gstr1 = true
    AND NOT EXISTS {
        MATCH (supplier)-[:FILED]->(r:Return)
        WHERE r.return_type = 'GSTR-3B'
          AND r.filing_period = i.filing_period
    }
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(buyer:Taxpayer)
    RETURN
        i.invoice_id    AS invoice_id,
        i.invoice_value AS invoice_value,
        i.igst          AS igst,
        i.filing_period AS filing_period,
        supplier.gstin  AS supplier_gstin,
        buyer.gstin     AS buyer_gstin,
        'missing_gstr3b' AS mismatch_type
    """
    return Neo4jConnection.run_query(cypher)


def find_claimed_not_in_gstr1(filing_period: str | None = None) -> list[dict]:
    """
    Multi-hop: Invoice appears in buyer's GSTR-2B (ITC claimed)
    but supplier never filed GSTR-1 for that invoice.

    Traversal: Buyer → Invoice(claimed) → Supplier → no GSTR-1 Return
    """
    period_filter = "AND i.filing_period = $period" if filing_period else ""
    cypher = f"""
    MATCH (i:Invoice)
    WHERE i.in_gstr2b = true AND i.in_gstr1 = false
    {period_filter}
    OPTIONAL MATCH (supplier:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(buyer:Taxpayer)
    RETURN
        i.invoice_id    AS invoice_id,
        i.invoice_value AS invoice_value,
        i.igst          AS igst,
        i.filing_period AS filing_period,
        supplier.gstin  AS supplier_gstin,
        buyer.gstin     AS buyer_gstin,
        'claimed_not_in_gstr1' AS mismatch_type
    """
    params = {"period": filing_period} if filing_period else {}
    return Neo4jConnection.run_query(cypher, params)


def find_tax_amount_mismatches() -> list[dict]:
    """
    Detect invoices where the tax amount reported in GSTR-1 differs
    from the amount in the buyer's GSTR-2B.
    """
    cypher = """
    MATCH (i:Invoice)
    WHERE i.in_gstr1 = true
      AND i.in_gstr2b = true
      AND i.gstr1_tax_amount IS NOT NULL
      AND i.gstr2b_tax_amount IS NOT NULL
      AND abs(i.gstr1_tax_amount - i.gstr2b_tax_amount) > 1
    OPTIONAL MATCH (supplier:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(buyer:Taxpayer)
    RETURN
        i.invoice_id        AS invoice_id,
        i.invoice_value     AS invoice_value,
        i.gstr1_tax_amount  AS gstr1_tax_amount,
        i.gstr2b_tax_amount AS gstr2b_tax_amount,
        abs(i.gstr1_tax_amount - i.gstr2b_tax_amount) AS tax_diff,
        i.filing_period     AS filing_period,
        supplier.gstin      AS supplier_gstin,
        buyer.gstin         AS buyer_gstin,
        'tax_amount_mismatch' AS mismatch_type
    ORDER BY tax_diff DESC
    """
    return Neo4jConnection.run_query(cypher)


def find_missing_irn() -> list[dict]:
    """
    Invoices above the IRN threshold (₹5 lakh) without a linked IRN node.
    """
    cypher = """
    MATCH (i:Invoice)
    WHERE i.invoice_value >= 500000
      AND NOT (i)-[:HAS_IRN]->(:IRN)
    OPTIONAL MATCH (supplier:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(buyer:Taxpayer)
    RETURN
        i.invoice_id    AS invoice_id,
        i.invoice_value AS invoice_value,
        i.filing_period AS filing_period,
        supplier.gstin  AS supplier_gstin,
        buyer.gstin     AS buyer_gstin,
        'missing_irn'   AS mismatch_type
    """
    return Neo4jConnection.run_query(cypher)


# ════════════════════════════════════════════════════════════════════════════════
# VENDOR RISK QUERIES
# ════════════════════════════════════════════════════════════════════════════════

def get_all_vendor_risks() -> list[dict]:
    """
    Return enriched compliance risk profile for every supplier.
    Computes live counts from invoice graph — never stale node properties.
    Ordered by compliance_score ascending (worst first).
    """
    cypher = """
    MATCH (t:Taxpayer {role: 'supplier'})
    OPTIONAL MATCH (t)-[:SUPPLIED]->(i:Invoice)
    WITH t,
         count(i)                                                      AS total_invoices,
         sum(CASE WHEN i.mismatch_flag = true  THEN 1 ELSE 0 END)     AS mismatch_count,
         sum(CASE WHEN i.mismatch_flag = true
                  THEN coalesce(i.igst,0) + coalesce(i.cgst,0) + coalesce(i.sgst,0)
                  ELSE 0 END)                                          AS itc_at_risk,
         avg(CASE WHEN i.mismatch_flag = true
                  THEN coalesce(i.risk_score, 0) END)                  AS avg_risk_score
    RETURN
        t.gstin             AS gstin,
        t.name              AS name,
        t.compliance_score  AS compliance_score,
        t.risk_tier         AS risk_tier,
        total_invoices,
        mismatch_count,
        CASE WHEN total_invoices > 0
             THEN round(100.0 * mismatch_count / total_invoices, 1)
             ELSE 0.0 END   AS mismatch_rate,
        round(coalesce(itc_at_risk, 0.0), 2)  AS itc_at_risk,
        round(coalesce(avg_risk_score, 0.0), 1) AS avg_risk_score
    ORDER BY t.compliance_score ASC
    """
    return Neo4jConnection.run_query(cypher)


def get_vendor_risk_by_gstin(gstin: str) -> dict | None:
    """Return full vendor risk profile for a specific GSTIN."""
    cypher = """
    MATCH (t:Taxpayer {gstin: $gstin})
    OPTIONAL MATCH (t)-[:SUPPLIED]->(i:Invoice {mismatch_flag: true})
    RETURN
        t.gstin             AS gstin,
        t.name              AS name,
        t.role              AS role,
        t.compliance_score  AS compliance_score,
        t.mismatch_count    AS mismatch_count,
        t.risk_tier         AS risk_tier,
        collect({
            invoice_id:   i.invoice_id,
            mismatch_type: i.mismatch_type,
            risk_score:   i.risk_score,
            period:       i.filing_period
        }) AS mismatch_invoices
    """
    results = Neo4jConnection.run_query(cypher, {"gstin": gstin})
    return results[0] if results else None


# ════════════════════════════════════════════════════════════════════════════════
# AUDIT TRAIL (multi-hop path query)
# ════════════════════════════════════════════════════════════════════════════════

def get_audit_trail(invoice_id: str) -> dict | None:
    """
    Full multi-hop audit trail for a single invoice.

    Traversal path:
      Buyer → Invoice → Supplier → Returns (GSTR-1, GSTR-3B) → IRN → EWayBill
    """
    cypher = """
    MATCH (i:Invoice {invoice_id: $invoice_id})
    OPTIONAL MATCH (supplier:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(buyer:Taxpayer)
    OPTIONAL MATCH (i)-[:HAS_IRN]->(irn:IRN)
    OPTIONAL MATCH (i)-[:HAS_EWAY_BILL]->(ewb:EWayBill)
    OPTIONAL MATCH (supplier)-[:FILED]->(gstr1:Return {return_type: 'GSTR-1', filing_period: i.filing_period})
    OPTIONAL MATCH (supplier)-[:FILED]->(gstr3b:Return {return_type: 'GSTR-3B', filing_period: i.filing_period})

    RETURN
        i.invoice_id            AS invoice_id,
        i.invoice_date          AS invoice_date,
        i.invoice_value         AS invoice_value,
        i.taxable_value         AS taxable_value,
        i.igst                  AS igst,
        i.cgst                  AS cgst,
        i.sgst                  AS sgst,
        i.filing_period         AS filing_period,
        i.in_gstr1              AS in_gstr1,
        i.in_gstr2b             AS in_gstr2b,
        i.mismatch_flag         AS mismatch_flag,
        i.mismatch_type         AS mismatch_type,
        i.risk_score            AS risk_score,
        i.risk_tier             AS risk_tier,
        i.explanation           AS explanation,
        supplier.gstin          AS supplier_gstin,
        supplier.name           AS supplier_name,
        buyer.gstin             AS buyer_gstin,
        buyer.name              AS buyer_name,
        irn.irn                 AS irn,
        irn.irn_status          AS irn_status,
        ewb.ewb_number          AS ewb_number,
        ewb.ewb_status          AS ewb_status,
        gstr1.return_id         AS gstr1_return_id,
        gstr1.filing_date       AS gstr1_filing_date,
        gstr3b.return_id        AS gstr3b_return_id,
        gstr3b.filing_date      AS gstr3b_filing_date,
        gstr3b.total_igst       AS gstr3b_total_igst
    """
    results = Neo4jConnection.run_query(cypher, {"invoice_id": invoice_id})
    return results[0] if results else None


# ════════════════════════════════════════════════════════════════════════════════
# HELPER QUERIES
# ════════════════════════════════════════════════════════════════════════════════

def get_all_invoices(limit: int = 100) -> list[dict]:
    """Paginated list of all invoices."""
    cypher = """
    MATCH (i:Invoice)
    OPTIONAL MATCH (s:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(b:Taxpayer)
    RETURN
        i.invoice_id        AS invoice_id,
        i.invoice_value     AS invoice_value,
        i.igst              AS igst,
        i.filing_period     AS filing_period,
        i.mismatch_flag     AS mismatch_flag,
        i.risk_tier         AS risk_tier,
        s.gstin             AS supplier_gstin,
        b.gstin             AS buyer_gstin
    ORDER BY i.filing_period DESC, i.invoice_value DESC
    LIMIT $limit
    """
    return Neo4jConnection.run_query(cypher, {"limit": limit})


def get_risk_distribution() -> list[dict]:
    """Count of MISMATCHED invoices grouped by risk tier."""
    cypher = """
    MATCH (i:Invoice)
    WHERE i.mismatch_flag = true
    RETURN
        coalesce(i.risk_tier, 'Low') AS risk_level,
        count(i) AS count
    ORDER BY count DESC
    """
    return Neo4jConnection.run_query(cypher)

def get_matched_amount() -> float:
    """Sum of invoice values for non-mismatched invoices."""
    cypher = """
    MATCH (i:Invoice)
    WHERE (i.mismatch_flag = false OR i.mismatch_flag IS NULL)
    RETURN sum(coalesce(i.invoice_value, 0)) AS val
    """
    res = Neo4jConnection.run_query(cypher)
    return res[0]['val'] if res and res[0]['val'] else 0.0
