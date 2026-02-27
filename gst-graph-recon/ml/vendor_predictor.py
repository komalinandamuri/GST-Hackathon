"""
ml/vendor_predictor.py
──────────────────────
Logistic Regression model that produces a probabilistic "high-risk" prediction
for each supplier, based on 9 graph-derived features.

Why Logistic Regression here?
  • Interpretable coefficients — auditors can see WHY a vendor is flagged
  • Calibrated probabilities out of the box
  • Stable on small datasets (we have 15–50 vendors)
  • No black-box complaints during GST audits

Training strategy (no external labels):
  We use the rule-based compliance scores as pseudo-labels:
    compliance_score < 50  →  label = 1  (high-risk)
    compliance_score ≥ 50  →  label = 0  (compliant)

  The model then learns WHICH combination of features best predicts that label,
  allowing it to generalise to vendors where the rule-based score may be
  incomplete or where new patterns emerge.

Output per vendor:
  high_risk_probability   — 0.0 to 1.0 (1.0 = almost certain to be non-compliant)
  risk_label_predicted    — 'High' / 'Medium' / 'Low'  (probability thresholded)
  top_risk_factors        — top 3 features driving the prediction
  model_confidence        — |probability - 0.5| * 2, normalised to 0–1
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from loguru import logger
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.features import load_vendor_features, get_feature_matrix

# Path to persist the fitted model's coefficient metadata
_MODEL_CACHE = Path(__file__).parent / "_model_cache.json"


# ════════════════════════════════════════════════════════════════════════════════
# TRAINING
# ════════════════════════════════════════════════════════════════════════════════

def _build_pipeline() -> Pipeline:
    return Pipeline([
        ("scaler", StandardScaler()),
        ("clf",    LogisticRegression(
            C=1.0,
            class_weight="balanced",
            max_iter=1000,
            random_state=42,
            solver="lbfgs",
        )),
    ])


def train_model(df: pd.DataFrame, X: np.ndarray) -> tuple[Pipeline, dict]:
    """
    Fit the logistic regression on vendor feature matrix.

    Returns:
        (fitted_pipeline, info_dict)
    """
    y = df["high_risk_label"].values

    n_pos = int(y.sum())
    n_neg = int((1 - y).sum())
    logger.info(f"Training vendor predictor: {len(y)} vendors "
                f"({n_pos} high-risk, {n_neg} compliant)")

    # Need at least 2 classes — if all same label, skip
    if n_pos == 0 or n_neg == 0:
        logger.warning("All vendors share same risk label — model skipped, returning heuristic.")
        return None, {"skipped": True, "reason": "single_class"}

    pipe = _build_pipeline()
    pipe.fit(X, y)

    # Feature importance via |coefficient|
    coef = pipe.named_steps["clf"].coef_[0]
    info = {
        "n_vendors":   len(y),
        "n_high_risk": n_pos,
        "n_compliant": n_neg,
        "skipped":     False,
    }
    return pipe, info


# ════════════════════════════════════════════════════════════════════════════════
# PREDICTION
# ════════════════════════════════════════════════════════════════════════════════

def _prob_to_tier(prob: float) -> str:
    if prob >= 0.70:
        return "High"
    if prob >= 0.40:
        return "Medium"
    return "Low"


def _top_factors(pipe: Pipeline, X_row: np.ndarray, feature_names: list[str],
                 top_n: int = 3) -> list[dict]:
    """Return the top contributing features for a single vendor prediction."""
    scaler = pipe.named_steps["scaler"]
    coef   = pipe.named_steps["clf"].coef_[0]
    X_scaled = scaler.transform(X_row.reshape(1, -1))[0]
    contributions = X_scaled * coef

    idx_sorted = np.argsort(np.abs(contributions))[::-1][:top_n]
    factors = []
    for i in idx_sorted:
        factors.append({
            "feature":      feature_names[i],
            "raw_value":    round(float(X_row[i]), 4),
            "contribution": round(float(contributions[i]), 4),
            "direction":    "increasing_risk" if contributions[i] > 0 else "decreasing_risk",
        })
    return factors


def predict_vendor_risks(df: pd.DataFrame | None = None) -> list[dict]:
    """
    Main entry point — loads graph data, trains model, returns predictions
    for every supplier vendor.

    Returns:
        List of dicts, one per vendor, with ML prediction fields.
    """
    if df is None:
        df = load_vendor_features()

    if df.empty:
        return []

    X, feature_names = get_feature_matrix(df)
    pipe, info = train_model(df, X)

    results = []

    for idx, row in df.iterrows():
        gstin = row["gstin"]
        x_row = X[idx]

        if info.get("skipped") or pipe is None:
            # Heuristic fallback — use compliance_score directly
            score = float(row.get("compliance_score") or 50)
            prob  = round(max(0.0, min(1.0, (100 - score) / 100)), 3)
            factors = []
        else:
            probs = pipe.predict_proba(x_row.reshape(1, -1))[0]
            prob  = round(float(probs[1]), 3)
            factors = _top_factors(pipe, x_row, feature_names)

        confidence = round(abs(prob - 0.5) * 2, 3)

        results.append({
            "gstin":                  gstin,
            "name":                   row.get("name") or "",
            "compliance_score":       round(float(row.get("compliance_score") or 0), 1),
            "total_invoices":         int(row.get("total_invoices") or 0),
            "mismatch_count":         int(row.get("mismatch_count") or 0),
            "mismatch_rate":          round(float(row.get("mismatch_rate") or 0), 4),
            "avg_risk_score":         round(float(row.get("avg_risk_score") or 0), 1),
            "high_risk_probability":  prob,
            "risk_label_predicted":   _prob_to_tier(prob),
            "model_confidence":       confidence,
            "top_risk_factors":       factors,
        })

    # Sort by predicted probability descending
    results.sort(key=lambda r: r["high_risk_probability"], reverse=True)
    logger.info(f"Vendor risk predictions computed for {len(results)} suppliers.")
    return results
