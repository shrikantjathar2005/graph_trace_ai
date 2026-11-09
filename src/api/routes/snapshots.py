"""
Snapshot routes for GraphTrace AI API.

Provides snapshot-level metrics and entity querying/filtering.
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.graph.graph_reader import GraphReader
from src.api.dependencies import get_graph_reader, get_source_store
from src.services.source_store import (
    SourceStore,
    SourceStoreError,
    SourceNotFoundError,
    SourcePathSecurityError,
    SourceIntegrityError,
)
from src.api.schemas.response import (
    EntityDetailResponse,
    GraphEdgeResponse,
    GraphNodeResponse,
    PaginatedEntitiesResponse,
    SnapshotGraphResponse,
    SnapshotMetricsResponse,
    SourceCodeResponse,
    SourceLineResponse,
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


@router.get(
    "/{snapshot_id}/source",
    response_model=SourceCodeResponse,
    summary="Retrieve actual source code slice for an entity in a snapshot",
    description="Returns verified source text with context lines, line numbers, and file digest.",
)
def get_snapshot_entity_source(
    snapshot_id: str,
    entity_id: str = Query(..., description="Target entity identifier (e.g. func:snap1:file.py:name)"),
    context_lines: int = Query(10, ge=0, le=50, description="Lines of context before and after target entity"),
    max_lines: int = Query(500, ge=1, le=1000, description="Maximum lines of source to return"),
    reader: GraphReader = Depends(get_graph_reader),
    source_store: SourceStore = Depends(get_source_store),
) -> SourceCodeResponse:
    """
    Retrieve original source-code text for a graph entity within a completed snapshot.

    Purpose:
        Enables code inspection directly within the frontend for functions, classes, and methods
        with exact coordinate highlighting and configurable contextual lines.
    Arguments:
        snapshot_id: Target snapshot identifier.
        entity_id: Unique entity identifier within the snapshot.
        context_lines: Number of surrounding context lines to retrieve (default: 10).
        reader: Injected GraphReader instance.
        source_store: Injected SourceStore instance.
    Return Value:
        SourceCodeResponse with line items and slice content.
    Exceptions Raised:
        HTTPException 404: If snapshot or entity is not found, or source file is missing.
        HTTPException 400: If path traversal or security violation is detected.
        HTTPException 500: If file cannot be read or decoded.
    """
    snapshot = reader.get_snapshot(snapshot_id)
    status_val = snapshot.status.value if (snapshot and hasattr(snapshot.status, "value")) else (str(snapshot.status) if snapshot else "")
    if not snapshot or status_val.lower() != "completed":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Completed snapshot '{snapshot_id}' not found.",
        )

    if not source_store.has_snapshot(snapshot_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source artifacts for snapshot '{snapshot_id}' not found in storage.",
        )

    entity = reader.get_entity(entity_id)
    if not entity or (entity.snapshot_id and entity.snapshot_id != snapshot_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity '{entity_id}' not found in snapshot '{snapshot_id}'.",
        )

    rel_path = entity.file_path
    if not rel_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Entity '{entity_id}' does not have an associated source file path.",
        )

    try:
        slice_result = source_store.get_source_slice(
            snapshot_id=snapshot_id,
            relative_path=rel_path,
            start_line=entity.start_line,
            end_line=entity.end_line,
            context_lines=context_lines,
            max_lines=max_lines,
        )
    except SourceNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except SourcePathSecurityError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except SourceIntegrityError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except SourceStoreError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

    lines = [
        SourceLineResponse(
            line_number=line.line_number,
            content=line.content,
            is_target=line.is_target,
        )
        for line in slice_result.lines
    ]

    return SourceCodeResponse(
        snapshot_id=slice_result.snapshot_id,
        entity_id=entity.id,
        entity_name=entity.name,
        entity_type=entity.label,
        file_path=slice_result.file_path,
        start_line=slice_result.start_line,
        end_line=slice_result.end_line,
        slice_start_line=slice_result.start_line,
        slice_end_line=slice_result.end_line,
        target_start_line=slice_result.target_start_line,
        target_end_line=slice_result.target_end_line,
        total_lines=slice_result.total_file_lines,
        content=slice_result.content,
        lines=lines,
        source_hash=slice_result.source_hash,
        sha256_hash=slice_result.source_hash,
        encoding=slice_result.encoding,
        is_truncated=slice_result.is_truncated,
        target_truncated=slice_result.target_truncated,
        truncation_reason=slice_result.truncation_reason,
    )
