"""
run.py
──────
Single-entry bootstrap script for the GST Reconciliation system.

Usage:
    python run.py ingest        — load CSV data into Neo4j graph
    python run.py reconcile     — run mismatch detection + risk scoring
    python run.py pipeline      — ingest + reconcile in sequence
    python run.py schema        — apply graph constraints/indexes only
"""

import sys

from loguru import logger


def cmd_schema():
    from graph.schema import apply_schema, verify_schema
    apply_schema()
    logger.info(verify_schema())


def cmd_ingest():
    from ingestion.load_data import run_ingestion
    summary = run_ingestion()
    logger.success(f"Ingestion done: {summary}")


def cmd_reconcile():
    from reconciliation.engine import run_reconciliation
    summary = run_reconciliation()
    logger.success(f"Reconciliation done: {summary}")


def cmd_pipeline():
    cmd_ingest()
    cmd_reconcile()


COMMANDS = {
    "schema":     cmd_schema,
    "ingest":     cmd_ingest,
    "reconcile":  cmd_reconcile,
    "pipeline":   cmd_pipeline,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print("Usage: python run.py [schema | ingest | reconcile | pipeline]")
        sys.exit(1)
    COMMANDS[sys.argv[1]]()
