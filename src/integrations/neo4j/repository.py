"""
Neo4j repository data access abstraction for GraphTrace AI.

Provides transactional query execution, parameter binding, and error mapping
for reading and writing Knowledge Graph structures.
"""

from typing import Any, Dict, List, Optional
import logging
from neo4j import Session
from neo4j.exceptions import ConstraintError, Neo4jError

from src.integrations.neo4j.driver import (
    Neo4jDriverFactory,
    GraphQueryError,
    GraphConstraintError,
)

logger = logging.getLogger(__name__)


class Neo4jRepository:
    """
    Data access layer for executing parameterized Cypher transactions.
    """

    def __init__(self, driver_factory: Neo4jDriverFactory):
        self.driver_factory = driver_factory

    def execute_read(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None,
        database: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Execute a parameterized read query in a managed read transaction.

        Args:
            query: Cypher query string with parameter placeholders.
            parameters: Key-value map of parameters.
            database: Optional target database name.

        Returns:
            List of result records as Python dictionaries.
        """
        params = parameters or {}
        with self.driver_factory.get_session(database=database) as session:
            try:
                def _tx_work(tx):
                    result = tx.run(query, params)
                    return [record.data() for record in result]

                return session.execute_read(_tx_work)
            except Exception as e:
                logger.error("Error executing read Cypher query: %s", e)
                raise GraphQueryError(f"Cypher read error: {e}") from e

    def execute_write(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None,
        database: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Execute a parameterized write query in a managed write transaction.

        Args:
            query: Cypher query string with parameter placeholders.
            parameters: Key-value map of parameters.
            database: Optional target database name.

        Returns:
            Summary dictionary containing counters (nodes_created, relationships_created, etc.).
        """
        params = parameters or {}
        with self.driver_factory.get_session(database=database) as session:
            try:
                def _tx_work(tx):
                    result = tx.run(query, params)
                    summary = result.consume()
                    return {
                        "nodes_created": summary.counters.nodes_created,
                        "nodes_deleted": summary.counters.nodes_deleted,
                        "relationships_created": summary.counters.relationships_created,
                        "relationships_deleted": summary.counters.relationships_deleted,
                        "properties_set": summary.counters.properties_set,
                    }

                return session.execute_write(_tx_work)
            except ConstraintError as e:
                logger.error("Constraint violation during write transaction: %s", e)
                raise GraphConstraintError(f"Schema constraint violation: {e}") from e
            except Neo4jError as e:
                logger.error("Neo4j error during write transaction: %s", e)
                raise GraphQueryError(f"Cypher write error: {e}") from e
            except Exception as e:
                logger.error("Unexpected error during write transaction: %s", e)
                raise GraphQueryError(f"Write transaction error: {e}") from e

    def execute_batch_write(
        self,
        query: str,
        batch: List[Dict[str, Any]],
        batch_param_name: str = "batch",
        database: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Execute an UNWIND batch query in a single transaction.

        Args:
            query: Cypher query using `UNWIND $batch AS item ...`
            batch: List of dictionaries to bind as the batch parameter.
            batch_param_name: Name of the parameter in the query (default 'batch').
            database: Optional target database name.
        """
        if not batch:
            return {
                "nodes_created": 0,
                "nodes_deleted": 0,
                "relationships_created": 0,
                "relationships_deleted": 0,
                "properties_set": 0,
            }

        return self.execute_write(
            query=query,
            parameters={batch_param_name: batch},
            database=database,
        )
