"""
Neo4j driver lifecycle management and connection factory for GraphTrace AI.

Encapsulates database connectivity, session creation, and health verification
using the official Neo4j Python Driver, strictly isolated from domain and API layers.
"""

from typing import Optional
import logging
from neo4j import GraphDatabase, Driver, Session
from neo4j.exceptions import (
    ServiceUnavailable,
    AuthError,
    ConstraintError,
    Neo4jError,
)

from src.integrations.neo4j.config import Neo4jConfig, get_neo4j_config, sanitize_uri

logger = logging.getLogger(__name__)


class GraphError(Exception):
    """Base exception for all GraphTrace AI knowledge graph operations."""
    pass


class GraphConnectionError(GraphError):
    """Raised when connectivity to the Neo4j database cannot be established."""
    pass


class GraphQueryError(GraphError):
    """Raised when Cypher execution encounters a database or transaction error."""
    pass


class GraphConstraintError(GraphError):
    """Raised when a graph schema constraint is violated."""
    pass


class Neo4jDriverFactory:
    """
    Manages the lifecycle of the Neo4j driver and active sessions.

    Maintains a single driver instance per configuration to benefit
    from internal connection pooling.
    """

    def __init__(self, config: Optional[Neo4jConfig] = None):
        """
        Initialize factory with optional configuration.
        Defaults to local environment settings if omitted.
        """
        self.config = config or get_neo4j_config()
        self._driver: Optional[Driver] = None

    @property
    def driver(self) -> Driver:
        """
        Lazily instantiate or return existing Neo4j Driver instance.
        """
        if self._driver is None:
            try:
                auth = (self.config.user, self.config.password) if self.config.password else None
                self._driver = GraphDatabase.driver(
                    self.config.uri,
                    auth=auth,
                    max_connection_lifetime=self.config.max_connection_lifetime_sec,
                    max_connection_pool_size=self.config.max_connection_pool_size,
                    connection_timeout=self.config.connection_timeout_sec,
                )
                logger.info(
                    "Initialized Neo4j driver for URI: %s (DB: %s)",
                    self.config.sanitized_uri,
                    self.config.database,
                )
            except Exception as e:
                sanitized_err = sanitize_uri(str(e))
                raise GraphConnectionError(f"Failed to initialize Neo4j driver: {sanitized_err}") from e
        return self._driver

    def verify_connectivity(self) -> bool:
        """
        Actively verifies connection to the database.

        Returns:
            True if connection and authentication succeed.

        Raises:
            GraphConnectionError: If database is unreachable or authentication fails.
        """
        try:
            self.driver.verify_connectivity()
            return True
        except AuthError as e:
            hint = " Verify that NEO4J_PASSWORD is set in environment." if not self.config.password else ""
            raise GraphConnectionError(
                f"Authentication failed for user '{self.config.user}' at {self.config.sanitized_uri}.{hint}"
            ) from e
        except ServiceUnavailable as e:
            raise GraphConnectionError(
                f"Cannot connect to Neo4j instance at {self.config.sanitized_uri}: Service unavailable."
            ) from e
        except Exception as e:
            sanitized_err = sanitize_uri(str(e))
            raise GraphConnectionError(
                f"Error connecting to Neo4j at {self.config.sanitized_uri}: {sanitized_err}"
            ) from e

    def get_session(self, database: Optional[str] = None) -> Session:
        """
        Create a new managed Neo4j session.

        Args:
            database: Target database name (defaults to configured database).
        """
        target_db = database or self.config.database
        return self.driver.session(database=target_db)

    def close(self) -> None:
        """Gracefully close all pooled connections in the driver."""
        if self._driver is not None:
            try:
                self._driver.close()
                logger.info("Neo4j driver connection pool closed.")
            finally:
                self._driver = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
