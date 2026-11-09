"""
Domain models and DTOs for the Deterministic Change Impact Analysis Engine.

Defines impact filters, categorization enums, evidentiary relationship records,
and structured analysis results for evaluating potential blast radius of code changes.
All models enforce strict immutability (frozen=True) and explicit provenance.
"""

from enum import Enum
from typing import List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field


class ImpactCategory(str, Enum):
    """
    Categorization of how an entity is affected by a change to the target component.

    Why:
        Separates direct 1-hop dependents from transitive multi-hop dependencies
        and explicitly isolates heuristic/inferred links from verified deterministic facts.
    """
    DIRECT = "direct"
    TRANSITIVE = "transitive"
    HEURISTIC = "heuristic"


class ImpactFilter(BaseModel):
    """
    Search boundaries and criteria for deterministic change impact analysis.

    Attributes:
        snapshot_id: Target completed repository snapshot ID.
        relationship_types: Allowed dependency relationship types (default: CALLS, IMPORTS, EXTENDS).
        max_depth: Maximum reverse dependency traversal depth (bounded 1 to 10, default 3).
        max_entities: Maximum unique impacted entities returned (bounded 1 to 1000, default 100).
        include_heuristic: Whether to include heuristic/inferred relationships (default False).
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_id: str
    relationship_types: Tuple[str, ...] = ("CALLS", "IMPORTS", "EXTENDS")
    max_depth: int = Field(default=3, ge=1, le=10)
    max_entities: int = Field(default=100, ge=1, le=1000)
    include_heuristic: bool = False


class ImpactEvidence(BaseModel):
    """
    Complete evidentiary provenance record for an edge traversed during impact analysis.

    Attributes:
        relationship_id: Deterministic relationship identifier.
        relationship_type: Edge type (CALLS, IMPORTS, EXTENDS).
        source_entity_id: Dependent entity (the component that relies on the target).
        target_entity_id: Depended-upon entity.
        source_file: Relative POSIX path where the dependency originates.
        start_line: 1-indexed line number in source code.
        end_line: 1-indexed ending line number.
        start_column: Optional 0-indexed column offset.
        end_column: Optional 0-indexed ending column offset.
        extraction_method: AST or static resolution method that established the link.
        resolution_status: Certainty status (deterministic, ambiguous, unresolved).
        relationship_nature: Nature of the edge (deterministic, inferred, verified).
        confidence: Extraction certainty score (0.0 to 1.0, e.g. 1.0 for static AST facts;
                    not a statistical probability of runtime failure).
        snapshot_id: Snapshot identifier.
    """
    model_config = ConfigDict(frozen=True)

    relationship_id: str
    relationship_type: str
    source_entity_id: str
    target_entity_id: str
    source_file: str
    start_line: int
    end_line: int
    start_column: Optional[int] = None
    end_column: Optional[int] = None
    extraction_method: str = "static_symbol_resolution"
    resolution_status: str = "deterministic"
    relationship_nature: str = "deterministic"
    confidence: float = 1.0
    snapshot_id: str


class ImpactedEntity(BaseModel):
    """
    A software entity potentially affected by changes to the target component.

    Attributes:
        entity_id: Snapshot-qualified unique identifier of the entity.
        name: Short name of the entity.
        type: Node label (Class, Function, Method, SourceFile, Module).
        qualified_name: Fully qualified symbol path within the module/class.
        file_path: Relative path to the defining source file.
        start_line: 1-indexed starting line number.
        end_line: 1-indexed inclusive ending line number.
        depth: Minimum discovered impact depth (1 = direct, 2+ = transitive).
        category: Impact category (direct, transitive, or heuristic).
        traversed_relationship_types: Distinct relationship types traversed along the representative path.
        has_heuristic_edge: Whether the representative path traversed any non-deterministic edge.
        relationship_nature: Overall nature of the dependency ('deterministic' or 'heuristic').
        resolution_status: Overall resolution status of the dependency.
        representative_path: Ordered sequence of entity IDs from this entity to the target entity.
        intermediate_entities: Ordered sequence of intermediate entity IDs between impacted and target.
        evidence: Ordered list of evidentiary relationships connecting this entity to the target.
    """
    model_config = ConfigDict(frozen=True)

    entity_id: str
    name: str
    type: str
    qualified_name: Optional[str] = None
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    depth: int = 1
    category: ImpactCategory = ImpactCategory.DIRECT
    traversed_relationship_types: Tuple[str, ...] = ()
    has_heuristic_edge: bool = False
    relationship_nature: str = "deterministic"
    resolution_status: str = "deterministic"
    representative_path: Tuple[str, ...] = ()
    intermediate_entities: Tuple[str, ...] = ()
    evidence: Tuple[ImpactEvidence, ...] = ()


class ImpactAnalysisResult(BaseModel):
    """
    Complete deterministic change impact analysis result for a target entity.

    Attributes:
        target_entity_id: The entity selected as the changed component.
        target_name: Name of the changed entity.
        target_type: Type of the changed entity.
        target_file_path: File containing the changed entity.
        target_start_line: Starting line of the changed entity.
        target_end_line: Ending line of the changed entity.
        snapshot_id: Evaluated repository snapshot ID.
        max_depth_requested: Maximum traversal depth requested in filter.
        max_depth_reached: Furthest impact depth reached among discovered dependents.
        total_impacted: Total count of unique impacted entities.
        direct_impact_count: Count of directly affected entities (depth = 1).
        transitive_impact_count: Count of indirectly affected entities (depth >= 2).
        heuristic_impact_count: Count of entities affected through heuristic links.
        direct_entities: Ordered tuple of directly affected entities.
        transitive_entities: Ordered tuple of indirectly affected entities.
        heuristic_entities: Ordered tuple of entities with heuristic dependencies.
        all_entities: Ordered tuple of all unique impacted entities ordered by depth ascending.
        edges: Unique evidentiary edges across all representative impact paths.
    """
    model_config = ConfigDict(frozen=True)

    target_entity_id: str
    target_name: str
    target_type: str
    target_file_path: Optional[str] = None
    target_start_line: Optional[int] = None
    target_end_line: Optional[int] = None
    snapshot_id: str
    max_depth_requested: int
    max_depth_reached: int = 0
    total_impacted: int = 0
    direct_impact_count: int = 0
    transitive_impact_count: int = 0
    heuristic_impact_count: int = 0
    direct_entities: Tuple[ImpactedEntity, ...] = ()
    transitive_entities: Tuple[ImpactedEntity, ...] = ()
    heuristic_entities: Tuple[ImpactedEntity, ...] = ()
    all_entities: Tuple[ImpactedEntity, ...] = ()
    edges: Tuple[ImpactEvidence, ...] = ()
