"""
api/main.py
───────────
FastAPI REST API for the GST Reconciliation Knowledge Graph.

Principles:
  • No business logic in this file — all logic lives in graph/queries.py
    and the reconciliation package.
  • Pydantic response models for self-documenting, validated responses.
  • Structured error handling with meaningful HTTP status codes.

Run:
    uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
"""

import os
import sys
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Path as FPath
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field

# Allow import from project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from graph import queries
from graph.connection import Neo4jConnection
from reconciliation.engine import run_reconciliation
from ingestion.load_data import run_ingestion
from ml.vendor_predictor import predict_vendor_risks
from ml.anomaly_detector import detect_anomalies
from ml.trend_analyzer import compute_vendor_trends, compute_portfolio_trend

# ════════════════════════════════════════════════════════════════════════════════
# APP SETUP
# ════════════════════════════════════════════════════════════════════════════════

app = FastAPI(
    title="GST Reconciliation Knowledge Graph API",
    description=(
        "Enterprise-grade GST reconciliation engine powered by Neo4j Knowledge Graphs. "
        "Detects ITC mismatches, classifies risk, and generates explainable audit trails."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Allow Streamlit and browser clients to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ════════════════════════════════════════════════════════════════════════════════
# PYDANTIC RESPONSE MODELS
# ════════════════════════════════════════════════════════════════════════════════

class SummaryResponse(BaseModel):
    total_invoices:        int   = Field(..., description="Total invoices in graph")
    total_mismatches:      int   = Field(..., description="Invoices with mismatches")
    total_taxpayers:       int   = Field(..., description="Unique taxpayer GSTINs")
    total_itc_at_risk:     float = Field(..., description="Total ITC at risk in ₹")
    matched_amount:        float = Field(..., description="Total value of matched invoices")
    risk_distribution:     list  = Field(..., description="Count by risk tier")


class MismatchRecord(BaseModel):
    invoice_id:     str
    invoice_value:  Optional[float] = None
    taxable_value:  Optional[float] = None
    igst:           Optional[float] = None
    cgst:           Optional[float] = None
    sgst:           Optional[float] = None
    filing_period:  Optional[str]   = None
    mismatch_type:  Optional[str]   = None
    risk_score:     Optional[int]   = None
    risk_tier:      Optional[str]   = None
    supplier_gstin: Optional[str]   = None
    supplier_name:  Optional[str]   = None
    buyer_gstin:    Optional[str]   = None
    buyer_name:     Optional[str]   = None


class VendorRisk(BaseModel):
    gstin:            str
    name:             Optional[str]   = None
    compliance_score: Optional[float] = None
    risk_tier:        Optional[str]   = None
    total_invoices:   Optional[int]   = None
    mismatch_count:   Optional[int]   = None
    mismatch_rate:    Optional[float] = None
    itc_at_risk:      Optional[float] = None
    avg_risk_score:   Optional[float] = None


class AuditTrail(BaseModel):
    invoice_id:       str
    invoice_date:     Optional[str]   = None
    invoice_value:    Optional[float] = None
    taxable_value:    Optional[float] = None
    igst:             Optional[float] = None
    cgst:             Optional[float] = None
    sgst:             Optional[float] = None
    filing_period:    Optional[str]   = None
    in_gstr1:         Optional[bool]  = None
    in_gstr2b:        Optional[bool]  = None
    mismatch_flag:    Optional[bool]  = None
    mismatch_type:    Optional[str]   = None
    risk_score:       Optional[int]   = None
    risk_tier:        Optional[str]   = None
    explanation:      Optional[str]   = None
    supplier_gstin:   Optional[str]   = None
    supplier_name:    Optional[str]   = None
    buyer_gstin:      Optional[str]   = None
    buyer_name:       Optional[str]   = None
    irn:              Optional[str]   = None
    irn_status:       Optional[str]   = None
    ewb_number:       Optional[str]   = None
    gstr1_filing_date:  Optional[str] = None
    gstr3b_filing_date: Optional[str] = None


class ReconciliationResult(BaseModel):
    status:           str
    total_mismatches: int
    by_type:          dict


class MLVendorPrediction(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    gstin:                  str
    name:                   Optional[str]   = None
    compliance_score:       Optional[float] = None
    total_invoices:         Optional[int]   = None
    mismatch_count:         Optional[int]   = None
    mismatch_rate:          Optional[float] = None
    avg_risk_score:         Optional[float] = None
    high_risk_probability:  Optional[float] = None
    risk_label_predicted:   Optional[str]   = None
    model_confidence:       Optional[float] = None
    top_risk_factors:       Optional[list]  = None


class AnomalyRecord(BaseModel):
    invoice_id:       str
    supplier_gstin:   Optional[str]   = None
    invoice_value:    Optional[float] = None
    total_tax:        Optional[float] = None
    tax_ratio:        Optional[float] = None
    filing_period:    Optional[str]   = None
    mismatch_flag:    Optional[bool]  = None
    risk_score:       Optional[int]   = None
    anomaly_score:    Optional[float] = None
    is_anomaly:       Optional[bool]  = None
    anomaly_reasons:  Optional[list]  = None


class VendorTrend(BaseModel):
    gstin:                str
    name:                 Optional[str]   = None
    trajectory:           Optional[str]   = None
    slope:                Optional[float] = None
    periods_active:       Optional[int]   = None
    latest_mismatch_rate: Optional[float] = None
    peak_itc_at_risk:     Optional[float] = None
    periods:              Optional[list]  = None


# ════════════════════════════════════════════════════════════════════════════════
# LIFECYCLE
# ════════════════════════════════════════════════════════════════════════════════

@app.on_event("startup")
async def startup():
    """Verify Neo4j connectivity on startup."""
    try:
        Neo4jConnection.get_driver()
        logger.success("API started — Neo4j connection verified.")
    except Exception as exc:
        logger.error(f"Could not connect to Neo4j: {exc}")


@app.on_event("shutdown")
async def shutdown():
    Neo4jConnection.close()


# ════════════════════════════════════════════════════════════════════════════════
# UTILITY ENDPOINTS
# ════════════════════════════════════════════════════════════════════════════════

@app.get("/health", tags=["System"])
def health_check():
    """Simple liveness probe."""
    return {"status": "ok", "service": "gst-graph-recon"}


@app.post("/admin/ingest", tags=["Admin"])
def trigger_ingestion():
    """
    (Re)load CSV data into Neo4j. Idempotent — safe to call multiple times.
    Typically run once at start-up or when data files are updated.
    """
    try:
        result = run_ingestion()
        return {"status": "success", "ingested": result}
    except Exception as exc:
        logger.exception("Ingestion failed")
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/admin/reconcile", tags=["Admin"], response_model=ReconciliationResult)
def trigger_reconciliation():
    """
    Run the full reconciliation pass.
    Detects mismatches, scores risk, writes results back to the graph.
    """
    try:
        result = run_reconciliation(reset=True)
        return {
            "status":           "success",
            "total_mismatches": result["total_mismatches"],
            "by_type":          result["by_type"],
        }
    except Exception as exc:
        logger.exception("Reconciliation failed")
        raise HTTPException(status_code=500, detail=str(exc))


# ════════════════════════════════════════════════════════════════════════════════
# CORE ENDPOINTS
# ════════════════════════════════════════════════════════════════════════════════

@app.get("/summary", tags=["Analytics"], response_model=SummaryResponse)
def get_summary():
    """
    Dashboard summary: totals, ITC at risk, risk distribution.
    """
    try:
        graph_stats = queries.get_graph_summary()
        itc_stats   = queries.get_itc_at_risk()
        risk_dist   = queries.get_risk_distribution()
        matched_val = queries.get_matched_amount()

        return {
            "total_invoices":    graph_stats.get("total_invoices", 0),
            "total_mismatches":  graph_stats.get("mismatch_count", 0),
            "total_taxpayers":   graph_stats.get("total_taxpayers", 0),
            "total_itc_at_risk": itc_stats.get("total_itc_at_risk", 0.0),
            "matched_amount":    matched_val,
            "risk_distribution": risk_dist,
        }
    except Exception as exc:
        logger.exception("Summary query failed")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/mismatches", tags=["Reconciliation"], response_model=list[MismatchRecord])
def get_mismatches(
    tier: Optional[str] = Query(
        None,
        description="Filter by risk tier: High | Medium | Low",
        pattern="^(High|Medium|Low)$",
    )
):
    """
    All invoice mismatches, optionally filtered by risk tier.
    Ordered by risk score descending (highest risk first).
    """
    try:
        if tier:
            return queries.find_mismatches_by_tier(tier)
        return queries.find_all_mismatches()
    except Exception as exc:
        logger.exception("Mismatch query failed")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/high-risk", tags=["Reconciliation"], response_model=list[MismatchRecord])
def get_high_risk_mismatches():
    """Shortcut: all High tier mismatches."""
    try:
        return queries.find_mismatches_by_tier("High")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/vendor-risk", tags=["Vendor Compliance"], response_model=list[VendorRisk])
def get_all_vendor_risks():
    """
    Ranked list of all supplier GSTINs by compliance score.
    Worst performers appear first.
    """
    try:
        return queries.get_all_vendor_risks()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get(
    "/vendor-risk/{gstin}",
    tags=["Vendor Compliance"],
    response_model=dict,
)
def get_vendor_risk(
    gstin: str = FPath(..., description="15-character GSTIN of the supplier"),
):
    """
    Full compliance profile for a single vendor GSTIN including
    all mismatch invoices and risk tier breakdown.
    """
    try:
        data = queries.get_vendor_risk_by_gstin(gstin)
        if not data:
            raise HTTPException(
                status_code=404, detail=f"Vendor GSTIN '{gstin}' not found in graph."
            )
        return data
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get(
    "/audit-trail/{invoice_id}",
    tags=["Audit"],
    response_model=AuditTrail,
)
def get_audit_trail(
    invoice_id: str = FPath(..., description="Invoice ID (e.g., INV001)"),
):
    """
    Complete multi-hop audit trail for a single invoice.

    Traversal path in graph:
      Buyer → Invoice → Supplier → GSTR-1 Return → GSTR-3B Return → IRN → EWayBill

    Returns all reconciliation findings, explanations, and document links.
    """
    try:
        data = queries.get_audit_trail(invoice_id)
        if not data:
            raise HTTPException(
                status_code=404, detail=f"Invoice '{invoice_id}' not found."
            )
        return data
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Audit trail query failed for {invoice_id}")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/invoice/{invoice_id}", tags=["Invoices"], response_model=AuditTrail)
def get_invoice(invoice_id: str):
    """Alias for /audit-trail/{invoice_id} — full invoice profile."""
    return get_audit_trail(invoice_id)


@app.get("/invoices", tags=["Invoices"])
def list_invoices(
    limit: int = Query(100, ge=1, le=500, description="Max number of invoices to return")
):
    """Paginated list of all invoices in the graph."""
    try:
        return queries.get_all_invoices(limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ════════════════════════════════════════════════════════════════════════════════
# ML / PREDICTIVE ENDPOINTS
# ════════════════════════════════════════════════════════════════════════════════

@app.get(
    "/ml/vendor-predictions",
    tags=["ML Predictions"],
    response_model=list[MLVendorPrediction],
)
def ml_vendor_predictions():
    """
    Logistic Regression predictions for every supplier.

    Returns high_risk_probability (0–1), predicted risk tier, model confidence,
    and the top 3 graph features driving each prediction.
    Sorted by probability descending — worst offenders first.
    """
    try:
        return predict_vendor_risks()
    except Exception as exc:
        logger.exception("ML vendor prediction failed")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get(
    "/ml/anomalies",
    tags=["ML Predictions"],
    response_model=list[AnomalyRecord],
)
def ml_anomaly_detection(
    only_flagged: bool = Query(False, description="Return only anomalous invoices")
):
    """
    Isolation Forest anomaly detection across all invoices.

    Surfaces invoices with unusual value/tax/filing patterns that fall
    outside the statistical norm — even if not yet flagged by rule-based rules.
    Sorted by anomaly_score descending.
    """
    try:
        results = detect_anomalies()
        if only_flagged:
            results = [r for r in results if r["is_anomaly"]]
        return results
    except Exception as exc:
        logger.exception("Anomaly detection failed")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get(
    "/ml/trends",
    tags=["ML Predictions"],
)
def ml_vendor_trends():
    """
    Quarter-over-quarter compliance trend analysis for every supplier.

    Returns per-vendor trajectory (Improving / Stable / Deteriorating),
    linear slope of mismatch rate, and period-by-period breakdown.
    Also returns portfolio-level trend.
    """
    try:
        vendor_trends    = compute_vendor_trends()
        portfolio_trend  = compute_portfolio_trend()
        return {
            "vendor_trends":   vendor_trends,
            "portfolio_trend": portfolio_trend,
        }
    except Exception as exc:
        logger.exception("Trend analysis failed")
        raise HTTPException(status_code=500, detail=str(exc))
