"""
Snapshot routes for GraphTrace AI API.

Provides snapshot-level metrics and entity querying/filtering.
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.graph.graph_reader import GraphReader
from src.api.dependencies import get_graph_reader
from src.api.schemas.response import (
    EntityDetailResponse,
    PaginatedEntitiesResponse,
    SnapshotMetricsResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/snapshots", tags=["Snapshots"])


@router.get(
    "/{snapshot_id}/metrics",
    response_model=SnapshotMetricsResponse,
    summary="Get snapshot graph metrics and node/relationship distributions",
    description="Returns aggregate counts of graph nodes and relationships grouped by specific type.",
)
def get_snapshot_metrics(
    snapshot_id: str,
    reader: GraphReader = Depends(get_graph_reader),
) -> SnapshotMetricsResponse:
    """
    Retrieve node and relationship distributions for a specific snapshot.

    Purpose:
        Provide high-level structural counts and metrics for visualization dashboards.
    Arguments:
        snapshot_id: Target snapshot identifier.
        reader: Injected GraphReader instance.
    Return Value:
        SnapshotMetricsResponse detailing node and relationship totals.
    Exceptions Raised:
        HTTPException 404: If the snapshot does not exist in the database.
    """
    snapshot = reader.get_snapshot(snapshot_id)
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{snapshot_id}' not found.",
        )

    metrics = reader.count_nodes_and_relationships(snapshot_id)
    return SnapshotMetricsResponse(
        snapshot_id=metrics.snapshot_id,
        node_counts=metrics.node_counts,
        relationship_counts=metrics.relationship_counts,
        total_nodes=metrics.total_nodes,
        total_relationships=metrics.total_relationships,
    )


@router.get(
    "/{snapshot_id}/entities",
    response_model=PaginatedEntitiesResponse,
    summary="Search, filter, and paginate entities within a snapshot",
    description="Enables filtering entities by type, substring search on name/qualname, and file path.",
)
def get_snapshot_entities(
    snapshot_id: str,
    entity_type: Optional[str] = Query(None, description="Filter by node type: Class, Function, Method, SourceFile"),
    query: Optional[str] = Query(None, description="Substring search on entity name or qualified name"),
    file_path: Optional[str] = Query(None, description="Filter entities by source file path substring"),
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(50, ge=1, le=200, description="Max items to return (1-200)"),
    reader: GraphReader = Depends(get_graph_reader),
) -> PaginatedEntitiesResponse:
    """
    Query entities in a snapshot with filtering and pagination.
    """
    snapshot = reader.get_snapshot(snapshot_id)
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{snapshot_id}' not found.",
        )

    entities, total = reader.search_entities(
        snapshot_id=snapshot_id,
        entity_type=entity_type,
        query=query,
        file_path=file_path,
        skip=skip,
        limit=limit,
    )

    items = [
        EntityDetailResponse(
            id=e.id,
            name=e.name,
            qualified_name=e.qualified_name,
            type=e.label,
            file_path=e.file_path,
            start_line=e.start_line,
            end_line=e.end_line,
            symbol_key=e.symbol_key,
            snapshot_id=e.snapshot_id or snapshot_id,
            docstring=e.docstring,
        )
        for e in entities
    ]

    return PaginatedEntitiesResponse(
        total=total,
        skip=skip,
        limit=limit,
        items=items,
    )
