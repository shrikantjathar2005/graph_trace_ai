"""
Data models and DTOs for the Graph Traversal & Dependency Intelligence Engine.

Defines traversal filters, direction enums, traversed node/edge representations,
path-finding results, cycle detection structures, and class hierarchy trees.
All models enforce strict immutability (frozen=True) and evidentiary provenance.
"""

from enum import Enum
from typing import Any, Dict, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field

from src.graph.models import EvidenceRelationship


class TraversalDirection(str, Enum):
    """
    Direction of graph relationship traversal.
    """
    OUTGOING = "outgoing"
    INCOMING = "incoming"
    BOTH = "both"


class TraversalFilter(BaseModel):
    """
    Filter criteria and search boundaries for graph traversal queries.

    Attributes:
        snapshot_id: Target completed repository snapshot ID.
        relationship_types: Allowed relationship types (e.g., ('CALLS', 'IMPORTS')).
        direction: Direction of edge traversal (OUTGOING, INCOMING, BOTH).
        max_depth: Maximum path traversal depth (bounded between 1 and 10).
        limit: Maximum number of results or paths returned (bounded 1 to 1000).
        include_heuristic: Whether to include heuristic edges (default False: deterministic only).
        target_labels: Optional filter for target node labels (e.g., ('Function', 'Class')).
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_id: str
    relationship_types: Tuple[str, ...] = ("CALLS",)
    direction: TraversalDirection = TraversalDirection.OUTGOING
    max_depth: int = Field(default=3, ge=1, le=10)
    limit: int = Field(default=100, ge=1, le=1000)
    include_heuristic: bool = False
    target_labels: Optional[Tuple[str, ...]] = None


class TraversedEntity(BaseModel):
    """
    Software entity visited during graph traversal.

    Attributes:
        id: Snapshot-qualified entity ID (e.g., 'func:snap1:main.py:process').
        name: Short name of the entity.
        label: Node label (SourceFile, Class, Function, Method).
        file_path: Relative path to the source file defining the entity.
        start_line: 1-indexed starting line number.
        end_line: 1-indexed inclusive ending line number.
        symbol_key: Stable logical symbol identifier across snapshots.
        depth: Distance (in hops) from the root entity of the traversal.
    """
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    label: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    symbol_key: Optional[str] = None
    depth: int = 0


class TraversedEdge(BaseModel):
    """
    Directed relationship traversed between two entities with full evidence.

    Attributes:
        relationship_id: Deterministic relationship identifier.
        source_id: Source entity ID.
        target_id: Target entity ID.
        relationship_type: Edge type (CALLS, IMPORTS, EXTENDS, DEFINES, CONTAINS, CONTAINS_METHOD).
        depth: Traversal depth at which this edge was encountered.
        evidence: Complete evidentiary record with source coordinates and confidence.
    """
    model_config = ConfigDict(frozen=True)

    relationship_id: str
    source_id: str
    target_id: str
    relationship_type: str
    depth: int = 1
    evidence: EvidenceRelationship


class DependencyGraphResult(BaseModel):
    """
    Result of an incoming, outgoing, or multi-hop dependency traversal.

    Attributes:
        root_entity_id: The starting entity ID from which traversal originated.
        snapshot_id: Evaluated snapshot ID.
        direction: Direction of traversal performed.
        max_depth_reached: The furthest depth reached during traversal.
        entities: Unique visited entities (excluding or including root).
        edges: Unique traversed relationships with full provenance.
        total_entities: Total count of visited entities.
        total_edges: Total count of traversed relationships.
    """
    model_config = ConfigDict(frozen=True)

    root_entity_id: str
    snapshot_id: str
    direction: TraversalDirection
    max_depth_reached: int = 0
    entities: Tuple[TraversedEntity, ...] = ()
    edges: Tuple[TraversedEdge, ...] = ()
    total_entities: int = 0
    total_edges: int = 0


class EntityPath(BaseModel):
    """
    An ordered path connecting a start entity to a target entity.

    Attributes:
        start_entity_id: Beginning of the path.
        target_entity_id: Destination of the path.
        length: Number of relationship hops in the path.
        nodes: Ordered sequence of visited entities from start to target.
        edges: Ordered sequence of traversed relationships with evidence.
    """
    model_config = ConfigDict(frozen=True)

    start_entity_id: str
    target_entity_id: str
    length: int
    nodes: Tuple[TraversedEntity, ...]
    edges: Tuple[TraversedEdge, ...]


class PathResult(BaseModel):
    """
    Result of finding paths between two specific entities.

    Attributes:
        start_entity_id: Source entity ID.
        target_entity_id: Destination entity ID.
        snapshot_id: Evaluated snapshot ID.
        paths: Discovered paths ordered by length ascending.
        total_paths_found: Total number of matching paths within limits.
        shortest_path_length: Hop length of the shortest path, or None if disconnected.
    """
    model_config = ConfigDict(frozen=True)

    start_entity_id: str
    target_entity_id: str
    snapshot_id: str
    paths: Tuple[EntityPath, ...] = ()
    total_paths_found: int = 0
    shortest_path_length: Optional[int] = None


class DependencyCycle(BaseModel):
    """
    A detected closed dependency loop.

    Attributes:
        cycle_id: Canonical cycle identifier based on sorted node IDs.
        length: Number of hops in the cycle (1 = self-loop, 2 = mutual, 3+ = multi-node).
        relationship_type: Relationship type forming the cycle.
        entity_ids: Ordered sequence of entity IDs in the cycle (start == end).
        edges: Ordered sequence of traversed edges with full evidence.
    """
    model_config = ConfigDict(frozen=True)

    cycle_id: str
    length: int
    relationship_type: str
    entity_ids: Tuple[str, ...]
    edges: Tuple[TraversedEdge, ...]


class CycleDetectionResult(BaseModel):
    """
    Summary result of cyclic dependency analysis.

    Attributes:
        snapshot_id: Evaluated snapshot ID.
        relationship_type: Analyzed relationship type.
        cycles: Distinct cycles detected within depth and count limits.
        total_cycles: Total number of unique cycles found.
        has_cycles: Boolean flag indicating presence of one or more cycles.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    relationship_type: str
    cycles: Tuple[DependencyCycle, ...] = ()
    total_cycles: int = 0
    has_cycles: bool = False


class ClassHierarchyNode(BaseModel):
    """
    A class node in an inheritance hierarchy tree.

    Attributes:
        class_id: Class entity ID.
        class_name: Name of the class.
        file_path: Relative path to source file.
        start_line: Line number where class is defined.
        distance: Distance in hops (1 = direct parent/child, 2 = grandparent/grandchild).
    """
    model_config = ConfigDict(frozen=True)

    class_id: str
    class_name: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    distance: int = 1


class ClassHierarchyResult(BaseModel):
    """
    Complete class inheritance exploration result for a target class.

    Attributes:
        class_id: Evaluated class entity ID.
        class_name: Name of the evaluated class.
        snapshot_id: Evaluated snapshot ID.
        direct_parents: Immediate superclasses (distance = 1).
        ancestors: Transitive ancestors (distance >= 1) ordered by distance ascending.
        direct_children: Immediate subclasses (distance = 1).
        descendants: Transitive subclasses (distance >= 1) ordered by distance ascending.
        edges: All EXTENDS relationships supporting this hierarchy.
    """
    model_config = ConfigDict(frozen=True)

    class_id: str
    class_name: str
    snapshot_id: str
    direct_parents: Tuple[ClassHierarchyNode, ...] = ()
    ancestors: Tuple[ClassHierarchyNode, ...] = ()
    direct_children: Tuple[ClassHierarchyNode, ...] = ()
    descendants: Tuple[ClassHierarchyNode, ...] = ()
    edges: Tuple[TraversedEdge, ...] = ()
