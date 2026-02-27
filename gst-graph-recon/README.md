# GST Reconciliation — Knowledge Graph Engine

> **Enterprise-grade GST reconciliation using Neo4j Knowledge Graphs.**  
> Demonstrates that GST reconciliation is fundamentally a **graph traversal problem**, not flat table matching.

---

## Architecture Overview

```
CSV Files (GSTR-1/2B/3B/IRN/EWB)
        ↓  ingestion/load_data.py
Neo4j Knowledge Graph
        ↓  reconciliation/engine.py
Mismatch Detection + Risk Scoring + Explainability
        ↓  api/main.py (FastAPI)
REST API Endpoints
        ↓  dashboard/app.py (Streamlit)
Interactive Dashboard
```

## Graph Schema

| Node        | Key Property   | Description                          |
|-------------|----------------|--------------------------------------|
| `Taxpayer`  | `gstin`        | Supplier or buyer entity             |
| `Invoice`   | `invoice_id`   | Tax invoice (GSTR-1 / GSTR-2B)      |
| `Return`    | `return_id`    | GSTR-1 or GSTR-3B filing            |
| `IRN`       | `irn`          | e-Invoice reference number           |
| `EWayBill`  | `ewb_number`   | Transport document                   |

| Relationship   | From → To             | Meaning                          |
|----------------|-----------------------|----------------------------------|
| `SUPPLIED`     | Taxpayer → Invoice    | Supplier issued this invoice     |
| `CLAIMED_BY`   | Invoice → Taxpayer    | Buyer claims ITC on this invoice |
| `FILED`        | Taxpayer → Return     | Taxpayer submitted this return   |
| `HAS_IRN`      | Invoice → IRN         | Invoice has electronic IRN       |
| `HAS_EWAY_BILL`| Invoice → EWayBill    | Invoice has transport doc        |

## Mismatch Detection (Multi-Hop Traversal)

| Type                    | Graph Traversal                                      | Risk Score |
|-------------------------|------------------------------------------------------|------------|
| `claimed_not_in_gstr1`  | Buyer-2B → Invoice → no Supplier-GSTR-1             | +50        |
| `missing_gstr3b`        | Invoice → Supplier → GSTR-1 but no GSTR-3B          | +70        |
| `tax_amount_mismatch`   | Invoice.gstr1_tax ≠ Invoice.gstr2b_tax               | +40        |
| `missing_irn`           | Invoice(value≥5L) → no IRN node                      | +30        |

**Risk Tiers:** 0–39 = Low · 40–79 = Medium · 80+ = High

## Quick Start

### Prerequisites
- Python 3.10+
- Neo4j 5.x (Desktop or Docker)

### 1. Neo4j Setup

```bash
# Option A: Docker
docker run -d \
  --name neo4j-gst \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/password123 \
  neo4j:5

# Option B: Neo4j Desktop — create a database with password "password123"
```

### 2. Python Environment

```bash
cd gst-graph-recon
pip install -r requirements.txt
```

### 3. Configure

```bash
# Edit .env with your Neo4j credentials
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password123
```

### 4. Run the Pipeline

```bash
# Load data + run reconciliation
python run.py pipeline

# OR step by step:
python run.py schema      # Apply constraints/indexes
python run.py ingest      # Load CSV → Neo4j
python run.py reconcile   # Detect mismatches + score risk
```

### 5. Start the API

```bash
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
# Swagger UI: http://localhost:8000/docs
```

### 6. Start the Dashboard

```bash
streamlit run dashboard/app.py
# Opens: http://localhost:8501
```

## API Reference

| Method | Endpoint                    | Description                           |
|--------|-----------------------------|---------------------------------------|
| GET    | `/summary`                  | KPI totals, ITC at risk               |
| GET    | `/mismatches`               | All mismatches (`?tier=High/Medium/Low`) |
| GET    | `/high-risk`                | High-risk mismatches only             |
| GET    | `/vendor-risk`              | Vendor compliance ranking             |
| GET    | `/vendor-risk/{gstin}`      | Full profile for one supplier         |
| GET    | `/audit-trail/{invoice_id}` | Multi-hop audit trail for one invoice |
| GET    | `/invoice/{invoice_id}`     | Alias for audit trail                 |
| GET    | `/invoices`                 | All invoices (paginated)              |
| POST   | `/admin/ingest`             | Trigger ingestion                     |
| POST   | `/admin/reconcile`          | Trigger reconciliation                |

## Folder Structure

```
gst-graph-recon/
├── data/                    # Mock CSV files
│   ├── gstr1.csv            # Outward supplies (supplier)
│   ├── gstr2b.csv           # ITC auto-populated (buyer)
│   ├── gstr3b.csv           # Tax payment returns
│   ├── purchase_register.csv
│   ├── einvoice.csv         # IRN records
│   └── ewaybill.csv
├── graph/
│   ├── connection.py        # Neo4j driver (singleton pool)
│   ├── schema.py            # Constraints + indexes
│   └── queries.py           # All Cypher queries (centralised)
├── ingestion/
│   └── load_data.py         # CSV → Neo4j (idempotent MERGE)
├── reconciliation/
│   ├── engine.py            # Mismatch orchestrator
│   ├── risk_scoring.py      # Rule-based scoring engine
│   └── explainability.py    # Audit explanation generator
├── api/
│   └── main.py              # FastAPI REST layer
├── dashboard/
│   └── app.py               # Streamlit UI
├── run.py                   # CLI bootstrap
├── requirements.txt
└── .env                     # Neo4j credentials
```

## Mock Data Scenarios

The mock data includes deliberate mismatch scenarios:

| Invoice | Mismatch                                    | Expected Risk |
|---------|---------------------------------------------|---------------|
| INV003  | IGST differs: GSTR-1=₹3,600 vs 2B=₹4,200  | Medium        |
| INV005  | No IRN despite ₹11,800 value (below 5L)     | Low           |
| INV009  | In GSTR-2B but supplier not in GSTR-1       | High          |
| INV010  | Supplier GSTR-1 filed, GSTR-3B missing      | High          |
| INV011  | In GSTR-2B but supplier not in GSTR-1       | High          |
| INV013  | In GSTR-2B but supplier not in GSTR-1       | High          |
| INV014  | In GSTR-2B but supplier not in GSTR-1       | High          |
| INV015  | High value, cross-checked correctly         | Low           |

## Key Design Decisions

1. **Neo4j MERGE** — All ingestion uses `MERGE` to guarantee idempotency.  
2. **Write-back pattern** — Reconciliation results are stored as properties on Invoice nodes, making the graph the single source of truth.  
3. **Centralised Cypher** — All queries live in `graph/queries.py`; no raw Cypher in API or dashboard layers.  
4. **Explainability** — Every mismatch gets a deterministic natural-language explanation with root cause + remediation.  
5. **Vendor scoring** — Compliance score is computed via graph traversal (`Taxpayer → SUPPLIED → mismatched Invoices`).
