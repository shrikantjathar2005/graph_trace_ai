"""
Test Intelligence and Test-to-Code Traceability Module (Milestone 2.6).

Exposes models, detector, mapper, and intelligence service for deterministic
test discovery, relationship mapping, and test coverage metrics.
"""

from src.testing.models import (
    ForwardTestTraceabilityItem,
    ImpactedTestItem,
    RequirementTestTraceabilityItem,
    TestArtifact,
    TestCoverageMetrics,
    TestDiscoveryMethod,
    TestFramework,
    TestMappingMethod,
    TestMappingStatus,
    TestToCodeMapping,
    TestTraceabilityItem,
    UnmappedCodeEntity,
)
from src.testing.test_detector import TestDetector, is_test_file
from src.testing.test_mapper import TestMapper, generate_test_mapping_id
from src.testing.test_intelligence_service import (
    CodeEntityNotFoundError,
    CrossSnapshotMappingError,
    DuplicateTestMappingError,
    TestIntelligenceService,
    TestMappingNotFoundError,
    TestNotFoundError,
)

__all__ = [
    "CodeEntityNotFoundError",
    "CrossSnapshotMappingError",
    "DuplicateTestMappingError",
    "ForwardTestTraceabilityItem",
    "ImpactedTestItem",
    "RequirementTestTraceabilityItem",
    "TestArtifact",
    "TestCoverageMetrics",
    "TestDetector",
    "TestDiscoveryMethod",
    "TestFramework",
    "TestIntelligenceService",
    "TestMapper",
    "TestMappingMethod",
    "TestMappingNotFoundError",
    "TestMappingStatus",
    "TestNotFoundError",
    "TestToCodeMapping",
    "TestTraceabilityItem",
    "UnmappedCodeEntity",
    "generate_test_mapping_id",
    "is_test_file",
]
