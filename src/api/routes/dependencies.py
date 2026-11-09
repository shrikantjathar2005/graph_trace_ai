"""
Dependency traversal routes for GraphTrace AI API.

Provides multi-hop dependency exploration, caller analysis, and callee discovery.
"""

import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.graph.graph_reader import GraphReader
from src.traversal.traversal_service import TraversalService
from src.traversal.models import TraversalDirection, TraversalFilter
from src.api.dependencies import get_graph_reader, get_traversal_service
from src.api.schemas.response import DependencyGraphResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/entities", tags=["Dependencies"])


@router.get(
    "/{entity_id:path}/dependencies",
    response_model=DependencyGraphResponse,
    summary="Traverse incoming, outgoing, or bidirectional multi-hop dependencies",
    description="Traverses dependencies starting from the specified entity up to a maximum depth with cycle-safety.",
)
def get_entity_dependencies(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    direction: TraversalDirection = Query(TraversalDirection.OUTGOING, description="Traversal direction: outgoing, incoming, both"),
    max_depth: int = Query(1, ge=1, le=10, description="Maximum traversal depth (1-10 hops)"),
    relationship_types: Optional[List[str]] = Query(None, description="Allowed relationship types (e.g. CALLS, IMPORTS)"),
    include_heuristic: bool = Query(False, description="Whether to include heuristic relationships"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum dependencies to return"),
    reader: GraphReader = Depends(get_graph_reader),
    traversal_service: TraversalService = Depends(get_traversal_service),
) -> DependencyGraphResponse:
    """
    Explore multi-hop dependencies for a given entity.

    Purpose:
        Trace dependency propagation, callers, or callees across the code graph.
    Arguments:
        entity_id: Target entity identifier.
        snapshot_id: Optional snapshot ID override.
        direction: Direction of traversal.
        max_depth: Maximum hops to explore.
        relationship_types: Optional list of relationship types.
        include_heuristic: Whether to include heuristic edges.
        limit: Max nodes/edges.
        reader: GraphReader instance.
        traversal_service: TraversalService instance.
    Return Value:
        DependencyGraphResponse with visited entities and evidentiary edges.
    Exceptions Raised:
        HTTPException 404: If the entity or snapshot is not found.
        HTTPException 400: If invalid relationship types or traversal parameters are passed.
    """
    resolved_snapshot_id = snapshot_id
    if not resolved_snapshot_id:
        entity = reader.get_entity(entity_id)
        if not entity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Entity '{entity_id}' not found.",
            )
        resolved_snapshot_id = entity.snapshot_id

    if not resolved_snapshot_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine snapshot ID for entity. Please supply 'snapshot_id' query parameter.",
        )

    # Convert relationship types list to tuple if provided, else default to CALLS
    rel_types = tuple(relationship_types) if relationship_types else ("CALLS",)

    try:
        filter_opts = TraversalFilter(
            snapshot_id=resolved_snapshot_id,
            relationship_types=rel_types,
            direction=direction,
            max_depth=max_depth,
            limit=limit,
            include_heuristic=include_heuristic,
        )
        result = traversal_service.traverse(entity_id=entity_id, filter_opts=filter_opts)
    except ValueError as ve:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(ve),
        ) from ve
    except Exception as e:
        logger.exception("Error executing dependency traversal for entity %s: %s", entity_id, e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Dependency traversal failed: {str(e)}",
        ) from e

    return DependencyGraphResponse(
        root_entity_id=result.root_entity_id,
        snapshot_id=result.snapshot_id,
        direction=result.direction.value,
        max_depth_reached=result.max_depth_reached,
        total_entities=result.total_entities,
        total_edges=result.total_edges,
        entities=result.entities,
        edges=result.edges,
    )
