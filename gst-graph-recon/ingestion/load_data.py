"""
ingestion/load_data.py
──────────────────────
Idempotent data ingestion pipeline.

Reads all mock CSV files, builds the knowledge graph by MERGEing
nodes and relationships into Neo4j. Safe to re-run — duplicate
records are silently skipped due to MERGE semantics.

Node types created:
  Taxpayer · Invoice · Return · IRN · EWayBill

Relationships created:
  SUPPLIED        (Taxpayer → Invoice)      supplier sold this invoice
  CLAIMED_BY      (Invoice → Taxpayer)      buyer claims ITC
  FILED           (Taxpayer → Return)       taxpayer filed this return
  HAS_IRN         (Invoice → IRN)           invoice has electronic ref number
  HAS_EWAY_BILL   (Invoice → EWayBill)      invoice has transport document

Run:
    python -m ingestion.load_data
"""

import os
import sys
from pathlib import Path

import pandas as pd
from loguru import logger

# Allow running as a script from project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from graph.connection import Neo4jConnection
from graph.schema import apply_schema

# ── Paths ─────────────────────────────────────────────────────────────────────
DATA_DIR = Path(__file__).parent.parent / "data"

TAXPAYER_NAMES: dict[str, str] = {
    "27AABCU9603R1ZX": "Maharashtra Metals Pvt Ltd",
    "07AADCS0472N1Z1": "Delhi Tech Solutions",
    "33AAACR5055K1ZB": "Tamil Nadu Traders",
    "24AAACE2687R1ZB": "Gujarat Enterprises",
    "06ABCDE7890H1ZC": "Haryana Supplies Co",
    "22ABCDE3456H1ZA": "Chhattisgarh Forge",
    "15ABCDE6789I1ZB": "Mizoram Exports",
    "18ABCDE0123J1ZC": "Assam Agro Industries",
    "09ABCDE4567K1ZD": "Rajasthan Minerals",
    "12ABCDE8901L1ZE": "Himachal Timber",
    "29ABCDE1234F1ZA": "Karnataka Auto Parts",
    "19ABCDE5678G1ZB": "West Bengal Textile",
    "37ABCDE9012I1ZD": "Andhra Pharma Ltd",
}


# ════════════════════════════════════════════════════════════════════════════════
# HELPER UTILITIES
# ════════════════════════════════════════════════════════════════════════════════

def _safe_float(value, default: float = 0.0) -> float:
    """Convert value to float, returning default on failure."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_str(value, default: str = "") -> str:
    if pd.isna(value):
        return default
    return str(value).strip()


def _derive_role(gstin: str, gstr1_suppliers: set, gstr2b_buyers: set) -> str:
    if gstin in gstr1_suppliers and gstin in gstr2b_buyers:
        return "both"
    if gstin in gstr1_suppliers:
        return "supplier"
    return "buyer"


# ════════════════════════════════════════════════════════════════════════════════
# STAGE 1 — TAXPAYER NODES
# ════════════════════════════════════════════════════════════════════════════════

def ingest_taxpayers(gstr1_df: pd.DataFrame, gstr2b_df: pd.DataFrame) -> int:
    """MERGE Taxpayer nodes from all unique GSTINs in GSTR-1 and GSTR-2B."""
    supplier_gstins = set(gstr1_df["supplier_gstin"].unique())
    buyer_gstins = set(gstr2b_df["buyer_gstin"].unique())
    all_gstins = supplier_gstins | buyer_gstins

    cypher = """
    MERGE (t:Taxpayer {gstin: $gstin})
    SET
        t.name  = $name,
        t.role  = $role
    """
    count = 0
    for gstin in all_gstins:
        role = _derive_role(gstin, supplier_gstins, buyer_gstins)
        name = TAXPAYER_NAMES.get(gstin, f"Taxpayer {gstin[:8]}...")
        Neo4jConnection.run_query(cypher, {"gstin": gstin, "name": name, "role": role})
        count += 1

    logger.info(f"  ✓ Taxpayer nodes merged: {count}")
    return count


# ════════════════════════════════════════════════════════════════════════════════
# STAGE 2 — INVOICE NODES  (from GSTR-1 + GSTR-2B cross-reference)
# ════════════════════════════════════════════════════════════════════════════════

def ingest_invoices(
    gstr1_df: pd.DataFrame,
    gstr2b_df: pd.DataFrame,
) -> int:
    """
    MERGE Invoice nodes using all invoices seen in either GSTR-1 or GSTR-2B.
    Flags:
      in_gstr1       — invoice present in supplier's GSTR-1
      in_gstr2b      — invoice claimed by buyer in GSTR-2B
      gstr1_tax_amount  — tax as reported by supplier
      gstr2b_tax_amount — tax as reported in 2B feed
    """
    gstr1_ids = set(gstr1_df["invoice_id"].unique())
    gstr2b_ids = set(gstr2b_df["invoice_id"].unique())
    all_ids = gstr1_ids | gstr2b_ids

    # Build lookup maps keyed by invoice_id
    g1 = gstr1_df.set_index("invoice_id")
    g2 = gstr2b_df.set_index("invoice_id")

    cypher = """
    MERGE (i:Invoice {invoice_id: $invoice_id})
    SET
        i.invoice_date     = $invoice_date,
        i.invoice_value    = $invoice_value,
        i.taxable_value    = $taxable_value,
        i.igst             = $igst,
        i.cgst             = $cgst,
        i.sgst             = $sgst,
        i.filing_period    = $filing_period,
        i.in_gstr1         = $in_gstr1,
        i.in_gstr2b        = $in_gstr2b,
        i.gstr1_tax_amount = $gstr1_tax,
        i.gstr2b_tax_amount= $gstr2b_tax,
        i.supplier_gstin   = $supplier_gstin,
        i.buyer_gstin      = $buyer_gstin,
        i.mismatch_flag    = false
    WITH i
    MERGE (supplier:Taxpayer {gstin: $supplier_gstin})
    MERGE (buyer:Taxpayer    {gstin: $buyer_gstin})
    MERGE (supplier)-[:SUPPLIED]->(i)
    MERGE (i)-[:CLAIMED_BY]->(buyer)
    """

    count = 0
    for inv_id in all_ids:
        in_g1 = inv_id in gstr1_ids
        in_g2 = inv_id in gstr2b_ids

        # Prefer GSTR-1 as master for invoice metadata
        row = g1.loc[inv_id] if in_g1 else g2.loc[inv_id]

        # Tax amount per source
        g1_tax = _safe_float(g1.loc[inv_id, "igst"]) if in_g1 else None
        g2_tax = _safe_float(g2.loc[inv_id, "itc_available"]) if in_g2 else None

        params = {
            "invoice_id":    inv_id,
            "invoice_date":  _safe_str(row.get("invoice_date")),
            "invoice_value": _safe_float(row.get("invoice_value")),
            "taxable_value": _safe_float(row.get("taxable_value")),
            "igst":          _safe_float(row.get("igst")),
            "cgst":          _safe_float(row.get("cgst")),
            "sgst":          _safe_float(row.get("sgst")),
            "filing_period": _safe_str(row.get("filing_period")),
            "in_gstr1":      in_g1,
            "in_gstr2b":     in_g2,
            "gstr1_tax":     g1_tax,
            "gstr2b_tax":    g2_tax,
            "supplier_gstin": _safe_str(row.get("supplier_gstin")),
            "buyer_gstin":   _safe_str(row.get("buyer_gstin")),
        }
        Neo4jConnection.run_query(cypher, params)
        count += 1

    logger.info(f"  ✓ Invoice nodes merged: {count}")
    return count


# ════════════════════════════════════════════════════════════════════════════════
# STAGE 3 — RETURN NODES  (GSTR-1, GSTR-3B)
# ════════════════════════════════════════════════════════════════════════════════

def ingest_returns_gstr1(gstr1_df: pd.DataFrame) -> int:
    """Create one GSTR-1 Return node per (supplier, period) and link to Taxpayer."""
    cypher = """
    MERGE (r:Return {return_id: $return_id})
    SET
        r.return_type    = 'GSTR-1',
        r.filing_period  = $filing_period,
        r.gstin          = $gstin,
        r.filing_date    = $filing_date,
        r.status         = $status
    WITH r
    MERGE (t:Taxpayer {gstin: $gstin})
    MERGE (t)-[:FILED]->(r)
    """
    periods_seen: set[tuple] = set()
    count = 0
    for _, row in gstr1_df.iterrows():
        key = (row["supplier_gstin"], row["filing_period"])
        if key in periods_seen:
            continue
        periods_seen.add(key)
        params = {
            "return_id":    f"GSTR1-{row['supplier_gstin']}-{row['filing_period']}",
            "filing_period": row["filing_period"],
            "gstin":         row["supplier_gstin"],
            "filing_date":   _safe_str(row.get("invoice_date", "")),
            "status":        _safe_str(row.get("status", "filed")),
        }
        Neo4jConnection.run_query(cypher, params)
        count += 1

    logger.info(f"  ✓ GSTR-1 Return nodes merged: {count}")
    return count


def ingest_returns_gstr3b(gstr3b_df: pd.DataFrame) -> int:
    """Create GSTR-3B Return nodes and link to Taxpayer."""
    cypher = """
    MERGE (r:Return {return_id: $return_id})
    SET
        r.return_type       = 'GSTR-3B',
        r.filing_period     = $filing_period,
        r.gstin             = $gstin,
        r.total_igst        = $total_igst,
        r.itc_claimed_igst  = $itc_claimed,
        r.filing_date       = $filing_date,
        r.status            = $status
    WITH r
    MERGE (t:Taxpayer {gstin: $gstin})
    MERGE (t)-[:FILED]->(r)
    """
    count = 0
    for _, row in gstr3b_df.iterrows():
        params = {
            "return_id":     f"GSTR3B-{row['gstin']}-{row['filing_period']}",
            "filing_period": row["filing_period"],
            "gstin":         row["gstin"],
            "total_igst":    _safe_float(row.get("total_igst")),
            "itc_claimed":   _safe_float(row.get("itc_claimed_igst")),
            "filing_date":   _safe_str(row.get("filing_date", "")),
            "status":        _safe_str(row.get("status", "filed")),
        }
        Neo4jConnection.run_query(cypher, params)
        count += 1

    logger.info(f"  ✓ GSTR-3B Return nodes merged: {count}")
    return count


# ════════════════════════════════════════════════════════════════════════════════
# STAGE 4 — IRN NODES
# ════════════════════════════════════════════════════════════════════════════════

def ingest_irn(irn_df: pd.DataFrame) -> int:
    """Merge IRN nodes and attach to Invoice (skip rows with no IRN)."""
    cypher = """
    MERGE (irn:IRN {irn: $irn})
    SET
        irn.invoice_id          = $invoice_id,
        irn.irn_status          = $irn_status,
        irn.irn_generated_date  = $irn_generated_date
    WITH irn
    MATCH (i:Invoice {invoice_id: $invoice_id})
    MERGE (i)-[:HAS_IRN]->(irn)
    """
    count = 0
    for _, row in irn_df.iterrows():
        irn_val = row.get("irn", "")
        # Skip rows without an IRN (blank or NaN — invoice below threshold)
        if not irn_val or (isinstance(irn_val, float)):
            continue
        irn_val = str(irn_val).strip()
        if not irn_val:
            continue
        params = {
            "irn":                irn_val,
            "invoice_id":         row["invoice_id"],
            "irn_status":         _safe_str(row.get("irn_status", "active")),
            "irn_generated_date": _safe_str(row.get("irn_generated_date", "")),
        }
        Neo4jConnection.run_query(cypher, params)
        count += 1

    logger.info(f"  ✓ IRN nodes merged: {count}")
    return count


# ════════════════════════════════════════════════════════════════════════════════
# STAGE 5 — E-WAY BILL NODES
# ════════════════════════════════════════════════════════════════════════════════

def ingest_ewaybill(ewb_df: pd.DataFrame) -> int:
    """Merge EWayBill nodes and attach to Invoice."""
    cypher = """
    MERGE (e:EWayBill {ewb_number: $ewb_number})
    SET
        e.invoice_id         = $invoice_id,
        e.ewb_status         = $ewb_status,
        e.ewb_generated_date = $ewb_generated_date,
        e.vehicle_number     = $vehicle_number,
        e.distance_km        = $distance_km
    WITH e
    MATCH (i:Invoice {invoice_id: $invoice_id})
    MERGE (i)-[:HAS_EWAY_BILL]->(e)
    """
    count = 0
    for _, row in ewb_df.iterrows():
        params = {
            "ewb_number":          row["ewb_number"],
            "invoice_id":          row["invoice_id"],
            "ewb_status":          _safe_str(row.get("ewb_status", "active")),
            "ewb_generated_date":  _safe_str(row.get("ewb_generated_date", "")),
            "vehicle_number":      _safe_str(row.get("vehicle_number", "")),
            "distance_km":         _safe_float(row.get("distance_km")),
        }
        Neo4jConnection.run_query(cypher, params)
        count += 1

    logger.info(f"  ✓ EWayBill nodes merged: {count}")
    return count


# ════════════════════════════════════════════════════════════════════════════════
# ORCHESTRATOR
# ════════════════════════════════════════════════════════════════════════════════

def run_ingestion() -> dict:
    """
    Full ingestion pipeline — safe to call multiple times (idempotent).

    Returns:
        Dictionary with counts of each node type ingested.
    """
    logger.info("═══ GST Knowledge Graph Ingestion ═══")

    # 1. Apply schema (constraints + indexes)
    apply_schema()

    # 2. Load CSV files
    logger.info("Loading CSV files...")
    gstr1_df  = pd.read_csv(DATA_DIR / "gstr1.csv")
    gstr2b_df = pd.read_csv(DATA_DIR / "gstr2b.csv")
    gstr3b_df = pd.read_csv(DATA_DIR / "gstr3b.csv")
    irn_df    = pd.read_csv(DATA_DIR / "einvoice.csv")
    ewb_df    = pd.read_csv(DATA_DIR / "ewaybill.csv")

    # Rename columns in einvoice.csv to match expected schema
    if "irn_generated_date" not in irn_df.columns and "irn_date" in irn_df.columns:
        irn_df = irn_df.rename(columns={"irn_date": "irn_generated_date"})

    if "ewb_generated_date" not in ewb_df.columns and "ewb_generated_date" not in ewb_df.columns:
        ewb_df["ewb_generated_date"] = ewb_df.get("ewb_generated_date", "")

    logger.info("Ingesting nodes and relationships...")

    taxpayers = ingest_taxpayers(gstr1_df, gstr2b_df)
    invoices  = ingest_invoices(gstr1_df, gstr2b_df)
    g1_rets   = ingest_returns_gstr1(gstr1_df)
    g3b_rets  = ingest_returns_gstr3b(gstr3b_df)
    irns      = ingest_irn(irn_df)
    ewbs      = ingest_ewaybill(ewb_df)

    summary = {
        "taxpayers":     taxpayers,
        "invoices":      invoices,
        "gstr1_returns": g1_rets,
        "gstr3b_returns":g3b_rets,
        "irns":          irns,
        "ewaybills":     ewbs,
    }
    logger.success(f"Ingestion complete → {summary}")
    return summary


if __name__ == "__main__":
    run_ingestion()
