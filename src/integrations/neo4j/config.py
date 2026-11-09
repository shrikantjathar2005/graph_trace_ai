"""
Neo4j database connection configuration for GraphTrace AI.

Provides environment-based configuration for connecting to a local
Neo4j Community Edition instance, enforcing zero-cost local execution
and secure handling of database credentials.
"""

import os
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class Neo4jConfig(BaseModel):
    """
    Immutable configuration parameters for Neo4j database connectivity.

    Attributes:
        uri: Bolt or Neo4j URI (e.g., 'bolt://localhost:7687').
        user: Username for database authentication.
        password: Password for database authentication (masked in representations).
        database: Target Neo4j database name (default: 'neo4j').
        max_connection_lifetime_sec: Maximum connection lifetime in pool.
        max_connection_pool_size: Maximum pool size.
        connection_timeout_sec: Socket connection timeout in seconds.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    uri: str = Field(default_factory=lambda: os.environ.get("NEO4J_URI", "bolt://localhost:7687"))
    user: str = Field(default_factory=lambda: os.environ.get("NEO4J_USER", "neo4j"))
    password: str = Field(default_factory=lambda: os.environ.get("NEO4J_PASSWORD", "neo4j123"))
    database: str = Field(default_factory=lambda: os.environ.get("NEO4J_DATABASE", "neo4j"))
    max_connection_lifetime_sec: int = Field(default=3600, ge=60)
    max_connection_pool_size: int = Field(default=50, ge=1)
    connection_timeout_sec: float = Field(default=30.0, ge=1.0)

    def __repr__(self) -> str:
        """Prevent password leakage in debug representations and logs."""
        masked_pwd = "****" if self.password else "<empty>"
        return (
            f"Neo4jConfig(uri={self.uri!r}, user={self.user!r}, password={masked_pwd!r}, "
            f"database={self.database!r}, pool_size={self.max_connection_pool_size})"
        )

    def __str__(self) -> str:
        return self.__repr__()


def get_neo4j_config(
    uri: Optional[str] = None,
    user: Optional[str] = None,
    password: Optional[str] = None,
    database: Optional[str] = None,
) -> Neo4jConfig:
    """
    Factory creating a Neo4jConfig instance, prioritizing explicit arguments
    over environment variables, falling back to local defaults.
    """
    kwargs = {}
    if uri is not None:
        kwargs["uri"] = uri
    if user is not None:
        kwargs["user"] = user
    if password is not None:
        kwargs["password"] = password
    if database is not None:
        kwargs["database"] = database
    return Neo4jConfig(**kwargs)
