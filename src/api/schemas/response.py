"""
Response DTO schemas for GraphTrace AI REST APIs.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field
from src.graph.models import EvidenceRelationship
from src.traversal.models import (
    ClassHierarchyNode,
    DependencyCycle,
    EntityPath,
    TraversedEdge,
    TraversedEntity,
)


class HealthResponse(BaseModel):
    """Health-check response."""
    model_config = ConfigDict(frozen=True)

    status: str = Field(..., description="Application health status ('healthy' or 'degraded')")
    version: str = Field(..., description="GraphTrace AI version")
    neo4j_connected: bool = Field(..., description="Whether Neo4j is responsive")
    neo4j_version: Optional[str] = Field(None, description="Installed Neo4j version")
    database: str = Field(..., description="Target database name")
    timestamp: str = Field(..., description="Current ISO 8601 UTC timestamp")


class RepositoryResponse(BaseModel):
    """Repository summary representation."""
    model_config = ConfigDict(frozen=True)

    repository_id: str
    name: str
    created_at: Optional[str] = None
    snapshot_count: int = 0


class SnapshotResponse(BaseModel):
    """Repository snapshot metadata representation."""
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    repository_id: str
    repository_name: str
    content_hash: str
    status: str
    created_at: str
    node_count: int = 0
    relationship_count: int = 0
    error_message: Optional[str] = None


class SnapshotMetricsResponse(BaseModel):
    """Counts of nodes and relationships by type for a snapshot."""
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    node_counts: Dict[str, int]
    relationship_counts: Dict[str, int]
    total_nodes: int
    total_relationships: int


class GraphNodeResponse(BaseModel):
    """Node item within a snapshot graph response."""
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    qualified_name: Optional[str] = None
    type: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    symbol_key: Optional[str] = None
    snapshot_id: Optional[str] = None
    docstring: Optional[str] = None


class GraphEdgeResponse(BaseModel):
    """Edge item within a snapshot graph response."""
    model_config = ConfigDict(frozen=True)

    id: str
    source_id: str
    target_id: str
    type: str
    source_file: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    start_column: Optional[int] = None
    end_column: Optional[int] = None
    relationship_nature: str = "deterministic"
    confidence: float = 1.0


class SnapshotGraphResponse(BaseModel):
    """Complete bounded snapshot graph with nodes and relationships for visualizers."""
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    total_nodes: int
    total_edges: int
    nodes: List[GraphNodeResponse]
    edges: List[GraphEdgeResponse]


class EntityDetailResponse(BaseModel):
    """Detailed view of an individual code symbol entity."""
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    qualified_name: Optional[str] = None
    type: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    symbol_key: Optional[str] = None
    snapshot_id: Optional[str] = None
    docstring: Optional[str] = None


class PaginatedEntitiesResponse(BaseModel):
    """Paginated entity query result."""
    model_config = ConfigDict(frozen=True)

    total: int
    skip: int
    limit: int
    items: List[EntityDetailResponse]


class CallerItemResponse(BaseModel):
    """Incoming caller summary."""
    model_config = ConfigDict(frozen=True)

    caller_id: str
    caller_name: str
    caller_type: str
    caller_file: str
    caller_start_line: int
    call_site_line: int
    call_site_column: Optional[int] = None
    relationship_id: str
    confidence: float


class CalleeItemResponse(BaseModel):
    """Outgoing dependency summary."""
    model_config = ConfigDict(frozen=True)

    target_id: str
    target_name: str
    target_type: str
    relationship_type: str
    target_file: Optional[str] = None
    target_start_line: Optional[int] = None
    relationship_id: str


class DependencyGraphResponse(BaseModel):
    """Graph traversal response with visited entities and evidentiary edges."""
    model_config = ConfigDict(frozen=True)

    root_entity_id: str
    snapshot_id: str
    direction: str
    max_depth_reached: int
    total_entities: int
    total_edges: int
    entities: List[TraversedEntity]
    edges: List[TraversedEdge]


class PathFindingResponse(BaseModel):
    """Result of path finding query between two entities."""
    model_config = ConfigDict(frozen=True)

    start_entity_id: str
    target_entity_id: str
    snapshot_id: str
    total_paths_found: int
    shortest_path_length: Optional[int] = None
    paths: List[EntityPath]


class CycleDetectionResponse(BaseModel):
    """Result of dependency cycle analysis."""
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    relationship_type: str
    total_cycles: int
    has_cycles: bool
    cycles: List[DependencyCycle]


class ClassHierarchyResponse(BaseModel):
    """Result of class inheritance hierarchy exploration."""
    model_config = ConfigDict(frozen=True)

    class_id: str
    class_name: str
    snapshot_id: str
    direct_parents: List[ClassHierarchyNode]
    ancestors: List[ClassHierarchyNode]
    direct_children: List[ClassHierarchyNode]
    descendants: List[ClassHierarchyNode]
    edges: List[TraversedEdge]


class PipelineUploadResponse(BaseModel):
    """Result of repository ZIP upload and ingestion pipeline execution."""
    model_config = ConfigDict(frozen=True)

    status: str
    repository_id: str
    snapshot_id: str
    repository_name: str
    content_hash: str
    total_files_scanned: int
    nodes_created: int
    relationships_created: int
    duration_ms: float
    message: str
    error_message: Optional[str] = None


class ErrorResponse(BaseModel):
    """Standardized error payload."""
    model_config = ConfigDict(frozen=True)

    error: str
    detail: str
    code: str
