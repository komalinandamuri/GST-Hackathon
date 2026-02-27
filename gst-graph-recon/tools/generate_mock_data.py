"""
tools/generate_mock_data.py
───────────────────────────
Generates realistic mock CSV data for the GST Reconciliation system.
Output CSVs match the exact schema expected by ingestion/load_data.py.

Mismatch scenarios injected:
  A) claimed_not_in_gstr1   — buyer has it in 2B but supplier skipped GSTR-1
  B) missing_gstr3b         — supplier filed GSTR-1 but skipped GSTR-3B payment
  C) tax_amount_mismatch    — GSTR-1 tax ≠ GSTR-2B ITC available
  D) missing_irn            — invoice ≥ ₹5L without IRN

Usage:
    python tools/generate_mock_data.py --count 200
    python tools/generate_mock_data.py --count 500 --start 2025-10-01
"""

import argparse
import random
import string
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

# ── Paths ──────────────────────────────────────────────────────────────────────
DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# ── Realistic supplier / buyer GSTINs (Indian format: SS + 10alphanum + 1digit + Z + 1) ──
STATE_CODES = ["27", "29", "07", "33", "24", "06", "09", "12", "15", "18",
               "19", "22", "37", "32", "03", "08", "10", "11", "20", "21"]

COMPANY_NAMES = [
    "Sharma Textiles", "Gupta Steel Works", "Patel Pharma", "Mehta Electronics",
    "Reddy Agro", "Nair Logistics", "Rao Auto Parts", "Joshi Chemicals",
    "Kumar Plastics", "Singh Construction", "Desai Foods", "Pillai IT Services",
    "Verma Exports", "Tata Traders", "Birla Supplies", "Modi Metals",
    "Ambani Trade Co", "Adani Infra", "Murthy Software", "Kapoor Retail",
    "Khanna Pharma", "Bose Electronics", "Roy Textiles", "Sen Industries",
    "Das Capital Goods", "Chatterjee Services", "Ganguly Logistics", "Dey Exports",
    "Banerjee Steel", "Mukherjee Agro",
]

TAX_SLABS = [
    (0.05, "IGST"),
    (0.12, "IGST"),
    (0.18, "IGST"),
    (0.28, "IGST"),
    (0.09, "CGST_SGST"),  # 9+9 intra-state
]

LEDGER_ACCOUNTS = [
    "Purchase - Raw Material", "Purchase - Capital Goods", "Purchase - Services",
    "Purchase - Packaging", "Purchase - Consumables", "Purchase - Machinery",
]

VEHICLE_PREFIXES = ["MH12", "DL01", "KA03", "TN09", "GJ05", "RJ14", "UP32"]

FILING_DATES_OFFSET = {
    "GSTR-1":  45,   # ~15th of next month
    "GSTR-3B": 20,
}


# ════════════════════════════════════════════════════════════════════════════════
# HELPERS
# ════════════════════════════════════════════════════════════════════════════════

def make_gstin(state_code: str) -> str:
    """Generate a syntactically valid-looking 15-char GSTIN."""
    pan_chars = "".join(random.choices(string.ascii_uppercase, k=5))
    pan_digits = "".join(random.choices(string.digits, k=4))
    pan_last = random.choice(string.ascii_uppercase)
    entity = str(random.randint(1, 9))
    return f"{state_code}{pan_chars}{pan_digits}{pan_last}{entity}Z5"


def make_irn() -> str:
    return uuid.uuid4().hex


def filing_date_for(invoice_date: str, return_type: str) -> str:
    d = datetime.fromisoformat(invoice_date)
    # File on ~20th of next month
    month_end = d.replace(day=28) + timedelta(days=4)
    next_month_start = month_end - timedelta(days=month_end.day - 1)
    filing = next_month_start + timedelta(days=FILING_DATES_OFFSET[return_type])
    return filing.date().isoformat()


def period_of(invoice_date: str) -> str:
    d = datetime.fromisoformat(invoice_date)
    return d.strftime("%Y-%m")


def rand_date(start: str, days: int) -> str:
    d = datetime.fromisoformat(start) + timedelta(days=random.randint(0, days))
    return d.date().isoformat()


def eway_valid_upto(generated_date: str, distance_km: int) -> str:
    days = max(1, distance_km // 200)
    d = datetime.fromisoformat(generated_date) + timedelta(days=days)
    return d.date().isoformat()


# ════════════════════════════════════════════════════════════════════════════════
# GENERATOR
# ════════════════════════════════════════════════════════════════════════════════

def generate(count: int = 200, start_date: str = "2026-01-01") -> None:
    random.seed(42)  # reproducible

    # Create supplier and buyer pools
    n_suppliers = max(15, count // 8)
    n_buyers = max(8, count // 15)

    suppliers = []
    supplier_names = {}
    for i in range(n_suppliers):
        sc = random.choice(STATE_CODES)
        gstin = make_gstin(sc)
        name = COMPANY_NAMES[i % len(COMPANY_NAMES)] + f" ({sc})"
        suppliers.append(gstin)
        supplier_names[gstin] = name

    buyers = []
    buyer_names = {}
    for i in range(n_buyers):
        sc = random.choice(STATE_CODES)
        gstin = make_gstin(sc)
        name = "Buyer - " + COMPANY_NAMES[(i + 5) % len(COMPANY_NAMES)]
        buyers.append(gstin)
        buyer_names[gstin] = name

    # Containers
    gstr1_rows = []
    gstr2b_rows = []
    gstr3b_map: dict[tuple, dict] = {}   # (gstin, period) → aggregated row
    pr_rows = []
    irn_rows = []
    ewb_rows = []

    # Track which (supplier, period) pairs got GSTR-3B and which not
    gstr3b_missing: set[tuple] = set()

    for i in range(count):
        inv_id = f"INV{str(i + 1).zfill(5)}"
        supplier_gstin = random.choice(suppliers)
        buyer_gstin = random.choice(buyers)
        invoice_date = rand_date(start_date, 90)
        filing_period = period_of(invoice_date)

        # Tax slab
        rate, tax_type = random.choice(TAX_SLABS)
        taxable_value = round(random.uniform(5000, 300000), 2)
        invoice_value = round(taxable_value * (1 + rate), 2)

        if tax_type == "IGST":
            igst = round(taxable_value * rate, 2)
            cgst = 0.0
            sgst = 0.0
        else:
            igst = 0.0
            cgst = round(taxable_value * 0.09, 2)
            sgst = round(taxable_value * 0.09, 2)

        total_tax = igst + cgst + sgst

        # ── Mismatch injection ──────────────────────────────────────────────
        # A) 10% invoices: buyer claims but supplier never filed GSTR-1
        in_gstr1 = random.random() > 0.10

        # B) 15% of GSTR-1 filers: supplier filed GSTR-1 but NOT GSTR-3B
        supplier_files_gstr3b = not (in_gstr1 and random.random() < 0.15)
        if in_gstr1 and not supplier_files_gstr3b:
            gstr3b_missing.add((supplier_gstin, filing_period))

        # C) 8% have tax mismatch between GSTR-1 and GSTR-2B
        if random.random() < 0.08:
            gstr2b_tax = round(total_tax * random.uniform(0.65, 1.45), 2)
            itc_available = gstr2b_tax
        else:
            gstr2b_tax = total_tax
            itc_available = total_tax

        # D) High-value invoices ≥ ₹5L: 20% will miss IRN
        needs_irn = invoice_value >= 500_000
        has_irn = needs_irn and (random.random() > 0.20)

        # ── GSTR-1 ────────────────────────────────────────────────────────
        if in_gstr1:
            irn_val = make_irn() if has_irn else ""
            gstr1_rows.append({
                "invoice_id":     inv_id,
                "supplier_gstin": supplier_gstin,
                "buyer_gstin":    buyer_gstin,
                "invoice_date":   invoice_date,
                "invoice_value":  invoice_value,
                "taxable_value":  taxable_value,
                "igst":           igst,
                "cgst":           cgst,
                "sgst":           sgst,
                "filing_period":  filing_period,
                "return_type":    "GSTR-1",
                "irn":            irn_val,
                "status":         "filed",
            })

        # ── GSTR-2B ───────────────────────────────────────────────────────
        gstr2b_rows.append({
            "invoice_id":     inv_id,
            "supplier_gstin": supplier_gstin,
            "buyer_gstin":    buyer_gstin,
            "invoice_date":   invoice_date,
            "invoice_value":  invoice_value,
            "taxable_value":  taxable_value,
            "igst":           igst,
            "cgst":           cgst,
            "sgst":           sgst,
            "filing_period":  filing_period,
            "itc_available":  itc_available,
            "itc_eligibility": "eligible",
            "source":         "GSTR-1",
        })

        # ── GSTR-3B (aggregate per supplier+period) ───────────────────────
        if supplier_files_gstr3b:
            key = (supplier_gstin, filing_period)
            if key not in gstr3b_map:
                gstr3b_map[key] = {
                    "gstin":             supplier_gstin,
                    "filing_period":     filing_period,
                    "return_type":       "GSTR-3B",
                    "total_taxable_value": 0.0,
                    "total_igst":        0.0,
                    "total_cgst":        0.0,
                    "total_sgst":        0.0,
                    "itc_claimed_igst":  0.0,
                    "itc_claimed_cgst":  0.0,
                    "itc_claimed_sgst":  0.0,
                    "filing_date":       filing_date_for(invoice_date, "GSTR-3B"),
                    "status":            "filed",
                }
            gstr3b_map[key]["total_taxable_value"] += taxable_value
            gstr3b_map[key]["total_igst"] += igst
            gstr3b_map[key]["total_cgst"] += cgst
            gstr3b_map[key]["total_sgst"] += sgst

        # ── Purchase Register ─────────────────────────────────────────────
        pr_rows.append({
            "pr_id":            f"PR{str(i + 1).zfill(5)}",
            "invoice_id":       inv_id,
            "supplier_gstin":   supplier_gstin,
            "buyer_gstin":      buyer_gstin,
            "invoice_date":     invoice_date,
            "invoice_value":    invoice_value,
            "taxable_value":    taxable_value,
            "igst":             igst,
            "cgst":             cgst,
            "sgst":             sgst,
            "accounting_period": filing_period,
            "ledger_account":   random.choice(LEDGER_ACCOUNTS),
            "itc_booked":       itc_available,
            "itc_period":       filing_period,
        })

        # ── e-Invoice (IRN) ────────────────────────────────────────────────
        irn_val = make_irn() if has_irn else ""
        irn_rows.append({
            "irn":                irn_val,
            "invoice_id":         inv_id,
            "supplier_gstin":     supplier_gstin,
            "buyer_gstin":        buyer_gstin,
            "invoice_date":       invoice_date,
            "invoice_value":      invoice_value,
            "taxable_value":      taxable_value,
            "igst":               igst,
            "cgst":               cgst,
            "sgst":               sgst,
            "irn_status":         "active" if has_irn else "",
            "irn_generated_date": invoice_date if has_irn else "",
            "cancel_date":        "",
        })

        # ── e-Way Bill ─────────────────────────────────────────────────────
        needs_ewb = invoice_value >= 50_000
        has_ewb = needs_ewb and (random.random() > 0.15)
        if has_ewb:
            distance_km = random.randint(50, 1500)
            vehicle = random.choice(VEHICLE_PREFIXES) + "".join(
                random.choices(string.ascii_uppercase, k=2)
            ) + "".join(random.choices(string.digits, k=4))
            ewb_rows.append({
                "ewb_number":         f"EWB{str(i + 1).zfill(7)}",
                "invoice_id":         inv_id,
                "supplier_gstin":     supplier_gstin,
                "buyer_gstin":        buyer_gstin,
                "transporter_gstin":  make_gstin(random.choice(STATE_CODES)),
                "vehicle_number":     vehicle,
                "invoice_date":       invoice_date,
                "ewb_generated_date": invoice_date,
                "ewb_valid_upto":     eway_valid_upto(invoice_date, distance_km),
                "supply_type":        "outward",
                "invoice_value":      invoice_value,
                "taxable_value":      taxable_value,
                "igst":               igst,
                "cgst":               cgst,
                "sgst":               sgst,
                "distance_km":        distance_km,
                "ewb_status":         "active",
            })

    # ── Write CSVs ────────────────────────────────────────────────────────────
    pd.DataFrame(gstr1_rows).to_csv(DATA_DIR / "gstr1.csv", index=False)
    pd.DataFrame(gstr2b_rows).to_csv(DATA_DIR / "gstr2b.csv", index=False)
    pd.DataFrame(list(gstr3b_map.values())).to_csv(DATA_DIR / "gstr3b.csv", index=False)
    pd.DataFrame(pr_rows).to_csv(DATA_DIR / "purchase_register.csv", index=False)
    pd.DataFrame(irn_rows).to_csv(DATA_DIR / "einvoice.csv", index=False)
    pd.DataFrame(ewb_rows).to_csv(DATA_DIR / "ewaybill.csv", index=False)

    # ── Summary ───────────────────────────────────────────────────────────────
    not_in_gstr1 = count - len(gstr1_rows)
    missing_3b_count = len(gstr3b_missing)
    tax_mismatch = sum(
        1 for g1, g2 in
        zip(
            [r["igst"] + r["cgst"] + r["sgst"] for r in gstr1_rows],
            [r["igst"] + r["cgst"] + r["sgst"] for r in gstr2b_rows[:len(gstr1_rows)]]
        ) if abs(g1 - g2) > 1
    )

    print(f"""
╔══════════════════════════════════════════════════
║  Mock Data Generation Complete
╠══════════════════════════════════════════════════
║  Total invoices       : {count}
║  Suppliers created    : {len(suppliers)}
║  Buyers created       : {len(buyers)}
╠══════════════════════════════════════════════════
║  MISMATCH SCENARIOS INJECTED
║  Missing GSTR-1       : ~{not_in_gstr1} invoices
║  Missing GSTR-3B      : ~{missing_3b_count} supplier-periods
╠══════════════════════════════════════════════════
║  FILES WRITTEN
║  data/gstr1.csv              ({len(gstr1_rows)} rows)
║  data/gstr2b.csv             ({len(gstr2b_rows)} rows)
║  data/gstr3b.csv             ({len(gstr3b_map)} rows)
║  data/purchase_register.csv  ({len(pr_rows)} rows)
║  data/einvoice.csv           ({len(irn_rows)} rows)
║  data/ewaybill.csv           ({len(ewb_rows)} rows)
╚══════════════════════════════════════════════════

Next: python run.py pipeline
""")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate GST mock CSV data")
    parser.add_argument("--count", type=int, default=200,
                        help="Number of invoices to generate (default: 200)")
    parser.add_argument("--start", type=str, default="2026-01-01",
                        help="Start date for invoices (default: 2026-01-01)")
    args = parser.parse_args()
    generate(count=args.count, start_date=args.start)
