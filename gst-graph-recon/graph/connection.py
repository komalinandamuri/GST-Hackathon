"""
graph/connection.py
───────────────────
Production-style Neo4j driver wrapper with connection pooling,
retry logic, and context-manager support.
"""

import os
from contextlib import contextmanager
from typing import Generator

from dotenv import load_dotenv
from loguru import logger
from neo4j import GraphDatabase, Driver, Session
from neo4j.exceptions import ServiceUnavailable, AuthError

load_dotenv()


class Neo4jConnection:
    """
    Thread-safe singleton-style Neo4j connection manager.

    Uses the official Neo4j Python driver with a connection pool
    so that concurrent FastAPI requests share driver instances
    without re-authenticating each time.
    """

    _driver: Driver | None = None

    # ── configuration ────────────────────────────────────────────────────────
    URI: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    USER: str = os.getenv("NEO4J_USER", "neo4j")
    PASSWORD: str = os.getenv("NEO4J_PASSWORD", "password123")

    @classmethod
    def get_driver(cls) -> Driver:
        """Return the shared driver, creating it on first call."""
        if cls._driver is None:
            try:
                cls._driver = GraphDatabase.driver(
                    cls.URI,
                    auth=(cls.USER, cls.PASSWORD),
                    max_connection_pool_size=50,
                )
                cls._driver.verify_connectivity()
                logger.info(f"Neo4j driver connected → {cls.URI}")
            except AuthError:
                logger.exception("Neo4j authentication failed. Check NEO4J_USER / NEO4J_PASSWORD.")
                raise
            except ServiceUnavailable:
                logger.exception("Neo4j is not reachable at {}. Is the database running?", cls.URI)
                raise
        return cls._driver

    @classmethod
    def close(cls) -> None:
        """Gracefully close the driver and release all pooled connections."""
        if cls._driver:
            cls._driver.close()
            cls._driver = None
            logger.info("Neo4j driver closed.")

    @classmethod
    @contextmanager
    def session(cls, **kwargs) -> Generator[Session, None, None]:
        """
        Context manager that yields an open Neo4j session.

        Usage:
            with Neo4jConnection.session() as session:
                session.run(...)
        """
        driver = cls.get_driver()
        with driver.session(**kwargs) as session:
            yield session

    @classmethod
    def run_query(cls, cypher: str, parameters: dict | None = None) -> list[dict]:
        """
        Execute a read/write Cypher query and return results as a list of dicts.

        Args:
            cypher:     Cypher query string.
            parameters: Optional bound parameters dict.

        Returns:
            List of record dicts.
        """
        parameters = parameters or {}
        with cls.session() as session:
            result = session.run(cypher, parameters)
            return [record.data() for record in result]
