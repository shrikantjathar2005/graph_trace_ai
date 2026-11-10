"""
Domain models for repository-wide entity resolution and software relationships.

This module defines structured, evidence-backed relationship records and resolution
status enums adhering to Clean Architecture and Knowledge Graph provenance standards.
"""

from enum import Enum
from typing import Dict, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field
from src.parsers.models import RepositoryExtractionResult


class RelationshipType(str, Enum):
    """
    Taxonomy of software knowledge graph edge types.

    Why:
        Standardizes relationship labels for downstream Neo4j persistence
        and graph traversal queries.
    """
    CONTAINS = "CONTAINS"
    DEFINES = "DEFINES"
    CONTAINS_METHOD = "CONTAINS_METHOD"
    IMPORTS = "IMPORTS"
    CALLS = "CALLS"
    EXTENDS = "EXTENDS"
    IMPLEMENTS = "IMPLEMENTS"
    TESTS = "TESTS"


class ResolutionStatus(str, Enum):
    """
    Records the confidence and certainty of relationship resolution.

    Why:
        Guarantees explainability by clearly marking which relationships
        are verified facts versus unresolved external or ambiguous references.
    """
    DETERMINISTIC = "deterministic"
    AMBIGUOUS = "ambiguous"
    UNRESOLVED_EXTERNAL = "unresolved_external"
    UNRESOLVED_DYNAMIC = "unresolved_dynamic"
    UNRESOLVED_LOCAL = "unresolved_local"


class RelationshipNature(str, Enum):
    """
    Distinguishes verifiable structural facts from candidate inferences.

    Why:
        Enforces Rule 4: never present an inferred relationship as a verified fact.
    """
    DETERMINISTIC = "deterministic"
    INFERRED = "inferred"
    VERIFIED = "verified"


class ExtractedRelationship(BaseModel):
    """
    Represents an evidence-backed relationship between two software entities.

    What:
        Contains source, target, type, line coordinates, extraction method,
        and resolution provenance.
    Why:
        Directly populates Neo4j edges with full auditable evidence fields.
    """
    model_config = ConfigDict(frozen=True)

    relationship_id: str = Field(..., description="Deterministic unique identifier for the relationship.")
    source_entity_id: str = Field(..., description="Entity ID of origin node.")
    target_entity_id: Optional[str] = Field(None, description="Entity ID of destination node (None if unresolved).")
    source_symbol_key: str = Field(..., description="Stable cross-snapshot symbol key of origin.")
    target_symbol_key: Optional[str] = Field(None, description="Stable cross-snapshot symbol key of destination.")
    relationship_type: RelationshipType = Field(..., description="Category of relationship (CALLS, EXTENDS, etc.).")
    source_file: str = Field(..., description="Relative POSIX path where relationship originates.")
    start_line: int = Field(..., ge=1, description="1-based starting line.")
    end_line: int = Field(..., ge=1, description="1-based ending line.")
    start_column: Optional[int] = Field(default=None, description="0-based starting column.")
    end_column: Optional[int] = Field(default=None, description="0-based ending column.")
    extraction_method: str = Field(default="static_symbol_resolution", description="Method used to establish link.")
    resolution_status: ResolutionStatus = Field(..., description="Certainty status of the relationship.")
    relationship_nature: RelationshipNature = Field(default=RelationshipNature.DETERMINISTIC, description="Deterministic vs Inferred.")
    snapshot_id: str = Field(..., description="Snapshot identifier.")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Confidence score.")
    metadata: Dict[str, str] = Field(default_factory=dict, description="Diagnostic attributes (caller context, expression, etc.).")


class ResolvedSnapshotGraph(BaseModel):
    """
    Complete resolved graph dataset for an entire repository snapshot.

    What:
        Aggregates all resolved structural and cross-file relationships,
        along with repository-wide symbol metrics.
    Why:
        Serves as the boundary contract passed to Member 2 (Knowledge Graph Engine)
        for Neo4j graph batch insertion.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str = Field(..., description="Snapshot identifier.")
    repository_name: str = Field(..., description="Name of the repository.")
    total_nodes: int = Field(..., ge=0, description="Total entities (files, classes, functions, methods).")
    total_relationships: int = Field(..., ge=0, description="Total relationship records generated.")
    deterministic_relationships_count: int = Field(..., ge=0, description="Count of confirmed deterministic edges.")
    unresolved_relationships_count: int = Field(..., ge=0, description="Count of external/unresolved call or import sites.")
    relationships: Tuple[ExtractedRelationship, ...] = Field(default_factory=tuple, description="Immutable tuple of relationship records.")
    symbol_table: Dict[str, str] = Field(default_factory=dict, description="Lookup table mapping symbol keys to snapshot entity IDs.")
    extraction_result: Optional[RepositoryExtractionResult] = Field(default=None, description="Underlying raw AST extraction result.")
