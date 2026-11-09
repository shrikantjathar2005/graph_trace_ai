"""
Knowledge Graph package for GraphTrace AI.

Provides graph persistence, schema management, retrieval services, and query models.
"""

from src.graph.models import (
    SnapshotStatus,
    NodeLabel,
    PersistenceResult,
    GraphSnapshotInfo,
    EntityGraphNode,
    EvidenceRelationship,
    CallerNode,
    DependencyEdge,
    GraphMetrics,
)
from src.graph.schema import (
    SchemaInitializer,
    validate_node_label,
    validate_relationship_type,
    ALLOWLIST_NODE_LABELS,
    ALLOWLIST_RELATIONSHIP_TYPES,
)
from src.graph.graph_writer import GraphWriter
from src.graph.graph_reader import GraphReader

__all__ = [
    "SnapshotStatus",
    "NodeLabel",
    "PersistenceResult",
    "GraphSnapshotInfo",
    "EntityGraphNode",
    "EvidenceRelationship",
    "CallerNode",
    "DependencyEdge",
    "GraphMetrics",
    "SchemaInitializer",
    "validate_node_label",
    "validate_relationship_type",
    "ALLOWLIST_NODE_LABELS",
    "ALLOWLIST_RELATIONSHIP_TYPES",
    "GraphWriter",
    "GraphReader",
]
