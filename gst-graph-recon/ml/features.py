"""
ml/features.py
──────────────
Extract per-vendor and per-invoice feature vectors from the Neo4j graph.
These features feed the downstream ML models (predictor + anomaly detector).

Vendor features extracted (11 dimensions):
  total_invoices         — graph degree (supplier → invoice)
  mismatch_count         — total flagged invoices
  mismatch_rate          — mismatch_count / total_invoices
  missing_gstr1_rate     — fraction where in_gstr1 = false
  missing_gstr3b_rate    — fraction with missing_gstr3b mismatch type
  tax_mismatch_rate      — fraction with tax_amount_mismatch type
  avg_risk_score         — mean risk score across mismatched invoices
  high_value_rate        — fraction of invoices ≥ ₹1L
  avg_invoice_value      — mean invoice value
  period_span            — count of distinct filing periods active
  repeat_offender        — 1 if mismatch_count ≥ 3, else 0

Invoice features extracted (7 dimensions):
  invoice_value          — raw ₹ value
  total_tax              — igst + cgst + sgst
  tax_ratio              — total_tax / invoice_value
  in_gstr1               — 0/1
  in_gstr2b              — 0/1
  has_irn                — 0/1
  period_num             — YYYY-MM mapped to integer index
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from loguru import logger

from graph.connection import Neo4jConnection


# ════════════════════════════════════════════════════════════════════════════════
# VENDOR-LEVEL FEATURE EXTRACTION
# ════════════════════════════════════════════════════════════════════════════════

_VENDOR_CYPHER = """
MATCH (t:Taxpayer {role: 'supplier'})
OPTIONAL MATCH (t)-[:SUPPLIED]->(i:Invoice)
WITH t,
     count(i)                                                    AS total_invoices,
     sum(CASE WHEN i.mismatch_flag = true THEN 1 ELSE 0 END)    AS mismatch_count,
     sum(CASE WHEN i.in_gstr1 = false THEN 1 ELSE 0 END)        AS missing_gstr1_count,
     sum(CASE WHEN i.mismatch_type = 'missing_gstr3b'
              THEN 1 ELSE 0 END)                                 AS missing_gstr3b_count,
     sum(CASE WHEN i.mismatch_type = 'tax_amount_mismatch'
              THEN 1 ELSE 0 END)                                 AS tax_mismatch_count,
     avg(CASE WHEN i.mismatch_flag = true
              THEN coalesce(i.risk_score, 0) END)                AS avg_risk_score,
     avg(coalesce(i.invoice_value, 0))                          AS avg_invoice_value,
     sum(CASE WHEN coalesce(i.invoice_value, 0) >= 100000
              THEN 1 ELSE 0 END)                                 AS high_value_count,
     count(DISTINCT i.filing_period)                             AS period_span
RETURN
    t.gstin             AS gstin,
    t.name              AS name,
    t.compliance_score  AS compliance_score,
    t.mismatch_count    AS stored_mismatch_count,
    total_invoices,
    mismatch_count,
    missing_gstr1_count,
    missing_gstr3b_count,
    tax_mismatch_count,
    avg_risk_score,
    avg_invoice_value,
    high_value_count,
    period_span
"""

_INVOICE_CYPHER = """
MATCH (i:Invoice)
OPTIONAL MATCH (i)-[:HAS_IRN]->(irn:IRN)
RETURN
    i.invoice_id      AS invoice_id,
    i.invoice_value   AS invoice_value,
    i.igst            AS igst,
    i.cgst            AS cgst,
    i.sgst            AS sgst,
    i.taxable_value   AS taxable_value,
    i.in_gstr1        AS in_gstr1,
    i.in_gstr2b       AS in_gstr2b,
    i.filing_period   AS filing_period,
    i.mismatch_flag   AS mismatch_flag,
    i.risk_score      AS risk_score,
    i.supplier_gstin  AS supplier_gstin,
    irn.irn           AS irn
"""


def load_vendor_features() -> pd.DataFrame:
    """
    Pull all supplier graph data and return a DataFrame with computed
    feature columns ready for ML.

    Returns:
        DataFrame indexed by gstin with feature columns + raw metadata.
    """
    rows = Neo4jConnection.run_query(_VENDOR_CYPHER)
    if not rows:
        logger.warning("No supplier data found in graph for feature extraction.")
        return pd.DataFrame()

    df = pd.DataFrame(rows)

    # Safe division helper
    def rate(numerator: str, denominator: str) -> pd.Series:
        return df[numerator] / df[denominator].replace(0, np.nan).fillna(1)

    df["total_invoices"]     = df["total_invoices"].fillna(0).astype(float)
    df["mismatch_count"]     = df["mismatch_count"].fillna(0).astype(float)
    df["avg_risk_score"]     = df["avg_risk_score"].fillna(0).astype(float)
    df["avg_invoice_value"]  = df["avg_invoice_value"].fillna(0).astype(float)
    df["period_span"]        = df["period_span"].fillna(1).astype(float)
    df["compliance_score"]   = df["compliance_score"].fillna(100).astype(float)

    # Derived rates
    df["mismatch_rate"]       = rate("mismatch_count",      "total_invoices")
    df["missing_gstr1_rate"]  = rate("missing_gstr1_count", "total_invoices")
    df["missing_gstr3b_rate"] = rate("missing_gstr3b_count","total_invoices")
    df["tax_mismatch_rate"]   = rate("tax_mismatch_count",  "total_invoices")
    df["high_value_rate"]     = rate("high_value_count",    "total_invoices")
    df["repeat_offender"]     = (df["mismatch_count"] >= 3).astype(float)

    # Binary risk label for supervised models
    # High-risk vendor = compliance score < 50
    df["high_risk_label"] = (df["compliance_score"] < 50).astype(int)

    logger.debug(f"Extracted vendor features: {len(df)} vendors")
    return df


def get_feature_matrix(df: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    """
    Extract the numeric feature matrix from the vendor DataFrame.

    Returns:
        (X, feature_names) where X is shape (n_vendors, n_features)
    """
    feature_cols = [
        "mismatch_rate",
        "missing_gstr1_rate",
        "missing_gstr3b_rate",
        "tax_mismatch_rate",
        "avg_risk_score",
        "high_value_rate",
        "avg_invoice_value",
        "period_span",
        "repeat_offender",
    ]
    X = df[feature_cols].fillna(0).values.astype(float)
    return X, feature_cols


def load_invoice_features() -> pd.DataFrame:
    """
    Pull all invoice-level data and return a prepared feature DataFrame
    suitable for anomaly detection.
    """
    rows = Neo4jConnection.run_query(_INVOICE_CYPHER)
    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df["invoice_value"]  = pd.to_numeric(df["invoice_value"],  errors="coerce").fillna(0)
    df["igst"]           = pd.to_numeric(df["igst"],           errors="coerce").fillna(0)
    df["cgst"]           = pd.to_numeric(df["cgst"],           errors="coerce").fillna(0)
    df["sgst"]           = pd.to_numeric(df["sgst"],           errors="coerce").fillna(0)
    df["taxable_value"]  = pd.to_numeric(df["taxable_value"],  errors="coerce").fillna(0)

    df["total_tax"]      = df["igst"] + df["cgst"] + df["sgst"]
    df["tax_ratio"]      = (df["total_tax"] / df["invoice_value"].replace(0, np.nan)).fillna(0)
    df["in_gstr1"]       = df["in_gstr1"].fillna(False).astype(float)
    df["in_gstr2b"]      = df["in_gstr2b"].fillna(False).astype(float)
    df["has_irn"]        = df["irn"].notna().astype(float)

    # Encode filing_period (YYYY-MM) as ordered integer index
    periods = sorted(df["filing_period"].dropna().unique())
    period_map = {p: i for i, p in enumerate(periods)}
    df["period_num"] = df["filing_period"].map(period_map).fillna(0)

    df["mismatch_flag"]  = df["mismatch_flag"].fillna(False).astype(bool)
    df["risk_score"]     = pd.to_numeric(df["risk_score"], errors="coerce").fillna(0)

    logger.debug(f"Extracted invoice features: {len(df)} invoices")
    return df
