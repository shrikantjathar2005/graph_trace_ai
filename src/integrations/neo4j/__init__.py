"""
Neo4j integration package for GraphTrace AI.

Provides database configuration, connection management, and repository abstractions.
"""

from src.integrations.neo4j.config import Neo4jConfig, get_neo4j_config
from src.integrations.neo4j.driver import (
    Neo4jDriverFactory,
    GraphError,
    GraphConnectionError,
    GraphQueryError,
    GraphConstraintError,
)
from src.integrations.neo4j.repository import Neo4jRepository

__all__ = [
    "Neo4jConfig",
    "get_neo4j_config",
    "Neo4jDriverFactory",
    "Neo4jRepository",
    "GraphError",
    "GraphConnectionError",
    "GraphQueryError",
    "GraphConstraintError",
]
