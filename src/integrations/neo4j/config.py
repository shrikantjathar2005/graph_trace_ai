"""
Neo4j database connection configuration for GraphTrace AI.

Provides environment-based configuration for connecting to a local
Neo4j Community Edition instance, enforcing zero-cost local execution
and secure handling of database credentials without hardcoded secrets.
"""

import os
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse, urlunparse
from pydantic import BaseModel, ConfigDict, Field


def load_env_file(filepath: Optional[Path] = None) -> None:
    """
    Safely loads key-value pairs from a local .env file into os.environ if not already set.
    Avoids requiring third-party libraries like python-dotenv (₹0 dependency footprint).
    """
    env_path = filepath or (Path(__file__).resolve().parent.parent.parent.parent / ".env")
    if env_path.is_file():
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip("'\"")
                    if key and key not in os.environ:
                        os.environ[key] = val
        except Exception:
            pass


# Automatically load local .env if present
load_env_file()


def sanitize_uri(uri: str) -> str:
    """
    Strips embedded user credentials from a URI string to prevent secret leakage
    in logs, representations, and exception messages.

    Args:
        uri: Raw database connection URI.

    Returns:
        Sanitized URI with credentials stripped if present.
    """
    if not uri:
        return ""
    try:
        parsed = urlparse(uri)
        if parsed.username or parsed.password:
            host_port = parsed.hostname or ""
            if parsed.port:
                host_port = f"{host_port}:{parsed.port}"
            sanitized = parsed._replace(netloc=host_port)
            return urlunparse(sanitized)
        return uri
    except Exception:
        return "<sanitized-uri>"


class Neo4jConfig(BaseModel):
    """
    Immutable configuration parameters for Neo4j database connectivity.

    Security Invariant:
        Database passwords are NEVER hardcoded. They must be supplied
        via the NEO4J_PASSWORD environment variable or explicit constructor injection.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    uri: str = Field(default_factory=lambda: os.environ.get("NEO4J_URI", "bolt://localhost:7687"))
    user: str = Field(default_factory=lambda: os.environ.get("NEO4J_USER", "neo4j"))
    password: Optional[str] = Field(default_factory=lambda: os.environ.get("NEO4J_PASSWORD", None))
    database: str = Field(default_factory=lambda: os.environ.get("NEO4J_DATABASE", "neo4j"))
    max_connection_lifetime_sec: int = Field(default=3600, ge=60)
    max_connection_pool_size: int = Field(default=50, ge=1)
    connection_timeout_sec: float = Field(default=30.0, ge=1.0)

    @property
    def sanitized_uri(self) -> str:
        """Return the URI with any userinfo stripped."""
        return sanitize_uri(self.uri)

    def __repr__(self) -> str:
        """Prevent password and embedded credential leakage in debug representations."""
        masked_pwd = "****" if self.password else "<none>"
        return (
            f"Neo4jConfig(uri={self.sanitized_uri!r}, user={self.user!r}, password={masked_pwd!r}, "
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
    over environment variables, falling back to local non-secret defaults.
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
