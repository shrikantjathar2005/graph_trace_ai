"""
Domain models for Test Intelligence and Test-to-Code Traceability (Milestone 2.6).

Defines structured test artifacts, test-to-code mapping records, verification
lifecycle statuses (PROPOSED, VERIFIED, REJECTED), mapping techniques (DIRECT_CALL,
RESOLVED_IMPORT, MANUAL, HEURISTIC), and auditable test-mapping coverage metrics.
All models enforce strict immutability (frozen=True) and explicit provenance.
"""

from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field


class TestFramework(str, Enum):
    """Classification of identified Python testing framework or convention."""
    PYTEST = "pytest"
    UNITTEST = "unittest"
    UNKNOWN = "unknown"

TestFramework.__test__ = False


class TestDiscoveryMethod(str, Enum):
    """Technique through which the test entity was detected."""
    CONVENTION = "convention"
    AST_PATTERN = "ast_pattern"
    HEURISTIC = "heuristic"

TestDiscoveryMethod.__test__ = False


class TestMappingStatus(str, Enum):
    """Verification lifecycle status of a test-to-code mapping."""
    PROPOSED = "proposed"
    VERIFIED = "verified"
    REJECTED = "rejected"

TestMappingStatus.__test__ = False


class TestMappingMethod(str, Enum):
    """Technique through which the test mapping was established."""
    DIRECT_CALL = "direct_call"
    RESOLVED_IMPORT = "resolved_import"
    MANUAL = "manual"
    HEURISTIC = "heuristic"

TestMappingMethod.__test__ = False


class TestEntityRole(str, Enum):
    """
    Specific role of an analyzed function or method.

    Explicitly distinguishes independently runnable test cases from
    fixtures, setup/teardown methods, test helpers, and ordinary production code.
    """
    TEST_CASE = "test_case"
    FIXTURE = "fixture"
    SETUP_TEARDOWN = "setup_teardown"
    TEST_HELPER = "test_helper"
    ORDINARY_CODE = "ordinary_code"

TestEntityRole.__test__ = False


class HeuristicPromotionError(ValueError):
    """Raised when attempting to automatically promote heuristic mappings to verified without human attribution."""
    pass


class VerificationAttributionError(ValueError):
    """Raised when attempting to promote a mapping to verified without required reviewer attribution."""
    pass


class CrossRepositoryMappingError(ValueError):
    """Raised when attempting to create a mapping between entities belonging to different repositories."""
    pass


class TestArtifact(BaseModel):
    """
    Structured test function or method discovered via static analysis.

    Attributes:
        id: Snapshot-qualified unique identifier of the test function or method.
        test_name: Identifier name of the test function or method.
        framework: Identified framework (pytest, unittest, unknown).
        file_path: Relative POSIX path to the test file.
        start_line: 1-based starting line number.
        end_line: 1-based ending line number.
        snapshot_id: Repository snapshot identifier.
        discovery_method: Method used to discover this test (ast_pattern, convention).
        class_name: Optional enclosing test class name (e.g. TestCalculator).
        role: Specific testing role (TEST_CASE, FIXTURE, SETUP_TEARDOWN, TEST_HELPER, ORDINARY_CODE).
        is_nested: True if the test function is nested inside another function.
        docstring: Optional docstring attached to the test.
        decorators: Tuple of decorator expressions applied to the test.
        created_at: Optional timestamp of discovery or snapshot ingestion.
    """
    __test__ = False
    model_config = ConfigDict(frozen=True)

    id: str
    test_name: str
    framework: TestFramework = TestFramework.UNKNOWN
    file_path: str
    start_line: int
    end_line: int
    snapshot_id: str
    discovery_method: TestDiscoveryMethod = TestDiscoveryMethod.AST_PATTERN
    class_name: Optional[str] = None
    role: TestEntityRole = TestEntityRole.TEST_CASE
    is_nested: bool = False
    docstring: Optional[str] = None
    decorators: Tuple[str, ...] = ()
    created_at: Optional[str] = None


class TestToCodeMapping(BaseModel):
    """
    Explicit test-to-code relationship connecting a TestEntity to a CodeEntity.

    Semantic Direction:
        (TestEntity)-[:TESTS]->(CodeEntity)
        Meaning: The test entity is associated with exercising or verifying the code component.

    Attributes:
        id: Unique deterministic mapping ID (map_test:<test_id>:<code_id>:<snapshot_id>).
        test_entity_id: Graph node ID of the test function or method.
        code_entity_id: Graph node ID of the tested code symbol (Function, Method, Class).
        snapshot_id: Target repository snapshot ID.
        repository_id: Optional repository identifier.
        status: Verification state (PROPOSED, VERIFIED, REJECTED).
        mapping_method: Technique used (DIRECT_CALL, RESOLVED_IMPORT, MANUAL, HEURISTIC).
        evidence: AST provenance rationale (e.g. call site coordinates).
        call_site_line: Optional line number of the call expression.
        call_site_column: Optional column offset of the call expression.
        confidence: Certainty score (1.0 for manual or verified mappings; 0.8 for static calls).
        verification_notes: Optional human audit/verification rationale notes.
        created_at: ISO 8601 creation timestamp.
        updated_at: Optional ISO 8601 update timestamp.
        verified_at: Optional timestamp when mapping was approved or rejected.
        verified_by: Optional human reviewer attribution.
    """
    __test__ = False
    model_config = ConfigDict(frozen=True)

    id: str
    test_entity_id: str
    code_entity_id: str
    snapshot_id: str
    repository_id: Optional[str] = None
    status: TestMappingStatus = TestMappingStatus.PROPOSED
    mapping_method: TestMappingMethod = TestMappingMethod.DIRECT_CALL
    evidence: Optional[str] = None
    call_site_line: Optional[int] = None
    call_site_column: Optional[int] = None
    confidence: float = 1.0
    verification_notes: Optional[str] = None
    created_at: str
    updated_at: Optional[str] = None
    verified_at: Optional[str] = None
    verified_by: Optional[str] = None


class TestCoverageMetrics(BaseModel):
    """
    Auditable test-mapping coverage metrics for a repository snapshot.

    Definitions:
        - total_eligible_code_entities: Total distinct production functions, methods, and classes
          (excluding test files and helper functions).
        - code_entities_with_verified_tests: Eligible code entities having at least 1 VERIFIED test mapping.
        - code_entities_with_proposed_tests: Eligible code entities having PROPOSED test mappings and 0 VERIFIED.
        - unmapped_eligible_code_entities: Eligible code entities with 0 verified test mappings.
        - verified_test_mapping_coverage_percentage:
          (code_entities_with_verified_tests / total_eligible_code_entities) * 100.
    """
    __test__ = False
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
    verified_test_mapping_coverage_percentage: float = Field(
        ...,
        description="Percentage of eligible production code entities with verified test mappings."
    )
    explanation: str = Field(
        default="Verified test-mapping coverage measures the proportion of eligible production code entities "
                "with at least one human-verified test mapping. It does not measure dynamic runtime execution, "
                "line coverage, or test passing status."
    )


class TestTraceabilityItem(BaseModel):
    """Reverse test traceability: code entity exercised by a specific test function."""
    __test__ = False
    model_config = ConfigDict(frozen=True)

    test_entity: TestArtifact
    mapping: TestToCodeMapping
    code_entity_id: str
    code_entity_name: str
    code_entity_type: str
    code_entity_file: Optional[str] = None
    code_entity_start_line: Optional[int] = None
    code_entity_end_line: Optional[int] = None
    is_direct: bool = True


class ForwardTestTraceabilityItem(BaseModel):
    """Forward test traceability: test associated with a specific code entity."""
    model_config = ConfigDict(frozen=True)

    test_entity: TestArtifact
    mapping: TestToCodeMapping
    is_direct: bool = True
    transitive_via: Tuple[str, ...] = ()


class UnmappedCodeEntity(BaseModel):
    """Eligible production code entity without any verified test mapping."""
    model_config = ConfigDict(frozen=True)

    entity_id: str
    name: str
    type: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    has_proposed_mapping: bool = False
    proposed_test_count: int = 0


class RequirementTestTraceabilityItem(BaseModel):
    """Unified Requirement -> Implementation -> Associated Test traceability link."""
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


class ImpactedTestItem(BaseModel):
    """Test directly or indirectly associated with an impacted component."""
    model_config = ConfigDict(frozen=True)

    test_entity_id: str
    test_name: str
    test_file: str
    framework: str
    mapping_status: str
    mapping_id: str
    is_direct: bool = True
    evidence: Optional[str] = None
