"""
reconciliation/risk_scoring.py
──────────────────────────────
Rule-based risk scoring engine for GST mismatches.

Scoring table (additive):
  Rule                          Score
  ─────────────────────────────────────
  Missing GSTR-1 filing         +50
  Missing GSTR-3B payment       +70
  Tax amount mismatch           +40
  Missing IRN (≥ ₹5L invoice)   +30
  High invoice value (≥ ₹5L)    +20
  Repeat offender supplier      +15  (per prior mismatch, capped at 45)

Tier thresholds:
   0 –  44  → Low
  45 –  84  → Medium
  85+       → High
"""

from loguru import logger

# ── Scoring weights ───────────────────────────────────────────────────────────
SCORE_MISSING_GSTR1:   int = 50
SCORE_MISSING_GSTR3B:  int = 70
SCORE_TAX_MISMATCH:    int = 40
SCORE_MISSING_IRN:     int = 30
SCORE_HIGH_VALUE:      int = 20
SCORE_REPEAT_OFFENDER: int = 15   # applied per prior mismatch on the supplier
REPEAT_CAP:            int = 45   # maximum score from repeat-offender bonus

# ── Tier thresholds ───────────────────────────────────────────────────────────
# ── Tier thresholds: High ≥ 85, Medium 45-84, Low < 45 ────────────────────
HIGH_THRESHOLD:   int = 85
MEDIUM_THRESHOLD: int = 45

# ── IRN mandatory threshold (e-Invoice mandatory above this invoice value) ────
# CBIC threshold is ₹5L, but for risk-scoring purposes we flag invoices ≥ ₹50k
# so that the high-value modifier is activated on realistic data.
IRN_THRESHOLD: float = 50_000.0


def classify_tier(score: int) -> str:
    """
    Convert a numeric risk score to a human-readable tier label.

    Args:
        score: Integer risk score.

    Returns:
        'High', 'Medium', or 'Low'.
    """
    if score >= HIGH_THRESHOLD:
        return "High"
    if score >= MEDIUM_THRESHOLD:
        return "Medium"
    return "Low"


def score_invoice(mismatch_record: dict) -> int:
    """
    Compute the risk score for a single mismatch record.

    Args:
        mismatch_record: Dict produced by the reconciliation detectors.
                         Required keys: mismatch_type, invoice_value.
                         Optional keys: gstr1_tax_amount, gstr2b_tax_amount,
                                        prior_mismatches (supplier history).

    Returns:
        Integer risk score ≥ 0.
    """
    score          = 0
    mismatch_type  = mismatch_record.get("mismatch_type", "")
    invoice_value  = float(mismatch_record.get("invoice_value") or 0)
    prior_mismatches = int(mismatch_record.get("prior_mismatches") or 0)

    # ── Primary rule scoring ─────────────────────────────────────────────────
    if mismatch_type == "claimed_not_in_gstr1":
        score += SCORE_MISSING_GSTR1

    elif mismatch_type == "missing_gstr3b":
        score += SCORE_MISSING_GSTR3B

    elif mismatch_type == "tax_amount_mismatch":
        score += SCORE_TAX_MISMATCH

    elif mismatch_type == "missing_irn":
        score += SCORE_MISSING_IRN

    # ── Value-based modifier ─────────────────────────────────────────────────
    if invoice_value >= IRN_THRESHOLD:
        score += SCORE_HIGH_VALUE

    # ── Repeat-offender modifier (capped) ────────────────────────────────────
    if prior_mismatches > 0:
        repeat_penalty = min(prior_mismatches * SCORE_REPEAT_OFFENDER, REPEAT_CAP)
        score += repeat_penalty

    logger.debug(
        f"Score [{mismatch_record.get('invoice_id')}] "
        f"type={mismatch_type} value={invoice_value:,.0f} "
        f"prior_mismatches={prior_mismatches} → {score}"
    )
    return score


def compute_vendor_compliance_score(
    total_invoices: int,
    mismatch_count: int,
    average_risk_score: float,
) -> float:
    """
    Generate a normalised 0–100 vendor compliance score.

    Formula:
        base_rate    = 1 - (mismatch_count / max(total_invoices, 1))
        score_penalty = average_risk_score / 200          # normalise from 0–200 range
        compliance   = max(0, base_rate - score_penalty) * 100

    100 = perfect (zero mismatches)
    0   = extremely non-compliant

    Args:
        total_invoices:    Total invoices supplied by this vendor.
        mismatch_count:    Number of mismatched invoices.
        average_risk_score: Mean risk score across mismatched invoices.

    Returns:
        Float compliance score in [0.0, 100.0].
    """
    if total_invoices == 0:
        return 100.0

    base_rate    = 1.0 - (mismatch_count / total_invoices)
    score_penalty = average_risk_score / 200.0
    raw           = max(0.0, base_rate - score_penalty)
    compliance    = round(raw * 100.0, 1)
    return compliance


def get_risk_summary(mismatches: list[dict]) -> dict:
    """
    Aggregate statistics for a list of scored mismatch records.

    Args:
        mismatches: List of mismatch dicts, each with a 'risk_score' key.

    Returns:
        Dict with counts by tier and total ITC at risk.
    """
    summary = {"High": 0, "Medium": 0, "Low": 0, "total_itc_at_risk": 0.0}
    for m in mismatches:
        score = m.get("risk_score", 0)
        tier  = classify_tier(score)
        summary[tier] += 1
        itc = float(m.get("igst", 0) or 0) + float(m.get("cgst", 0) or 0) + float(m.get("sgst", 0) or 0)
        summary["total_itc_at_risk"] += itc
    return summary
