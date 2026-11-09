"""
Domain models for Requirement-to-Code Traceability (Milestone 2.5).

Defines structured requirement artifacts, implementation mapping records,
mapping statuses (PROPOSED, VERIFIED, REJECTED), mapping methods (MANUAL, HEURISTIC),
and traceability coverage metrics.
All models enforce strict immutability (frozen=True) and explicit provenance.
"""

from enum import Enum
from typing import Any, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field


class RequirementType(str, Enum):
    """Classification of requirement scope and purpose."""
    FUNCTIONAL = "functional"
    NON_FUNCTIONAL = "non_functional"
    SECURITY = "security"
    PERFORMANCE = "performance"
    INTERFACE = "interface"
    RELIABILITY = "reliability"
    OTHER = "other"


class RequirementPriority(str, Enum):
    """Urgency / business priority of a requirement."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MappingStatus(str, Enum):
    """Verification lifecycle status of a requirement-to-code implementation mapping."""
    PROPOSED = "proposed"
    VERIFIED = "verified"
    REJECTED = "rejected"


class MappingMethod(str, Enum):
    """Technique through which the mapping was established."""
    MANUAL = "manual"
    HEURISTIC = "heuristic"


class RequirementArtifact(BaseModel):
    """
    Structured software requirement extracted from an artifact (JSON, CSV, Markdown, text).

    Attributes:
        id: Globally unique database identifier (req:<repo_id>:<req_set_id>:<req_id>).
        requirement_id: Stable business/technical requirement key (e.g., REQ-001, AUTH-02).
        external_id: Explicit alias for requirement_id.
        repository_id: Associated software repository identifier.
        requirement_set_id: Grouping/version identifier (e.g., reqset_20261109_v1).
        title: Short descriptive title.
        description: Full requirement statement and acceptance criteria.
        requirement_type: Category (functional, non_functional, security, etc.).
        priority: Business priority (low, medium, high, critical).
        document_name: Originating artifact filename.
        document_format: Originating format (json, csv, markdown, text).
        location: Section, page, or line coordinates within originating document.
        content_hash: SHA-256 digest of requirement content for tamper detection.
        created_at: ISO 8601 creation timestamp.
    """
    model_config = ConfigDict(frozen=True)

    id: str
    requirement_id: str
    repository_id: str
    requirement_set_id: str
    title: str
    description: str
    requirement_type: RequirementType = RequirementType.FUNCTIONAL
    priority: RequirementPriority = RequirementPriority.MEDIUM
    document_name: str
    document_format: str = "json"
    location: Optional[str] = None
    content_hash: str
    created_at: str
    external_id: Optional[str] = None

    def model_post_init(self, __context: Any) -> None:
        if self.external_id is None:
            object.__setattr__(self, "external_id", self.requirement_id)


class RequirementMapping(BaseModel):
    """
    Explicit implementation mapping connecting a Requirement to a Code Entity.

    Semantic Direction:
        (Requirement)-[:IMPLEMENTS]->(CodeEntity)
        Meaning: The requirement is implemented by this software component.

    Attributes:
        id: Unique deterministic mapping ID (map:<req_node_id>:<entity_id>:<snapshot_id>).
        requirement_id: Stable requirement identifier (or graph node ID).
        code_entity_id: Graph node ID of the implementing code symbol.
        repository_id: Repository ID.
        snapshot_id: Target repository snapshot ID.
        status: Verification state (PROPOSED, VERIFIED, REJECTED).
        mapping_method: Origin of link (MANUAL, HEURISTIC).
        evidence: Human rationale, doc reference, or AST extraction explanation.
        verification_notes: Optional human audit/verification rationale notes.
        created_at: ISO 8601 timestamp when link was created.
        updated_at: ISO 8601 timestamp when link was last updated.
        verified_at: Optional timestamp when link was approved/rejected.
        verified_by: Optional submitted attribution of the human reviewer (not an authenticated ID).
        confidence: Certainty score (1.0 for verified manual mappings).
    """
    model_config = ConfigDict(frozen=True)

    id: str
    requirement_id: str
    code_entity_id: str
    repository_id: str
    snapshot_id: str
    status: MappingStatus = MappingStatus.PROPOSED
    mapping_method: MappingMethod = MappingMethod.MANUAL
    evidence: Optional[str] = None
    verification_notes: Optional[str] = None
    created_at: str
    updated_at: Optional[str] = None
    verified_at: Optional[str] = None
    verified_by: Optional[str] = None
    confidence: float = 1.0


class RequirementTraceabilityItem(BaseModel):
    """Forward traceability item: a code entity implementing a specific requirement."""
    model_config = ConfigDict(frozen=True)

    mapping: RequirementMapping
    entity_id: str
    entity_name: str
    entity_type: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None


class EntityTraceabilityItem(BaseModel):
    """
    Reverse traceability item: a requirement implemented directly or affected transitively.

    Attributes:
        requirement: The connected requirement artifact.
        mapping_status: Direct mapping status (or VERIFIED if transitive from verified base).
        mapping_method: Origin method.
        evidence: Associated evidence string.
        is_direct: True if the code entity directly implements the requirement.
        transitive_distance: Distance in dependency hops (0 for direct, >=1 for transitive).
        path_via: Intermediate entities connecting the modified entity to the implementing entity.
    """
    model_config = ConfigDict(frozen=True)

    requirement: RequirementArtifact
    mapping_status: MappingStatus = MappingStatus.PROPOSED
    mapping_method: MappingMethod = MappingMethod.MANUAL
    evidence: Optional[str] = None
    is_direct: bool = True
    transitive_distance: int = 0
    path_via: Tuple[str, ...] = ()


class TraceabilityCoverage(BaseModel):
    """
    Auditable requirement implementation coverage metrics for a repository snapshot.

    Definitions:
        - total_requirements: Total distinct requirements in the active requirement set.
        - verified_mapped_requirements: Requirements with at least 1 VERIFIED implementation mapping.
        - proposed_mapped_requirements: Requirements with PROPOSED mappings, but 0 VERIFIED mappings.
        - unmapped_requirements: Requirements with 0 VERIFIED and 0 PROPOSED mappings.
        - verified_coverage_percentage: (verified_mapped_requirements / total_requirements) * 100.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    repository_id: str
    total_requirements: int
    verified_mapped_requirements: int
    proposed_mapped_requirements: int
    unmapped_requirements: int
    total_mappings: int
    verified_mappings: int
    proposed_mappings: int
    rejected_mappings: int
    verified_coverage_percentage: float = Field(
        ...,
        description="Percentage of requirements with verified implementation code mappings."
    )
