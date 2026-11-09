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
    GraphEdgeResponse,
    GraphNodeResponse,
    PaginatedEntitiesResponse,
    SnapshotGraphResponse,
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


@router.get(
    "/{snapshot_id}/graph",
    response_model=SnapshotGraphResponse,
    summary="Get complete bounded snapshot graph for visualization",
    description="Returns nodes and relationships together with evidentiary metadata for interactive graph canvases.",
)
def get_snapshot_graph(
    snapshot_id: str,
    node_limit: int = Query(500, ge=1, le=1000, description="Max entity nodes to return (1-1000)"),
    edge_limit: int = Query(1000, ge=1, le=2000, description="Max relationships to return (1-2000)"),
    reader: GraphReader = Depends(get_graph_reader),
) -> SnapshotGraphResponse:
    """
    Retrieve bounded connected graph for a completed snapshot.

    Purpose:
        Provide graph nodes and interconnecting edges in a single payload for canvas visualization.
    Arguments:
        snapshot_id: Target snapshot identifier.
        node_limit: Maximum nodes to return.
        edge_limit: Maximum edges to return.
        reader: Injected GraphReader instance.
    Return Value:
        SnapshotGraphResponse with nodes and edges.
    Exceptions Raised:
        HTTPException 404: If snapshot is not found or not completed.
    """
    snapshot = reader.get_snapshot(snapshot_id)
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{snapshot_id}' not found.",
        )

    graph_data = reader.get_snapshot_graph(
        snapshot_id=snapshot_id,
        node_limit=node_limit,
        edge_limit=edge_limit,
    )

    if graph_data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{snapshot_id}' has no completed graph data.",
        )

    nodes = [
        GraphNodeResponse(
            id=n.id,
            name=n.name,
            qualified_name=n.qualified_name,
            type=n.label,
            file_path=n.file_path,
            start_line=n.start_line,
            end_line=n.end_line,
            symbol_key=n.symbol_key,
            snapshot_id=n.snapshot_id,
            docstring=n.docstring,
        )
        for n in graph_data.nodes
    ]

    edges = [
        GraphEdgeResponse(
            id=e.id,
            source_id=e.source_id,
            target_id=e.target_id,
            type=e.type,
            source_file=e.source_file,
            start_line=e.start_line,
            end_line=e.end_line,
            start_column=e.start_column,
            end_column=e.end_column,
            relationship_nature=e.relationship_nature,
            confidence=e.confidence,
        )
        for e in graph_data.edges
    ]

    return SnapshotGraphResponse(
        snapshot_id=snapshot_id,
        total_nodes=graph_data.total_nodes,
        total_edges=graph_data.total_edges,
        nodes=nodes,
        edges=edges,
    )
