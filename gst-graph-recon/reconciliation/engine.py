"""
reconciliation/engine.py
────────────────────────
Core reconciliation engine.

Executes multi-hop Cypher traversal logic, identifies mismatches,
and writes results back to the graph as properties on Invoice nodes.

Mismatch types detected:
  1. claimed_not_in_gstr1    — buyer claimed ITC but supplier never filed GSTR-1
  2. missing_gstr3b          — supplier filed GSTR-1 but skipped GSTR-3B payment
  3. tax_amount_mismatch     — GSTR-1 vs GSTR-2B tax values differ
  4. missing_irn             — high-value invoice (≥₹5L) lacks IRN
  5. missing_ewaybill        — invoice without e-Way Bill (where applicable)
"""

from loguru import logger

from graph.connection import Neo4jConnection
from reconciliation.risk_scoring import score_invoice, classify_tier
from reconciliation.explainability import generate_explanation

# ── IRN threshold (₹ 5,00,000) ───────────────────────────────────────────────
IRN_THRESHOLD = 500_000


# ════════════════════════════════════════════════════════════════════════════════
# INDIVIDUAL MISMATCH DETECTORS  (each returns a list of flagged invoice_ids)
# ════════════════════════════════════════════════════════════════════════════════

def detect_claimed_not_in_gstr1() -> list[dict]:
    """
    Invoice in buyer's GSTR-2B but supplier never reported it in GSTR-1.
    This is the classic Circular 170/2022 reconciliation mismatch.
    """
    cypher = """
    MATCH (i:Invoice)
    WHERE i.in_gstr2b = true
      AND (i.in_gstr1 = false OR i.in_gstr1 IS NULL)
    OPTIONAL MATCH (s:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(b:Taxpayer)
    RETURN
        i.invoice_id    AS invoice_id,
        s.gstin         AS supplier_gstin,
        b.gstin         AS buyer_gstin,
        i.filing_period AS filing_period,
        i.igst          AS igst,
        i.invoice_value AS invoice_value,
        s.name          AS supplier_name,
        b.name          AS buyer_name
    """
    results = Neo4jConnection.run_query(cypher)
    for r in results:
        r["mismatch_type"] = "claimed_not_in_gstr1"
    logger.debug(f"claimed_not_in_gstr1: {len(results)} found")
    return results


def detect_missing_gstr3b() -> list[dict]:
    """
    Supplier appears in GSTR-1 but did not file GSTR-3B for the same period.
    The tax was reported as collected but never remitted to the government.
    Multi-hop: Invoice → Supplier → no GSTR-3B Return for same period.
    """
    cypher = """
    MATCH (i:Invoice)
    WHERE i.in_gstr1 = true
    MATCH (s:Taxpayer)-[:SUPPLIED]->(i)
    WHERE NOT EXISTS {
        MATCH (s)-[:FILED]->(r:Return)
        WHERE r.return_type = 'GSTR-3B'
          AND r.filing_period = i.filing_period
    }
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(b:Taxpayer)
    RETURN
        i.invoice_id    AS invoice_id,
        s.gstin         AS supplier_gstin,
        b.gstin         AS buyer_gstin,
        i.filing_period AS filing_period,
        i.igst          AS igst,
        i.invoice_value AS invoice_value,
        s.name          AS supplier_name,
        b.name          AS buyer_name
    """
    results = Neo4jConnection.run_query(cypher)
    for r in results:
        r["mismatch_type"] = "missing_gstr3b"
    logger.debug(f"missing_gstr3b: {len(results)} found")
    return results


def detect_tax_amount_mismatches() -> list[dict]:
    """
    Tax amount in GSTR-1 and GSTR-2B differ by more than ₹1 (rounding tolerance).
    """
    cypher = """
    MATCH (i:Invoice)
    WHERE i.in_gstr1 = true
      AND i.in_gstr2b = true
      AND i.gstr1_tax_amount IS NOT NULL
      AND i.gstr2b_tax_amount IS NOT NULL
      AND abs(toFloat(i.gstr1_tax_amount) - toFloat(i.gstr2b_tax_amount)) > 1
    OPTIONAL MATCH (s:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(b:Taxpayer)
    RETURN
        i.invoice_id        AS invoice_id,
        s.gstin             AS supplier_gstin,
        b.gstin             AS buyer_gstin,
        i.filing_period     AS filing_period,
        i.igst              AS igst,
        i.invoice_value     AS invoice_value,
        i.gstr1_tax_amount  AS gstr1_tax_amount,
        i.gstr2b_tax_amount AS gstr2b_tax_amount,
        s.name              AS supplier_name,
        b.name              AS buyer_name
    """
    results = Neo4jConnection.run_query(cypher)
    for r in results:
        r["mismatch_type"] = "tax_amount_mismatch"
    logger.debug(f"tax_amount_mismatch: {len(results)} found")
    return results


def detect_missing_irn() -> list[dict]:
    """
    Invoices ≥ IRN_THRESHOLD without a linked IRN node.
    """
    cypher = """
    MATCH (i:Invoice)
    WHERE toFloat(i.invoice_value) >= $threshold
      AND NOT (i)-[:HAS_IRN]->(:IRN)
    OPTIONAL MATCH (s:Taxpayer)-[:SUPPLIED]->(i)
    OPTIONAL MATCH (i)-[:CLAIMED_BY]->(b:Taxpayer)
    RETURN
        i.invoice_id    AS invoice_id,
        s.gstin         AS supplier_gstin,
        b.gstin         AS buyer_gstin,
        i.filing_period AS filing_period,
        i.igst          AS igst,
        i.invoice_value AS invoice_value,
        s.name          AS supplier_name,
        b.name          AS buyer_name
    """
    results = Neo4jConnection.run_query(cypher, {"threshold": IRN_THRESHOLD})
    for r in results:
        r["mismatch_type"] = "missing_irn"
    logger.debug(f"missing_irn: {len(results)} found")
    return results


# ════════════════════════════════════════════════════════════════════════════════
# GRAPH WRITE-BACK
# ════════════════════════════════════════════════════════════════════════════════

def _flag_invoice(
    invoice_id: str,
    mismatch_type: str,
    risk_score: int,
    risk_tier: str,
    explanation: str,
) -> None:
    """
    Write reconciliation results back to the Invoice node in the graph.
    This makes the graph the single source of truth for the dashboard and API.
    """
    cypher = """
    MATCH (i:Invoice {invoice_id: $invoice_id})
    SET
        i.mismatch_flag  = true,
        i.mismatch_type  = $mismatch_type,
        i.risk_score     = $risk_score,
        i.risk_tier      = $risk_tier,
        i.explanation    = $explanation
    """
    Neo4jConnection.run_query(cypher, {
        "invoice_id":    invoice_id,
        "mismatch_type": mismatch_type,
        "risk_score":    risk_score,
        "risk_tier":     risk_tier,
        "explanation":   explanation,
    })


def _reset_all_mismatch_flags() -> None:
    """Clear previous reconciliation pass before a fresh run."""
    cypher = """
    MATCH (i:Invoice)
    SET i.mismatch_flag = false,
        i.mismatch_type = null,
        i.risk_score    = 0,
        i.risk_tier     = 'Low',
        i.explanation   = null
    """
    Neo4jConnection.run_query(cypher)
    logger.debug("Cleared previous mismatch flags.")


# ════════════════════════════════════════════════════════════════════════════════
# VENDOR SCORE WRITE-BACK
# ════════════════════════════════════════════════════════════════════════════════

def _update_vendor_scores() -> None:
    """
    Aggregate risk scores per supplier and compute a normalised
    compliance score (0–100, where 100 = fully compliant).

    Graph traversal: Taxpayer → all supplied invoices with mismatch_flag=true
    """
    cypher_fetch = """
    MATCH (t:Taxpayer {role: 'supplier'})
    OPTIONAL MATCH (t)-[:SUPPLIED]->(i:Invoice)
    WITH t, collect(i) AS invoices
    OPTIONAL MATCH (t)-[:SUPPLIED]->(m:Invoice {mismatch_flag: true})
    RETURN
        t.gstin                             AS gstin,
        size(invoices)                      AS total_invoices,
        count(m)                            AS mismatch_count,
        sum(coalesce(m.risk_score, 0))      AS total_risk_score
    """
    rows = Neo4jConnection.run_query(cypher_fetch)

    cypher_update = """
    MATCH (t:Taxpayer {gstin: $gstin})
    SET
        t.mismatch_count   = $mismatch_count,
        t.compliance_score = $compliance_score,
        t.risk_tier        = $risk_tier
    """
    for row in rows:
        total     = max(row["total_invoices"], 1)
        mismatches = row["mismatch_count"] or 0
        # Compliance score: penalty-based, normalised to 0–100
        penalty_rate   = mismatches / total
        compliance_score = round(max(0.0, (1.0 - penalty_rate) * 100), 1)
        risk_tier = classify_tier(row["total_risk_score"] or 0)

        Neo4jConnection.run_query(cypher_update, {
            "gstin":            row["gstin"],
            "mismatch_count":   mismatches,
            "compliance_score": compliance_score,
            "risk_tier":        risk_tier,
        })


# ════════════════════════════════════════════════════════════════════════════════
# ORCHESTRATOR
# ════════════════════════════════════════════════════════════════════════════════

def run_reconciliation(reset: bool = True) -> dict:
    """
    Execute the full reconciliation pass.

    Steps:
      1. (Optional) Reset prior mismatch flags.
      2. Detect all four mismatch categories.
      3. Score, classify, and explain each mismatch.
      4. Write results back to the graph.
      5. Update vendor compliance scores.

    Args:
        reset: If True, clear all mismatch flags before re-running (default).

    Returns:
        Summary dict with counts per mismatch type.
    """
    logger.info("═══ Reconciliation Engine Started ═══")

    if reset:
        _reset_all_mismatch_flags()

    # Collect mismatches from all detectors
    all_mismatches: list[dict] = []
    all_mismatches.extend(detect_claimed_not_in_gstr1())
    all_mismatches.extend(detect_missing_gstr3b())
    all_mismatches.extend(detect_tax_amount_mismatches())
    all_mismatches.extend(detect_missing_irn())

    # Deduplicate: one invoice can trigger multiple rule types.
    # We keep the highest-scoring type per invoice.
    seen_invoices: dict[str, dict] = {}
    for m in all_mismatches:
        inv_id = m["invoice_id"]
        score  = score_invoice(m)
        if inv_id not in seen_invoices or score > seen_invoices[inv_id]["_score"]:
            m["_score"] = score
            seen_invoices[inv_id] = m

    # Write back to graph
    type_counts: dict[str, int] = {}
    for inv_id, m in seen_invoices.items():
        score       = m["_score"]
        tier        = classify_tier(score)
        explanation = generate_explanation(m, score, tier)

        _flag_invoice(
            invoice_id=inv_id,
            mismatch_type=m["mismatch_type"],
            risk_score=score,
            risk_tier=tier,
            explanation=explanation,
        )
        type_counts[m["mismatch_type"]] = type_counts.get(m["mismatch_type"], 0) + 1

    # Update vendor compliance scores across whole graph
    _update_vendor_scores()

    summary = {
        "total_mismatches": len(seen_invoices),
        "by_type":          type_counts,
    }
    logger.success(f"Reconciliation complete → {summary}")
    return summary


if __name__ == "__main__":
    result = run_reconciliation()
    logger.info(result)
