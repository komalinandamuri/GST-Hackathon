"""
graph/schema.py
───────────────
Defines and applies the Neo4j graph schema:
  • Uniqueness constraints  (prevent duplicate nodes)
  • Property existence constraints
  • Vector / full-text indexes (optional, for future LLM search)

Run once on fresh database:
    python -m graph.schema
"""

from loguru import logger
from graph.connection import Neo4jConnection


# ── Constraint definitions ────────────────────────────────────────────────────

CONSTRAINTS: list[tuple[str, str]] = [
    # (constraint_name, Cypher statement)
    (
        "unique_gstin",
        "CREATE CONSTRAINT unique_gstin IF NOT EXISTS "
        "FOR (g:GSTIN) REQUIRE g.gstin IS UNIQUE",
    ),
    (
        "unique_invoice",
        "CREATE CONSTRAINT unique_invoice IF NOT EXISTS "
        "FOR (i:Invoice) REQUIRE i.invoice_id IS UNIQUE",
    ),
    (
        "unique_irn",
        "CREATE CONSTRAINT unique_irn IF NOT EXISTS "
        "FOR (r:IRN) REQUIRE r.irn IS UNIQUE",
    ),
    (
        "unique_ewaybill",
        "CREATE CONSTRAINT unique_ewb IF NOT EXISTS "
        "FOR (e:EWayBill) REQUIRE e.ewb_number IS UNIQUE",
    ),
    (
        "unique_return",
        "CREATE CONSTRAINT unique_return IF NOT EXISTS "
        "FOR (ret:Return) REQUIRE ret.return_id IS UNIQUE",
    ),
    (
        "unique_taxpayer",
        "CREATE CONSTRAINT unique_taxpayer IF NOT EXISTS "
        "FOR (t:Taxpayer) REQUIRE t.gstin IS UNIQUE",
    ),
]

# ── Index definitions (range indexes for frequent filter fields) ──────────────

INDEXES: list[tuple[str, str]] = [
    (
        "idx_invoice_period",
        "CREATE INDEX idx_invoice_period IF NOT EXISTS "
        "FOR (i:Invoice) ON (i.filing_period)",
    ),
    (
        "idx_invoice_status",
        "CREATE INDEX idx_invoice_status IF NOT EXISTS "
        "FOR (i:Invoice) ON (i.status)",
    ),
    (
        "idx_return_period",
        "CREATE INDEX idx_return_period IF NOT EXISTS "
        "FOR (r:Return) ON (r.filing_period)",
    ),
    (
        "idx_taxpayer_gstin",
        "CREATE INDEX idx_taxpayer_gstin IF NOT EXISTS "
        "FOR (t:Taxpayer) ON (t.gstin)",
    ),
]


def apply_schema() -> None:
    """Apply all constraints and indexes to the connected Neo4j instance."""
    logger.info("Applying graph schema constraints and indexes...")

    # Apply constraints
    for name, cypher in CONSTRAINTS:
        try:
            Neo4jConnection.run_query(cypher)
            logger.debug(f"  ✓ Constraint applied: {name}")
        except Exception as exc:
            logger.warning(f"  ✗ Constraint '{name}' skipped: {exc}")

    # Apply indexes
    for name, cypher in INDEXES:
        try:
            Neo4jConnection.run_query(cypher)
            logger.debug(f"  ✓ Index applied: {name}")
        except Exception as exc:
            logger.warning(f"  ✗ Index '{name}' skipped: {exc}")

    logger.info("Schema setup complete.")


def verify_schema() -> dict:
    """Return a summary of existing constraints and indexes."""
    constraints = Neo4jConnection.run_query("SHOW CONSTRAINTS")
    indexes = Neo4jConnection.run_query("SHOW INDEXES")
    return {
        "constraints": len(constraints),
        "indexes": len(indexes),
        "constraint_names": [c.get("name") for c in constraints],
    }


if __name__ == "__main__":
    apply_schema()
    summary = verify_schema()
    logger.info(f"Schema verification: {summary}")
