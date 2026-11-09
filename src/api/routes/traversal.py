"""
Graph traversal intelligence routes for GraphTrace AI API.

Provides directed path finding between symbols and cyclic dependency detection.
"""

import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.traversal.traversal_service import TraversalService
from src.traversal.models import TraversalFilter
from src.api.dependencies import get_traversal_service
from src.api.schemas.response import CycleDetectionResponse, PathFindingResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/traversal", tags=["Traversal"])


@router.get(
    "/path",
    response_model=PathFindingResponse,
    summary="Find directed dependency paths connecting two entities",
    description="Discovers all directed paths from start_entity_id to target_entity_id within depth and count limits.",
)
def find_paths_between_entities(
    start_entity_id: str = Query(..., description="Source entity ID"),
    target_entity_id: str = Query(..., description="Target entity ID"),
    snapshot_id: str = Query(..., description="Completed snapshot ID"),
    relationship_types: Optional[List[str]] = Query(None, description="Allowed relationship types (defaults to ['CALLS'])"),
    max_depth: int = Query(5, ge=1, le=10, description="Maximum path length (hops)"),
    limit: int = Query(10, ge=1, le=100, description="Maximum paths to return"),
    include_heuristic: bool = Query(False, description="Whether to include heuristic relationships"),
    traversal_service: TraversalService = Depends(get_traversal_service),
) -> PathFindingResponse:
    """
    Search for directed dependency paths between two entities.

    Purpose:
        Determine if and how two software symbols are connected.
    Arguments:
        start_entity_id: Source entity identifier.
        target_entity_id: Destination entity identifier.
        snapshot_id: Target snapshot identifier.
        relationship_types: Optional allowed edge types.
        max_depth: Maximum hops to search.
        limit: Max paths to return.
        include_heuristic: Whether to include heuristic edges.
        traversal_service: TraversalService dependency.
    Return Value:
        PathFindingResponse detailing discovered paths and shortest distance.
    Exceptions Raised:
        HTTPException 400: If relationship types are invalid or arguments are malformed.
        HTTPException 500: If graph query fails.
    """
    rel_types = tuple(relationship_types) if relationship_types else ("CALLS",)

    try:
        filter_opts = TraversalFilter(
            snapshot_id=snapshot_id,
            relationship_types=rel_types,
            max_depth=max_depth,
            limit=limit,
            include_heuristic=include_heuristic,
        )
        result = traversal_service.find_paths(
            start_entity_id=start_entity_id,
            target_entity_id=target_entity_id,
            filter_opts=filter_opts,
        )
    except (ValueError, HTTPException):
        raise
    except Exception as e:
        logger.exception("Path finding failed between %s and %s: %s", start_entity_id, target_entity_id, e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Path finding query failed: {str(e)}",
        ) from e

    return PathFindingResponse(
        start_entity_id=result.start_entity_id,
        target_entity_id=result.target_entity_id,
        snapshot_id=result.snapshot_id,
        total_paths_found=result.total_paths_found,
        shortest_path_length=result.shortest_path_length,
        paths=list(result.paths),
    )


@router.get(
    "/cycles",
    response_model=CycleDetectionResponse,
    summary="Detect dependency cycles for a snapshot and relationship type",
    description="Identifies recursive loops, circular imports, or circular extensions in canonical form.",
)
def detect_dependency_cycles(
    snapshot_id: str = Query(..., description="Target snapshot ID"),
    relationship_type: str = Query("CALLS", description="Relationship type to analyze (e.g. CALLS, IMPORTS, EXTENDS)"),
    max_depth: int = Query(5, ge=1, le=10, description="Maximum cycle length (1-10)"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum cycles to return"),
    include_heuristic: bool = Query(False, description="Whether to include heuristic relationships"),
    traversal_service: TraversalService = Depends(get_traversal_service),
) -> CycleDetectionResponse:
    """
    Detect cyclic dependencies in the codebase.

    Purpose:
        Identify circular architectural flaws, circular imports, and recursion.
    Arguments:
        snapshot_id: Target snapshot identifier.
        relationship_type: Edge type to inspect.
        max_depth: Max cycle loop length.
        limit: Max cycle structures to return.
        include_heuristic: Whether to consider heuristic edges.
        traversal_service: TraversalService dependency.
    Return Value:
        CycleDetectionResponse with deduplicated canonical cycles.
    Exceptions Raised:
        HTTPException 400: If relationship_type is invalid.
        HTTPException 500: If query execution fails.
    """
    try:
        result = traversal_service.detect_cycles(
            snapshot_id=snapshot_id,
            relationship_type=relationship_type,
            max_depth=max_depth,
            limit=limit,
            include_heuristic=include_heuristic,
        )
    except (ValueError, HTTPException):
        raise
    except Exception as e:
        logger.exception("Cycle detection failed for snapshot %s: %s", snapshot_id, e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Cycle detection query failed: {str(e)}",
        ) from e

    return CycleDetectionResponse(
        snapshot_id=result.snapshot_id,
        relationship_type=result.relationship_type,
        total_cycles=result.total_cycles,
        has_cycles=result.has_cycles,
        cycles=list(result.cycles),
    )
