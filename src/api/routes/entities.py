"""
Entity routes for GraphTrace AI API.

Provides granular code symbol lookup, caller discovery, callee exploration,
multi-hop dependency traversal, and class inheritance hierarchies.
"""

import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.graph.graph_reader import GraphReader
from src.traversal.traversal_service import TraversalService
from src.traversal.models import TraversalDirection, TraversalFilter
from src.api.dependencies import get_graph_reader, get_traversal_service
from src.api.schemas.response import (
    CalleeItemResponse,
    CallerItemResponse,
    ClassHierarchyResponse,
    DependencyGraphResponse,
    EntityDetailResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/entities", tags=["Entities"])


@router.get(
    "/{entity_id:path}/dependencies",
    response_model=DependencyGraphResponse,
    summary="Traverse multi-hop dependencies",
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
    except (ValueError, HTTPException):
        raise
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


@router.get(
    "/{entity_id:path}/callers",
    response_model=List[CallerItemResponse],
    summary="Get direct callers of an entity",
    description="Returns all functions or methods directly invoking the target entity within a snapshot.",
)
def get_entity_callers(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    reader: GraphReader = Depends(get_graph_reader),
) -> List[CallerItemResponse]:
    """
    Retrieve direct callers for a function or method.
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

    callers = reader.find_incoming_callers(entity_id=entity_id, snapshot_id=resolved_snapshot_id)
    return [
        CallerItemResponse(
            caller_id=c.caller_id,
            caller_name=c.caller_name,
            caller_type=c.caller_type,
            caller_file=c.caller_file,
            caller_start_line=c.caller_start_line,
            call_site_line=c.call_site_line,
            call_site_column=c.call_site_column,
            relationship_id=c.relationship_id,
            confidence=c.confidence,
        )
        for c in callers
    ]


@router.get(
    "/{entity_id:path}/callees",
    response_model=List[CalleeItemResponse],
    summary="Get direct callees and outgoing dependencies of an entity",
    description="Returns all functions, methods, or classes directly referenced or invoked by this entity.",
)
def get_entity_callees(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    reader: GraphReader = Depends(get_graph_reader),
) -> List[CalleeItemResponse]:
    """
    Retrieve direct callees and outgoing dependencies from an entity.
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

    callees = reader.find_outgoing_dependencies(entity_id=entity_id, snapshot_id=resolved_snapshot_id)
    return [
        CalleeItemResponse(
            target_id=c.target_id,
            target_name=c.target_name,
            target_type=c.target_type,
            relationship_type=c.relationship_type,
            target_file=c.target_file,
            target_start_line=c.target_start_line,
            relationship_id=c.relationship_id,
        )
        for c in callees
    ]


@router.get(
    "/{entity_id:path}/hierarchy",
    response_model=ClassHierarchyResponse,
    summary="Get class inheritance hierarchy",
    description="Returns direct parents, ancestors, children, and descendants for a class entity.",
)
def get_entity_class_hierarchy(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    max_depth: int = Query(5, ge=1, le=10, description="Max inheritance depth to explore"),
    limit: int = Query(100, ge=1, le=1000, description="Max classes to return"),
    include_heuristic: bool = Query(False, description="Whether to include heuristic relationships"),
    reader: GraphReader = Depends(get_graph_reader),
    traversal_service: TraversalService = Depends(get_traversal_service),
) -> ClassHierarchyResponse:
    """
    Retrieve inheritance hierarchy tree for a class entity.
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

    try:
        res = traversal_service.get_class_hierarchy(
            class_id=entity_id,
            snapshot_id=resolved_snapshot_id,
            max_depth=max_depth,
            limit=limit,
            include_heuristic=include_heuristic,
        )
    except Exception as e:
        logger.exception("Error exploring class hierarchy for %s: %s", entity_id, e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve class hierarchy: {str(e)}",
        ) from e

    return ClassHierarchyResponse(
        class_id=res.class_id,
        class_name=res.class_name,
        snapshot_id=res.snapshot_id,
        direct_parents=list(res.direct_parents),
        ancestors=list(res.ancestors),
        direct_children=list(res.direct_children),
        descendants=list(res.descendants),
        edges=list(res.edges),
    )


@router.get(
    "/{entity_id:path}",
    response_model=EntityDetailResponse,
    summary="Get entity details by identifier",
    description="Returns detailed metadata, source coordinates, qualified name, and symbol key for a code entity.",
)
def get_entity_detail(
    entity_id: str,
    reader: GraphReader = Depends(get_graph_reader),
) -> EntityDetailResponse:
    """
    Retrieve entity details for a specified code symbol node.
    """
    entity = reader.get_entity(entity_id)
    if not entity:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity '{entity_id}' not found.",
        )

    return EntityDetailResponse(
        id=entity.id,
        name=entity.name,
        qualified_name=entity.qualified_name,
        type=entity.label,
        file_path=entity.file_path,
        start_line=entity.start_line,
        end_line=entity.end_line,
        symbol_key=entity.symbol_key,
        snapshot_id=entity.snapshot_id,
        docstring=entity.docstring,
    )
