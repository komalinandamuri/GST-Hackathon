"""
reconciliation/explainability.py
─────────────────────────────────
Structured natural-language explanation generator for GST mismatches.

Every audit output includes:
  • Root cause (plain English)
  • Involved GSTINs (supplier + buyer)
  • Filing period
  • Risk tier and score
  • Remediation guidance

The explanations are deterministic and reproducible — the same input
always generates the same output. This is intentional for audit trails.
"""

from loguru import logger


# ── Explanation templates keyed by mismatch_type ─────────────────────────────

_TEMPLATES: dict[str, str] = {

    "claimed_not_in_gstr1": (
        "Invoice {invoice_id} claimed by buyer GSTIN {buyer_gstin} ({buyer_name}) "
        "as Input Tax Credit in GSTR-2B for period {filing_period} could not be matched "
        "to any outward supply reported by supplier GSTIN {supplier_gstin} ({supplier_name}) "
        "in their GSTR-1. "
        "This means the ITC claim of ₹{tax_amount:,.0f} is not backed by the supplier's tax filing. "
        "Classified as {risk_tier} Risk (score: {risk_score}). "
        "Action required: Buyer should request the supplier to file/amend GSTR-1 to include this invoice, "
        "or reverse the ITC claim to avoid GST demand with interest."
    ),

    "missing_gstr3b": (
        "Invoice {invoice_id} was reported by supplier GSTIN {supplier_gstin} ({supplier_name}) "
        "in GSTR-1 for period {filing_period}, indicating a tax liability of ₹{tax_amount:,.0f}. "
        "However, the supplier has NOT filed their GSTR-3B for the same period, "
        "meaning the declared tax was never remitted to the government treasury. "
        "Buyer GSTIN {buyer_gstin} ({buyer_name}) is claiming ITC against this unfunded tax. "
        "Classified as {risk_tier} Risk (score: {risk_score}). "
        "Action required: Supplier must file pending GSTR-3B immediately or face Section 73/74 proceedings. "
        "Buyer's ITC is at risk pending supplier compliance."
    ),

    "tax_amount_mismatch": (
        "Invoice {invoice_id} shows a tax discrepancy between supplier and buyer records. "
        "Supplier GSTIN {supplier_gstin} ({supplier_name}) reported IGST of ₹{gstr1_tax:,.0f} in GSTR-1, "
        "but buyer GSTIN {buyer_gstin} ({buyer_name}) has ₹{gstr2b_tax:,.0f} in their GSTR-2B "
        "for period {filing_period}. Difference: ₹{tax_diff:,.0f}. "
        "ITC claimed on the excess amount is not eligible under Rule 36(4) CGST Rules. "
        "Classified as {risk_tier} Risk (score: {risk_score}). "
        "Action required: Reconcile the discrepancy by cross-checking the original invoice and "
        "contacting the supplier for GSTR-1 amendment if needed."
    ),

    "missing_irn": (
        "Invoice {invoice_id} with a value of ₹{invoice_value:,.0f} issued by supplier "
        "GSTIN {supplier_gstin} ({supplier_name}) for period {filing_period} exceeds the "
        "mandatory e-Invoicing threshold of ₹5,00,000 but does not have a valid "
        "Invoice Reference Number (IRN) in the IRP system. "
        "Such invoices are not considered valid for GST purposes under Notification 13/2020-CT. "
        "Buyer GSTIN {buyer_gstin} ({buyer_name}) cannot claim ITC totaling ₹{tax_amount:,.0f} on this invoice. "
        "Classified as {risk_tier} Risk (score: {risk_score}). "
        "Action required: Supplier must generate IRN immediately via the Invoice Registration Portal (IRP) "
        "or cancel and re-issue the invoice with mandatory e-Invoice compliance."
    ),

    "default": (
        "Invoice {invoice_id} has been flagged for a reconciliation mismatch of type '{mismatch_type}' "
        "involving supplier GSTIN {supplier_gstin} and buyer GSTIN {buyer_gstin} "
        "for period {filing_period}. "
        "Risk Score: {risk_score}. Risk Tier: {risk_tier}. "
        "Please review the invoice and relevant returns for corrective action."
    ),
}


def generate_explanation(mismatch: dict, risk_score: int, risk_tier: str) -> str:
    """
    Generate a structured natural-language explanation for a single mismatch.

    Args:
        mismatch:   Mismatch record dict from the reconciliation engine.
        risk_score: Computed integer risk score.
        risk_tier:  Tier label ('High', 'Medium', 'Low').

    Returns:
        Human-readable audit explanation string.
    """
    mismatch_type = mismatch.get("mismatch_type", "default")
    template      = _TEMPLATES.get(mismatch_type, _TEMPLATES["default"])

    # Tax amount = IGST + CGST + SGST
    tax_amount = (
        float(mismatch.get("igst", 0) or 0)
        + float(mismatch.get("cgst", 0) or 0)
        + float(mismatch.get("sgst", 0) or 0)
    )
    gstr1_tax  = float(mismatch.get("gstr1_tax_amount") or 0)
    gstr2b_tax = float(mismatch.get("gstr2b_tax_amount") or 0)
    tax_diff   = abs(gstr1_tax - gstr2b_tax)

    context = {
        "invoice_id":    mismatch.get("invoice_id", "UNKNOWN"),
        "supplier_gstin": mismatch.get("supplier_gstin", "N/A"),
        "supplier_name": mismatch.get("supplier_name") or "Unknown Supplier",
        "buyer_gstin":   mismatch.get("buyer_gstin", "N/A"),
        "buyer_name":    mismatch.get("buyer_name") or "Unknown Buyer",
        "filing_period": mismatch.get("filing_period", "N/A"),
        "invoice_value": float(mismatch.get("invoice_value", 0) or 0),
        "tax_amount":    tax_amount,
        "gstr1_tax":     gstr1_tax,
        "gstr2b_tax":    gstr2b_tax,
        "tax_diff":      tax_diff,
        "risk_score":    risk_score,
        "risk_tier":     risk_tier,
        "mismatch_type": mismatch_type,
    }

    try:
        explanation = template.format(**context)
    except KeyError as exc:
        logger.warning(f"Explanation template missing key {exc} for {mismatch_type}")
        explanation = _TEMPLATES["default"].format(**context)

    return explanation


def generate_bulk_explanations(mismatches: list[dict]) -> list[dict]:
    """
    Batch-generate explanations for a list of mismatch records.
    Each dict must already contain 'risk_score' and 'risk_tier' keys.

    Returns:
        Same list with 'explanation' key added to each record.
    """
    for m in mismatches:
        m["explanation"] = generate_explanation(
            m,
            risk_score=m.get("risk_score", 0),
            risk_tier=m.get("risk_tier", "Low"),
        )
    return mismatches
