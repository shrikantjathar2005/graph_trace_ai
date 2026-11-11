"""
Response DTO schemas for GraphTrace AI REST APIs.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field
from src.evidence.models import EvidenceBundle
from src.graph.models import EvidenceRelationship
from src.llm.models import (
    GroundedClaim,
    GroundedResponse,
    ModelPreset,
    ProviderCatalogItem,
    ProviderStatus,
    TestProviderResponse,
)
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


class SourceLineResponse(BaseModel):
    """Individual source-code line with line number and highlight flag."""
    model_config = ConfigDict(frozen=True)

    line_number: int = Field(..., ge=1, description="1-based line number.")
    content: str = Field(..., description="Line text without trailing linebreaks.")
    is_target: bool = Field(..., description="True if line falls within the target entity's declared line span.")


class SourceCodeResponse(BaseModel):
    """Retrieved source-code slice corresponding to an entity in a snapshot."""
    model_config = ConfigDict(frozen=True)

    snapshot_id: str = Field(..., description="Snapshot identifier.")
    entity_id: str = Field(..., description="Target entity identifier.")
    entity_name: str = Field(..., description="Symbol name.")
    entity_type: str = Field(..., description="Entity type/label.")
    file_path: str = Field(..., description="Repository-relative file path.")
    start_line: int = Field(..., ge=1, description="1-based start line of the returned window.")
    end_line: int = Field(..., ge=1, description="1-based end line of the returned window.")
    slice_start_line: int = Field(..., ge=1, description="Alias for start_line.")
    slice_end_line: int = Field(..., ge=1, description="Alias for end_line.")
    target_start_line: Optional[int] = Field(None, description="Declared entity start line.")
    target_end_line: Optional[int] = Field(None, description="Declared entity end line.")
    total_lines: int = Field(..., ge=0, description="Total lines in the original source file.")
    content: str = Field(..., description="Complete text content of the returned window.")
    lines: List[SourceLineResponse] = Field(..., description="Structured line-by-line items for UI rendering.")
    source_hash: str = Field(..., description="SHA-256 cryptographic digest of the complete file.")
    sha256_hash: str = Field(..., description="Alias for source_hash.")
    encoding: str = Field("utf-8", description="Character encoding used.")
    is_truncated: bool = Field(default=False, description="True if returned lines were truncated due to size/line limits.")
    target_truncated: bool = Field(default=False, description="True if target symbol itself extends beyond the returned window.")
    truncation_reason: Optional[str] = Field(default=None, description="Reason for truncation if is_truncated is True.")


class ImpactEvidenceResponse(BaseModel):
    """Evidentiary provenance record for an edge traversed during impact analysis."""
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


class ImpactedTestEvidenceResponse(BaseModel):
    """Test directly or indirectly associated with an impacted entity."""
    model_config = ConfigDict(frozen=True)

    test_entity_id: str
    test_name: str
    test_file: str
    framework: str
    mapping_status: str
    mapping_id: str
    is_direct: bool = True
    evidence: Optional[str] = None


class ImpactedEntityResponse(BaseModel):
    """An individual entity potentially affected by changes to the target component."""
    model_config = ConfigDict(frozen=True)

    entity_id: str
    name: str
    type: str
    qualified_name: Optional[str] = None
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    depth: int = 1
    category: str = "direct"
    traversed_relationship_types: List[str] = Field(default_factory=list)
    has_heuristic_edge: bool = False
    relationship_nature: str = "deterministic"
    resolution_status: str = "deterministic"
    representative_path: List[str] = Field(default_factory=list)
    intermediate_entities: List[str] = Field(default_factory=list)
    evidence: List[ImpactEvidenceResponse] = Field(default_factory=list)
    associated_tests: List[ImpactedTestEvidenceResponse] = Field(default_factory=list)
    has_verified_test: bool = False
    test_status_summary: str = "No verified test mapping identified"


class ImpactAnalysisResponse(BaseModel):
    """Deterministic change impact analysis result payload."""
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
    direct_entities: List[ImpactedEntityResponse] = Field(default_factory=list)
    transitive_entities: List[ImpactedEntityResponse] = Field(default_factory=list)
    heuristic_entities: List[ImpactedEntityResponse] = Field(default_factory=list)
    all_entities: List[ImpactedEntityResponse] = Field(default_factory=list)
    edges: List[ImpactEvidenceResponse] = Field(default_factory=list)
    total_tests_identified: int = 0
    impacted_entities_without_verified_tests: int = 0


class RequirementResponse(BaseModel):
    """Structured representation of a software requirement artifact."""
    model_config = ConfigDict(frozen=True)

    id: str
    requirement_id: str
    repository_id: str
    requirement_set_id: str
    title: str
    description: str
    requirement_type: str
    priority: str
    document_name: str
    document_format: str = "json"
    location: Optional[str] = None
    content_hash: str
    created_at: str
    external_id: Optional[str] = None


class RequirementMappingResponse(BaseModel):
    """Representation of an implementation link between requirement and code entity."""
    model_config = ConfigDict(frozen=True)

    id: str
    requirement_id: str
    code_entity_id: str
    repository_id: str
    snapshot_id: str
    status: str
    mapping_method: str
    evidence: Optional[str] = None
    verification_notes: Optional[str] = None
    created_at: str
    updated_at: Optional[str] = None
    verified_at: Optional[str] = None
    verified_by: Optional[str] = None
    confidence: float = 1.0


class ForwardTraceabilityItemResponse(BaseModel):
    """Code entity implementing a requirement."""
    model_config = ConfigDict(frozen=True)

    mapping: RequirementMappingResponse
    entity_id: str
    entity_name: str
    entity_type: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None


class ForwardTraceabilityResponse(BaseModel):
    """Forward traceability result from requirement to implementing code entities."""
    model_config = ConfigDict(frozen=True)

    requirement: RequirementResponse
    snapshot_id: str
    total_implementations: int
    implementations: List[ForwardTraceabilityItemResponse] = Field(default_factory=list)


class ReverseTraceabilityItemResponse(BaseModel):
    """Requirement connected directly or transitively to a code entity."""
    model_config = ConfigDict(frozen=True)

    requirement: RequirementResponse
    mapping_status: str
    mapping_method: str
    evidence: Optional[str] = None
    is_direct: bool = True
    transitive_distance: int = 0
    path_via: List[str] = Field(default_factory=list)


class ReverseTraceabilityResponse(BaseModel):
    """Reverse traceability result from code entity to requirements."""
    model_config = ConfigDict(frozen=True)

    entity_id: str
    snapshot_id: str
    total_requirements: int
    direct_requirements_count: int
    transitive_requirements_count: int
    requirements: List[ReverseTraceabilityItemResponse] = Field(default_factory=list)


class TraceabilityCoverageResponse(BaseModel):
    """Auditable traceability coverage metrics for a repository snapshot."""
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
    verified_coverage_percentage: float


class TestArtifactResponse(BaseModel):
    """Discovered test function or method."""
    model_config = ConfigDict(frozen=True)

    id: str
    test_name: str
    framework: str
    file_path: str
    start_line: int
    end_line: int
    snapshot_id: str
    discovery_method: str
    class_name: Optional[str] = None
    is_nested: bool = False
    docstring: Optional[str] = None


class TestMappingResponse(BaseModel):
    """Test-to-code mapping relationship."""
    model_config = ConfigDict(frozen=True)

    id: str
    test_entity_id: str
    code_entity_id: str
    snapshot_id: str
    repository_id: Optional[str] = None
    status: str
    mapping_method: str
    evidence: Optional[str] = None
    call_site_line: Optional[int] = None
    call_site_column: Optional[int] = None
    confidence: float = 1.0
    verification_notes: Optional[str] = None
    created_at: str
    updated_at: Optional[str] = None
    verified_at: Optional[str] = None
    verified_by: Optional[str] = None


class TestTraceabilityItemResponse(BaseModel):
    """Code entity exercised by a test."""
    model_config = ConfigDict(frozen=True)

    mapping_id: str
    status: str
    mapping_method: str
    evidence: Optional[str] = None
    confidence: float = 1.0
    code_entity_id: str
    code_entity_name: str
    code_entity_type: str
    code_entity_file: Optional[str] = None
    code_entity_start_line: Optional[int] = None
    code_entity_end_line: Optional[int] = None


class TestDetailResponse(BaseModel):
    """Detailed view of a test case and its associated code entities."""
    model_config = ConfigDict(frozen=True)

    test: TestArtifactResponse
    mappings: List[TestTraceabilityItemResponse] = Field(default_factory=list)


class ForwardTestTraceabilityItemResponse(BaseModel):
    """Test exercising a target code entity."""
    model_config = ConfigDict(frozen=True)

    test: TestArtifactResponse
    mapping: TestMappingResponse
    is_direct: bool = True


class EntityTestsResponse(BaseModel):
    """Forward traceability result from code entity to tests."""
    model_config = ConfigDict(frozen=True)

    entity_id: str
    snapshot_id: str
    total_tests: int
    direct_tests_count: int
    indirect_tests_count: int
    tests: List[ForwardTestTraceabilityItemResponse] = Field(default_factory=list)


class TestCoverageMetricsResponse(BaseModel):
    """Auditable test-mapping coverage metrics."""
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    repository_id: Optional[str] = None
    discovered_tests_count: int
    proposed_mappings_count: int
    verified_mappings_count: int
    rejected_mappings_count: int
    total_eligible_code_entities: int
    code_entities_with_verified_tests: int
    code_entities_with_proposed_tests: int
    unmapped_eligible_code_entities: int
    total_requirements: int = 0
    requirements_with_verified_tests: int = 0
    verified_test_mapping_coverage_percentage: float
    explanation: str


class UnmappedCodeEntityResponse(BaseModel):
    """Production component with no verified test mapping."""
    model_config = ConfigDict(frozen=True)

    entity_id: str
    name: str
    type: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    has_proposed_mapping: bool = False
    proposed_test_count: int = 0


class RequirementTestTraceabilityItemResponse(BaseModel):
    """Chained Requirement -> Implementation -> Test item."""
    model_config = ConfigDict(frozen=True)

    requirement_id: str
    requirement_title: str
    requirement_external_id: Optional[str] = None
    implementing_entity_id: str
    implementing_entity_name: str
    implementing_entity_type: str
    implementing_file_path: Optional[str] = None
    test_entity_id: Optional[str] = None
    test_name: Optional[str] = None
    test_file: Optional[str] = None
    test_mapping_status: Optional[str] = None
    has_verified_test: bool = False





class ErrorResponse(BaseModel):
    """Standardized error payload."""
    model_config = ConfigDict(frozen=True)

    error: str
    detail: str
    code: str
    raw_entry_count: Optional[int] = None
    accepted_file_count: Optional[int] = None
    max_archive_entries: Optional[int] = None
    max_accepted_files: Optional[int] = None
    ignored_by_reason: Optional[Dict[str, int]] = None
    recommendation: Optional[str] = None
