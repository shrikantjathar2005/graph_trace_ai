"""
Health check route for GraphTrace AI API.

Verifies application status and Neo4j connectivity.
"""

from datetime import datetime, timezone
import logging
from fastapi import APIRouter, Depends

from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.api.dependencies import get_driver_factory
from src.api.schemas.response import HealthResponse
from src import __version__

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["System"])


@router.get(
    "",
    response_model=HealthResponse,
    summary="Check system health and database connectivity",
    description="Returns current application operational status, Neo4j connectivity, and version metadata.",
)
def check_health(
    factory: Neo4jDriverFactory = Depends(get_driver_factory),
) -> HealthResponse:
    """
    Verify application operational health and Neo4j database connectivity.

    Purpose:
        Provide an operational readiness probe for monitoring tools and frontends.
    Arguments:
        factory: Injected Neo4jDriverFactory instance.
    Return Value:
        HealthResponse DTO containing health status, version, and Neo4j state.
    Exceptions Raised:
        None (failures gracefully reported as degraded status).
    Preconditions:
        Application process is running.
    Postconditions:
        Returns accurate connectivity diagnosis without raising unhandled 500 errors.
    """
    neo4j_connected = False
    neo4j_version = None

    try:
        factory.verify_connectivity()
        server_info = factory.driver.get_server_info()
        neo4j_version = server_info.agent
        neo4j_connected = True
        status = "healthy"
    except Exception as e:
        logger.warning("Health check failed Neo4j connectivity check: %s", e)
        status = "degraded"

    return HealthResponse(
        status=status,
        version=__version__,
        neo4j_connected=neo4j_connected,
        neo4j_version=neo4j_version,
        database=factory.config.database,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
