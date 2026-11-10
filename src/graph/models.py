"""
Domain and data transfer models for the Knowledge Graph persistence and retrieval layers.
"""

from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field


class SnapshotStatus(str, Enum):
    """Lifecycle status for repository snapshot ingestion."""
    STAGING = "staging"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class NodeLabel(str, Enum):
    """Permitted node labels in the Knowledge Graph schema."""
    REPOSITORY = "Repository"
    SNAPSHOT = "Snapshot"
    SOURCE_FILE = "SourceFile"
    MODULE = "Module"
    CLASS = "Class"
    FUNCTION = "Function"
    METHOD = "Method"
    REQUIREMENT = "Requirement"
    TEST_CASE = "TestCase"


class PersistenceResult(BaseModel):
    """
    Summary of a snapshot persistence operation.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    repository_id: str
    status: SnapshotStatus
    nodes_created: int
    relationships_created: int
    unresolved_relationships_recorded: int
    duration_ms: float
    error_message: Optional[str] = None


class GraphSnapshotInfo(BaseModel):
    """
    Metadata describing an ingested repository snapshot stored in Neo4j.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    repository_id: str
    repository_name: str
    content_hash: str
    status: SnapshotStatus
    created_at: str
    node_count: int = 0
    relationship_count: int = 0
    error_message: Optional[str] = None


class RepositoryInfo(BaseModel):
    """
    Metadata describing a repository stored in Neo4j.
    """
    model_config = ConfigDict(frozen=True)

    repository_id: str
    name: str
    created_at: Optional[str] = None
    snapshot_count: int = 0


class EntityGraphNode(BaseModel):
    """
    Detailed representation of a code symbol node retrieved from Neo4j.
    """
    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    name: str
    qualified_name: Optional[str] = None
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    symbol_key: Optional[str] = None
    snapshot_id: Optional[str] = None
    docstring: Optional[str] = None
    properties: Dict[str, Any] = Field(default_factory=dict)


class EvidenceRelationship(BaseModel):
    """
    Relationship retrieved from Neo4j with full provenance evidence.
    """
    model_config = ConfigDict(frozen=True)

    relationship_id: str
    source_entity_id: str
    target_entity_id: str
    relationship_type: str
    source_file: str
    start_line: int
    end_line: int
    start_column: Optional[int] = None
    end_column: Optional[int] = None
    extraction_method: str
    resolution_status: str
    relationship_nature: str
    confidence: float
    snapshot_id: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CallerNode(BaseModel):
    """
    Information on an incoming caller of a function or method.
    """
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
    relationship_nature: str = "deterministic"
    resolution_status: str = "deterministic"


class DependencyEdge(BaseModel):
    """
    Information on an outgoing dependency from a function or class.
    """
    model_config = ConfigDict(frozen=True)

    target_id: str
    target_name: str
    target_type: str
    relationship_type: str
    target_file: Optional[str] = None
    target_start_line: Optional[int] = None
    relationship_id: str
    relationship_nature: str = "deterministic"
    resolution_status: str = "deterministic"


class GraphMetrics(BaseModel):
    """
    Summary counts of nodes and relationships by type for a snapshot.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    node_counts: Dict[str, int]
    relationship_counts: Dict[str, int]
    total_nodes: int
    total_relationships: int


class GraphEdgeItem(BaseModel):
    """
    Edge item within a snapshot graph response.
    """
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


class SnapshotGraphData(BaseModel):
    """
    Combined container of nodes and edges representing a snapshot graph.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    nodes: List[EntityGraphNode]
    edges: List[GraphEdgeItem]
    total_nodes: int
    total_edges: int
