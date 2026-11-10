"""
Route registration and aggregation for GraphTrace AI API v1.
"""

from fastapi import APIRouter

from src.api.routes.health import router as health_router
from src.api.routes.repositories import router as repositories_router
from src.api.routes.snapshots import router as snapshots_router
from src.api.routes.requirements import router as requirements_router
from src.api.routes.entities import router as entities_router
from src.api.routes.traversal import router as traversal_router
from src.api.routes.testing import router as testing_router
from src.api.routes.evidence import router as evidence_router
from src.api.routes.llm import router as llm_router

api_v1_router = APIRouter(prefix="/api/v1")

api_v1_router.include_router(health_router)
api_v1_router.include_router(repositories_router)
api_v1_router.include_router(snapshots_router)
api_v1_router.include_router(requirements_router)
api_v1_router.include_router(testing_router)
api_v1_router.include_router(evidence_router)
api_v1_router.include_router(llm_router)
api_v1_router.include_router(traversal_router)
api_v1_router.include_router(entities_router)

__all__ = ["api_v1_router"]
