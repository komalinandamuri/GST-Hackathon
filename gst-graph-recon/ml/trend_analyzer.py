"""
ml/trend_analyzer.py
─────────────────────
Quarter-over-quarter compliance trend analysis per vendor.

For each supplier, we:
  1. Group their invoices by filing_period (YYYY-MM)
  2. Compute mismatch_rate per period
  3. Fit a linear trend (slope) via least-squares
  4. Classify vendor trajectory as Improving / Stable / Deteriorating

This answers the GST auditor's key question:
  "Is this vendor getting WORSE or better over time?"

Additionally produces a portfolio-level view:
  — Overall mismatch rate trend across all vendors
  — Period-wise ITC at risk heatmap data
  — Top deteriorating vendors this quarter
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from loguru import logger

from graph.connection import Neo4jConnection


# ════════════════════════════════════════════════════════════════════════════════
# CYPHER
# ════════════════════════════════════════════════════════════════════════════════

_PERIOD_CYPHER = """
MATCH (t:Taxpayer {role: 'supplier'})-[:SUPPLIED]->(i:Invoice)
RETURN
    t.gstin             AS gstin,
    t.name              AS name,
    i.filing_period     AS period,
    count(i)            AS total,
    sum(CASE WHEN i.mismatch_flag = true THEN 1 ELSE 0 END) AS mismatches,
    sum(CASE WHEN i.mismatch_flag = true
        THEN coalesce(i.igst, 0) + coalesce(i.cgst, 0) + coalesce(i.sgst, 0)
        ELSE 0 END)     AS itc_at_risk
ORDER BY t.gstin, i.filing_period
"""

_PORTFOLIO_CYPHER = """
MATCH (i:Invoice)
RETURN
    i.filing_period     AS period,
    count(i)            AS total_invoices,
    sum(CASE WHEN i.mismatch_flag = true THEN 1 ELSE 0 END) AS mismatches,
    sum(CASE WHEN i.mismatch_flag = true
        THEN coalesce(i.igst, 0) + coalesce(i.cgst, 0) + coalesce(i.sgst, 0)
        ELSE 0 END)     AS itc_at_risk
ORDER BY i.filing_period
"""


# ════════════════════════════════════════════════════════════════════════════════
# SLOPE CLASSIFICATION
# ════════════════════════════════════════════════════════════════════════════════

def _linear_slope(y: np.ndarray) -> float:
    """Least-squares slope of a 1D array indexed by position 0,1,2,..."""
    n = len(y)
    if n < 2:
        return 0.0
    x = np.arange(n, dtype=float)
    x -= x.mean()
    y_c = y - y.mean()
    denom = (x * x).sum()
    return float((x * y_c).sum() / denom) if denom > 0 else 0.0


def _classify_slope(slope: float) -> str:
    if slope > 0.02:
        return "Deteriorating"
    if slope < -0.02:
        return "Improving"
    return "Stable"


# ════════════════════════════════════════════════════════════════════════════════
# VENDOR TREND
# ════════════════════════════════════════════════════════════════════════════════

def compute_vendor_trends() -> list[dict]:
    """
    For every supplier, compute period-by-period mismatch rate and
    a linear trend slope. Return sorted by slope descending (worst first).

    Returns:
        list of dicts with keys:
          gstin, name, trajectory, slope,
          periods (list of {period, mismatch_rate, itc_at_risk}),
          latest_mismatch_rate, peak_itc_at_risk
    """
    rows = Neo4jConnection.run_query(_PERIOD_CYPHER)
    if not rows:
        return []

    df = pd.DataFrame(rows)
    df["total"]      = pd.to_numeric(df["total"],      errors="coerce").fillna(0)
    df["mismatches"] = pd.to_numeric(df["mismatches"], errors="coerce").fillna(0)
    df["itc_at_risk"]= pd.to_numeric(df["itc_at_risk"],errors="coerce").fillna(0)
    df["mismatch_rate"] = df["mismatches"] / df["total"].replace(0, np.nan).fillna(1)
    df["period"]     = df["period"].fillna("Unknown")

    results = []
    for gstin, grp in df.groupby("gstin"):
        grp_sorted = grp.sort_values("period")
        rates      = grp_sorted["mismatch_rate"].values
        periods_detail = [
            {
                "period":        row["period"],
                "total":         int(row["total"]),
                "mismatches":    int(row["mismatches"]),
                "mismatch_rate": round(float(row["mismatch_rate"]), 4),
                "itc_at_risk":   round(float(row["itc_at_risk"]), 2),
            }
            for _, row in grp_sorted.iterrows()
        ]

        slope      = _linear_slope(rates)
        trajectory = _classify_slope(slope)
        latest     = float(rates[-1]) if len(rates) > 0 else 0.0
        peak_itc   = float(grp_sorted["itc_at_risk"].max())

        results.append({
            "gstin":                grp_sorted.iloc[0]["gstin"],
            "name":                 grp_sorted.iloc[0].get("name") or "",
            "trajectory":           trajectory,
            "slope":                round(slope, 6),
            "periods_active":       len(grp_sorted),
            "latest_mismatch_rate": round(latest, 4),
            "peak_itc_at_risk":     round(peak_itc, 2),
            "periods":              periods_detail,
        })

    results.sort(key=lambda r: r["slope"], reverse=True)
    n_det = sum(1 for r in results if r["trajectory"] == "Deteriorating")
    n_imp = sum(1 for r in results if r["trajectory"] == "Improving")
    logger.info(f"Trend analysis: {len(results)} vendors — "
                f"{n_det} deteriorating, {n_imp} improving.")
    return results


# ════════════════════════════════════════════════════════════════════════════════
# PORTFOLIO TREND
# ════════════════════════════════════════════════════════════════════════════════

def compute_portfolio_trend() -> list[dict]:
    """
    Aggregate mismatch rate and ITC at risk across ALL vendors per period.
    Used to draw the portfolio-wide trend line on the dashboard.

    Returns:
        list of {period, total_invoices, mismatches, mismatch_rate, itc_at_risk}
    """
    rows = Neo4jConnection.run_query(_PORTFOLIO_CYPHER)
    if not rows:
        return []

    result = []
    for row in rows:
        total    = int(row.get("total_invoices") or 0)
        miss     = int(row.get("mismatches") or 0)
        rate     = round(miss / max(total, 1), 4)
        itc      = round(float(row.get("itc_at_risk") or 0), 2)
        result.append({
            "period":          row.get("period") or "",
            "total_invoices":  total,
            "mismatches":      miss,
            "mismatch_rate":   rate,
            "itc_at_risk":     itc,
        })

    return result
