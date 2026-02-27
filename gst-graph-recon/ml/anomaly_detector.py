"""
ml/anomaly_detector.py
───────────────────────
Isolation Forest-based anomaly detection on invoice-level features.

Isolation Forests work by randomly partitioning data — anomalies (unusual
invoices) require fewer splits to isolate, resulting in a high anomaly score.

Features used (7 dimensions):
  invoice_value, total_tax, tax_ratio, in_gstr1, in_gstr2b, has_irn, period_num

Output per invoice:
  anomaly_score   — float, 0–1 (1.0 = most anomalous)
  is_anomaly      — bool (top 10% by score)
  anomaly_reasons — which features are most extreme vs. population

Use cases:
  • Catch circular invoicing (suspiciously identical values across vendors)
  • Surface value-stuffing (unusually high invoice values for a tax bracket)
  • Flag invoices where tax_ratio falls outside the 5/12/18/28% slabs
  • Identify split invoicing (many small invoices just below thresholds)
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from loguru import logger
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

from ml.features import load_invoice_features

# Anomaly threshold — top N% flagged as anomalous
ANOMALY_CONTAMINATION: float = 0.10   # 10% expected anomalies
ANOMALY_TOP_N: int = 3                # how many "reasons" to surface per invoice

# Feature columns fed to Isolation Forest
_ANOMALY_FEATURES = [
    "invoice_value",
    "total_tax",
    "tax_ratio",
    "in_gstr1",
    "in_gstr2b",
    "has_irn",
    "period_num",
]


def _feature_z_scores(df: pd.DataFrame, feature_cols: list[str]) -> pd.DataFrame:
    """Return per-feature Z-scores to explain why an invoice is anomalous."""
    z = pd.DataFrame(index=df.index)
    for col in feature_cols:
        mean = df[col].mean()
        std  = df[col].std(ddof=1) or 1.0
        z[col] = ((df[col] - mean) / std).abs()
    return z


def _top_anomaly_reasons(z_row: pd.Series, feature_cols: list[str], top_n: int = 3) -> list[str]:
    """Return feature names sorted by extremeness (highest |Z|)."""
    return z_row[feature_cols].nlargest(top_n).index.tolist()


_REASON_LABELS = {
    "invoice_value":  "Unusually high/low invoice value",
    "total_tax":      "Tax amount is an outlier",
    "tax_ratio":      "Tax rate doesn't match standard slabs",
    "in_gstr1":       "Missing from GSTR-1 in aggregate",
    "in_gstr2b":      "Missing from GSTR-2B in aggregate",
    "has_irn":        "IRN presence pattern is anomalous",
    "period_num":     "Invoice pattern tied to specific period spike",
}


def detect_anomalies(df: pd.DataFrame | None = None) -> list[dict]:
    """
    Run Isolation Forest on all invoices and return anomaly report.

    Returns:
        List of dicts for every invoice, with anomaly_score and reasons.
        Sorted by anomaly_score descending (most suspicious first).
    """
    if df is None:
        df = load_invoice_features()

    if df.empty:
        return []

    feat_df = df[_ANOMALY_FEATURES].fillna(0)

    # Scale — RobustScaler handles the heavy right skew in invoice_value
    scaler  = RobustScaler()
    X_scaled = scaler.fit_transform(feat_df.values)

    iso = IsolationForest(
        n_estimators=200,
        contamination=ANOMALY_CONTAMINATION,
        random_state=42,
        n_jobs=-1,
    )
    iso.fit(X_scaled)

    # decision_function: higher = more normal; negate to get anomaly score
    raw_scores = iso.decision_function(X_scaled)          # range ~[-0.5, 0.5]
    # Normalise to [0, 1] — 1 = most anomalous
    norm_scores = 1 - (raw_scores - raw_scores.min()) / (raw_scores.max() - raw_scores.min() + 1e-9)

    # Per-feature Z-scores for explanation
    z_df = _feature_z_scores(df, _ANOMALY_FEATURES)

    results = []
    for i, (_, row) in enumerate(df.iterrows()):
        score   = round(float(norm_scores[i]), 4)
        is_anom = bool(iso.predict(X_scaled[i].reshape(1, -1))[0] == -1)

        reasons_raw = _top_anomaly_reasons(z_df.iloc[i], _ANOMALY_FEATURES, ANOMALY_TOP_N)
        reasons     = [_REASON_LABELS.get(r, r) for r in reasons_raw]

        results.append({
            "invoice_id":      row.get("invoice_id") or "",
            "supplier_gstin":  row.get("supplier_gstin") or "",
            "invoice_value":   round(float(row.get("invoice_value") or 0), 2),
            "total_tax":       round(float(row.get("total_tax") or 0), 2),
            "tax_ratio":       round(float(row.get("tax_ratio") or 0), 4),
            "filing_period":   row.get("filing_period") or "",
            "mismatch_flag":   bool(row.get("mismatch_flag") or False),
            "risk_score":      int(row.get("risk_score") or 0),
            "anomaly_score":   score,
            "is_anomaly":      is_anom,
            "anomaly_reasons": reasons,
        })

    results.sort(key=lambda r: r["anomaly_score"], reverse=True)
    n_flagged = sum(1 for r in results if r["is_anomaly"])
    logger.info(f"Anomaly detection: {n_flagged} / {len(results)} invoices flagged.")
    return results
