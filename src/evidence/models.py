"""
Domain and Data Transfer Models for Deterministic Evidence Retrieval (Milestone 3.1).

Defines immutable models for evidence items, provenance, certainty classifications,
retrieval requests, validation reports, and structured EvidenceBundles suitable
for grounded downstream reasoning by local LLMs.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field


class EvidenceType(str, Enum):
    """
    Semantic category of retrieved software knowledge evidence (13 distinct types).

    Taxonomy:
        - TARGET_ENTITY: The focal code symbol (Function, Method, Class, etc.) requested.
        - DIRECT_DEPENDENCY: Outgoing direct AST dependency (CALLS, IMPORTS, EXTENDS).
        - CALLER: Incoming direct caller invoking the target component.
        - RELATED_CLASS: Enclosing or related class/interface structure.
        - REQUIREMENT_VERIFIED: Direct requirement implementation verified by human reviewer.
        - REQUIREMENT_PROPOSED: Direct requirement implementation proposed, pending human review.
        - REQUIREMENT_TRANSITIVE: Transitive requirement associated via dependency reachability.
        - TEST_DIRECT_VERIFIED: Direct test case exercising target, verified by reviewer.
        - TEST_DIRECT_PROPOSED: Direct test case exercising target, proposed by static call analysis.
        - TEST_TRANSITIVE: Test case transitively associated via upstream callers in call graph.
        - IMPACT_DIRECT: Direct dependent component in change blast radius (depth 1).
        - IMPACT_TRANSITIVE: Transitive dependent component in change blast radius (depth >= 2).
        - SOURCE_EXCERPT: Cryptographically verified persistent source code excerpt.
    """
    TARGET_ENTITY = "target_entity"
    DIRECT_DEPENDENCY = "direct_dependency"
    CALLER = "caller"
    RELATED_CLASS = "related_class"
    REQUIREMENT_VERIFIED = "requirement_verified"
    REQUIREMENT_PROPOSED = "requirement_proposed"
    REQUIREMENT_TRANSITIVE = "requirement_transitive"
    TEST_DIRECT_VERIFIED = "test_direct_verified"
    TEST_DIRECT_PROPOSED = "test_direct_proposed"
    TEST_TRANSITIVE = "test_transitive"
    IMPACT_DIRECT = "impact_direct"
    IMPACT_TRANSITIVE = "impact_transitive"
    SOURCE_EXCERPT = "source_excerpt"


class EvidenceCertainty(str, Enum):
    """
    Epistemic nature and certainty of retrieved evidence.
    """
    DETERMINISTIC = "deterministic"
    HUMAN_VERIFIED = "human_verified"
    HEURISTIC = "heuristic"
    UNRESOLVED = "unresolved"


class EvidenceVerificationStatus(str, Enum):
    """
    Formal human review status of the relationship or evidence item.
    """
    VERIFIED = "verified"
    PROPOSED = "proposed"
    REJECTED = "rejected"
    NOT_APPLICABLE = "not_applicable"


class CodeEntityEvidence(BaseModel):
    """
    Evidence representation of a code entity (Function, Method, Class, etc.).
    """
    model_config = ConfigDict(frozen=True)

    entity_id: str = Field(..., description="Snapshot-qualified entity ID.")
    name: str = Field(..., description="Short symbol name.")
    entity_type: str = Field(..., description="AST type: Function, Method, Class, etc.")
    file_path: str = Field(..., description="Relative file path in repository.")
    start_line: int = Field(..., ge=1, description="1-based starting line.")
    end_line: int = Field(..., ge=1, description="1-based ending line.")
    symbol_key: Optional[str] = Field(None, description="Stable cross-snapshot logical symbol key.")
    docstring: Optional[str] = Field(None, description="Docstring summary if present.")
    role: str = Field("related", description="Role in retrieval: target, callee, caller, impacted, etc.")


class RequirementEvidence(BaseModel):
    """
    Evidence representation of an associated requirement.
    """
    model_config = ConfigDict(frozen=True)

    requirement_id: str = Field(..., description="Internal requirement node ID.")
    external_id: str = Field(..., description="Business identifier (e.g. REQ-001).")
    title: str = Field(..., description="Requirement title.")
    description: Optional[str] = Field(None, description="Requirement statement.")
    priority: str = Field("medium", description="Requirement priority.")
    status: str = Field("draft", description="Lifecycle status.")
    is_direct: bool = Field(True, description="True if directly implemented; False if transitive via dependency.")
    distance: int = Field(0, ge=0, description="Dependency hops (0 = direct).")
    mapping_status: str = Field("proposed", description="Verification state: verified, proposed, rejected.")
    mapping_method: str = Field("manual", description="Mapping method: manual, heuristic, ast_pattern.")
    evidence_notes: Optional[str] = Field(None, description="Reviewer or extraction evidence rationale.")
    path_via: Tuple[str, ...] = Field(default_factory=tuple, description="Intermediate entity IDs for transitive link.")


class TestEvidence(BaseModel):
    """
    Evidence representation of an associated test case.
    """
    __test__ = False
    model_config = ConfigDict(frozen=True)

    test_entity_id: str = Field(..., description="Test case entity ID.")
    test_name: str = Field(..., description="Test function or method name.")
    framework: str = Field(..., description="Testing framework: pytest, unittest, unknown.")
    file_path: str = Field(..., description="Test file relative path.")
    start_line: int = Field(..., ge=1, description="1-based starting line.")
    end_line: int = Field(..., ge=1, description="1-based ending line.")
    mapping_status: str = Field("proposed", description="Mapping review state: verified, proposed, rejected.")
    mapping_method: str = Field("direct_call", description="Mapping method: direct_call, manual, heuristic.")
    is_direct: bool = Field(True, description="True if direct AST call target; False if upstream caller.")
    evidence_notes: Optional[str] = Field(None, description="Call-site or review evidence note.")


class SourceExcerptEvidence(BaseModel):
    """
    Cryptographically verified source code slice excerpt.
    """
    model_config = ConfigDict(frozen=True)

    entity_id: str = Field(..., description="Entity ID associated with this excerpt.")
    file_path: str = Field(..., description="Relative file path.")
    start_line: int = Field(..., ge=1, description="Starting line in slice.")
    end_line: int = Field(..., ge=1, description="Ending line in slice.")
    target_start_line: int = Field(..., ge=1, description="Target symbol start line.")
    target_end_line: int = Field(..., ge=1, description="Target symbol end line.")
    total_file_lines: int = Field(..., ge=1, description="Total file lines on disk.")
    content: str = Field(..., description="Source code text.")
    source_hash: str = Field(..., description="SHA-256 integrity digest of source artifact.")
    is_truncated: bool = Field(False, description="True if excerpt was truncated by line limits.")
    encoding: str = Field("utf-8", description="Character encoding.")


class DependencyRelationshipEvidence(BaseModel):
    """
    Evidence representation of a semantic graph relationship.
    """
    model_config = ConfigDict(frozen=True)

    id: str = Field(..., description="Relationship ID.")
    source_id: str = Field(..., description="Source entity ID.")
    target_id: str = Field(..., description="Target entity ID.")
    relationship_type: str = Field(..., description="CALLS, IMPORTS, EXTENDS, etc.")
    certainty: EvidenceCertainty = Field(EvidenceCertainty.DETERMINISTIC, description="Relationship certainty.")
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="Confidence score.")
    evidence: Optional[str] = Field(None, description="Call-site or AST coordinate evidence.")
    call_line: Optional[int] = Field(None, description="1-based line number.")
    call_column: Optional[int] = Field(None, description="0-based column offset.")


class EvidenceItem(BaseModel):
    """
    Atomic, ranked piece of evidence in an EvidenceBundle.
    """
    model_config = ConfigDict(frozen=True)

    id: str = Field(..., description="Stable evidence identifier.")
    evidence_type: EvidenceType = Field(..., description="Semantic evidence classification.")
    source_entity_id: str = Field(..., description="Originating entity ID.")
    target_entity_id: Optional[str] = Field(None, description="Target entity ID if relational.")
    file_path: Optional[str] = Field(None, description="Source file path.")
    start_line: Optional[int] = Field(None, description="1-based start line.")
    end_line: Optional[int] = Field(None, description="1-based end line.")
    relationship_type: Optional[str] = Field(None, description="Edge type if relational.")
    verification_status: EvidenceVerificationStatus = Field(
        EvidenceVerificationStatus.NOT_APPLICABLE,
        description="Human review status.",
    )
    certainty: EvidenceCertainty = Field(EvidenceCertainty.DETERMINISTIC, description="Epistemic certainty.")
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="Confidence score.")
    content_hash: Optional[str] = Field(None, description="Cryptographic hash if source excerpt.")
    explanation: str = Field(..., description="Factual rationale for retrieval and ranking.")
    rank: int = Field(..., ge=1, description="1-based deterministic ranking index.")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Structured attributes.")


class EvidenceStatistics(BaseModel):
    """
    Quantitative summary of retrieved evidence.
    """
    model_config = ConfigDict(frozen=True)

    total_items: int = 0
    deterministic_count: int = 0
    human_verified_count: int = 0
    heuristic_count: int = 0
    requirements_count: int = 0
    tests_count: int = 0
    dependencies_count: int = 0
    impacted_count: int = 0
    source_excerpts_count: int = 0
    total_source_lines: int = 0
    retrieval_duration_ms: float = 0.0


class EvidenceRetrievalRequest(BaseModel):
    """
    Request parameters for deterministic evidence retrieval.
    """
    model_config = ConfigDict(extra="forbid")

    target_entity_id: str = Field(..., min_length=1, description="Target entity ID to retrieve evidence for.")
    snapshot_id: Optional[str] = Field(None, description="Target completed snapshot ID (inferred from target if omitted).")
    repository_id: Optional[str] = Field(None, description="Repository ID (optional, verified if supplied).")
    max_depth: int = Field(3, ge=1, le=5, description="Maximum dependency and impact search depth (1-5).")
    max_impacted_entities: int = Field(50, ge=1, le=100, description="Maximum impacted entities (1-100).")
    max_evidence_items: int = Field(100, ge=1, le=300, description="Maximum evidence items to return (1-300).")
    include_heuristic: bool = Field(False, description="Whether to include heuristic relationships (default False).")
    include_source_excerpts: bool = Field(True, description="Whether to fetch persistent source excerpts.")
    max_source_lines_per_excerpt: int = Field(100, ge=10, le=200, description="Maximum lines per source excerpt.")


class EvidenceValidationIssue(BaseModel):
    """
    Validation notice or non-fatal anomaly detected during bundle assembly.
    """
    model_config = ConfigDict(frozen=True)

    severity: str = Field("warning", description="Severity: warning, error, info.")
    code: str = Field(..., description="Issue code (e.g. SNAPSHOT_MISMATCH, INTEGRITY_FAIL).")
    message: str = Field(..., description="Human-readable explanation of issue.")
    entity_id: Optional[str] = Field(None, description="Associated entity ID if applicable.")


class EvidenceBundle(BaseModel):
    """
    Immutable, self-contained evidence package assembled for an entity.

    Designed for deterministic inspection and subsequent grounded LLM consumption.
    """
    model_config = ConfigDict(frozen=True)

    request_id: str = Field(..., description="Unique ID for this retrieval operation.")
    repository_id: str = Field(..., description="Repository ID.")
    snapshot_id: str = Field(..., description="Completed snapshot ID.")
    target_entity_id: str = Field(..., description="Target entity ID analyzed.")
    target_entity: Optional[CodeEntityEvidence] = Field(None, description="Target entity metadata.")
    requirements: Tuple[RequirementEvidence, ...] = Field(default_factory=tuple, description="Retrieved requirements.")
    code_entities: Tuple[CodeEntityEvidence, ...] = Field(default_factory=tuple, description="Retrieved related code entities.")
    dependency_relationships: Tuple[DependencyRelationshipEvidence, ...] = Field(
        default_factory=tuple,
        description="Retrieved semantic relationships.",
    )
    impact_summary: Dict[str, Any] = Field(default_factory=dict, description="Change impact analysis summary.")
    tests: Tuple[TestEvidence, ...] = Field(default_factory=tuple, description="Associated test evidence.")
    source_excerpts: Tuple[SourceExcerptEvidence, ...] = Field(default_factory=tuple, description="Persistent source excerpts.")
    items: Tuple[EvidenceItem, ...] = Field(default_factory=tuple, description="Ranked, unified evidence items.")
    statistics: EvidenceStatistics = Field(default_factory=EvidenceStatistics, description="Evidence item counts.")
    warnings: Tuple[str, ...] = Field(default_factory=tuple, description="Validation warnings.")
    missing_evidence: Tuple[str, ...] = Field(default_factory=tuple, description="Explicit record of missing dimensions.")
    include_heuristic: bool = Field(False, description="Whether heuristic evidence was requested.")
    is_truncated: bool = Field(False, description="True if results were capped by evidence item limits.")
    truncation_reasons: Tuple[str, ...] = Field(default_factory=tuple, description="Reasons for truncation.")
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(), description="ISO timestamp.")


# Custom exceptions for evidence retrieval
class EvidenceError(Exception):
    """Base exception for evidence retrieval failures."""
    pass


class EvidenceTargetNotFoundError(EvidenceError):
    """Raised when the requested target entity does not exist in the snapshot."""
    pass


class EvidenceSnapshotNotCompletedError(EvidenceError):
    """Raised when the target snapshot does not exist or is not in completed state."""
    pass


class EvidenceValidationError(EvidenceError):
    """Raised when bundle structural validation fails."""
    pass
