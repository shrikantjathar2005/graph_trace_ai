"""
Unit test suite for Test Intelligence and Traceability Engine (Milestone 2.6).

Verifies static test discovery for pytest and unittest, false-positive exclusion,
call-based mapping proposals, manual verification lifecycle, duplicate prevention,
snapshot isolation, coverage calculation, unmapped code discovery, and impact integration.
"""

from pathlib import Path
import tempfile
import pytest
from unittest.mock import MagicMock

from src.parsers.python.parser import PythonAstParser
from src.resolution.models import ExtractedRelationship, RelationshipType, ResolutionStatus
from src.testing.models import (
    CrossRepositoryMappingError,
    ForwardTestTraceabilityItem,
    HeuristicPromotionError,
    TestArtifact,
    TestCoverageMetrics,
    TestDiscoveryMethod,
    TestEntityRole,
    TestFramework,
    TestMappingMethod,
    TestMappingStatus,
    TestToCodeMapping,
    UnmappedCodeEntity,
    VerificationAttributionError,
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


# ==============================================================================
# 1. Static Test Discovery & Classification Tests
# ==============================================================================

class TestStaticTestDetector:
    """Tests for static discovery of pytest and unittest patterns without executing code."""

    def setup_method(self):
        self.parser = PythonAstParser()
        self.detector = TestDetector()

    def _parse_code(self, code: str, filename: str = "tests/test_sample.py"):
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(code)
            f.flush()
            temp_path = Path(f.name)
        try:
            return self.parser.parse_file(
                file_path=temp_path,
                relative_path=filename,
                snapshot_id="snap_test",
                sha256_hash="hash_dummy",
            )
        finally:
            temp_path.unlink(missing_ok=True)

    def test_conventional_test_file_identification(self):
        assert is_test_file("tests/test_math.py") is True
        assert is_test_file("test/unit/test_calc.py") is True
        assert is_test_file("services/payment_test.py") is True
        assert is_test_file("testing/integration.py") is True
        assert is_test_file("src/math/calculator.py") is False
        assert is_test_file("app/main.py") is False

    def test_pytest_function_detection(self):
        code = """
import pytest

def helper_create_user():
    return {"id": 1, "name": "alice"}

def test_user_creation():
    user = helper_create_user()
    assert user["name"] == "alice"

def test_user_validation():
    assert 1 + 1 == 2
"""
        parsed = self._parse_code(code, "tests/test_users.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")

        test_names = [t.test_name for t in tests]
        assert "test_user_creation" in test_names
        assert "test_user_validation" in test_names
        # Helper function must NOT be identified as a test!
        assert "helper_create_user" not in test_names

        for t in tests:
            assert t.framework == TestFramework.PYTEST
            assert t.start_line > 0
            assert t.end_line >= t.start_line

    def test_pytest_class_and_methods_detection(self):
        code = """
class TestCalculator:
    def setup_method(self):
        self.val = 10

    def helper_compute(self, x):
        return x * 2

    def test_addition(self):
        assert 1 + 1 == 2

    def test_multiplication(self):
        assert self.helper_compute(self.val) == 20
"""
        parsed = self._parse_code(code, "tests/test_calc.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")

        test_names = [t.test_name for t in tests]
        assert "TestCalculator.test_addition" in test_names
        assert "TestCalculator.test_multiplication" in test_names
        # Helper method must NOT be treated as a test
        assert "TestCalculator.helper_compute" not in test_names

    def test_unittest_testcase_detection(self):
        code = """
import unittest

class TestAuthService(unittest.TestCase):
    def setUp(self):
        self.token = "valid_token"

    def tearDown(self):
        self.token = None

    def test_token_validation(self):
        self.assertTrue(bool(self.token))

    def helper_parse(self):
        return True
"""
        parsed = self._parse_code(code, "tests/test_auth.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")

        test_names = [t.test_name for t in tests]
        assert "TestAuthService.test_token_validation" in test_names
        # Lifecycle hooks (setUp, tearDown) must NOT be counted as runnable tests!
        assert "TestAuthService.setUp" not in test_names
        assert "TestAuthService.tearDown" not in test_names
        assert "TestAuthService.helper_parse" not in test_names

        for t in tests:
            assert t.framework == TestFramework.UNITTEST
            assert t.role == TestEntityRole.TEST_CASE

        # Verify explicit classification of lifecycle hooks and helpers
        cls = parsed.classes[0]
        methods_by_name = {m.name: m for m in parsed.methods}
        _, _, setup_role = self.detector.classify_method(methods_by_name["setUp"], cls, "tests/test_auth.py")
        assert setup_role == TestEntityRole.SETUP_TEARDOWN

        _, _, teardown_role = self.detector.classify_method(methods_by_name["tearDown"], cls, "tests/test_auth.py")
        assert teardown_role == TestEntityRole.SETUP_TEARDOWN

        _, _, helper_role = self.detector.classify_method(methods_by_name["helper_parse"], cls, "tests/test_auth.py")
        assert helper_role == TestEntityRole.TEST_HELPER

    def test_fixture_exclusion(self):
        """Fixtures must not be classified as runnable test cases."""
        code = """
import pytest

@pytest.fixture
def auth_token():
    return "secret"

@pytest.fixture(scope="module")
def database_connection():
    return {"status": "connected"}

def test_authenticated_call(auth_token):
    assert len(auth_token) > 0
"""
        parsed = self._parse_code(code, "tests/test_fixtures.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")

        test_names = [t.test_name for t in tests]
        assert test_names == ["test_authenticated_call"]

        # Directly verify classify_function on fixture
        funcs_by_name = {f.name: f for f in parsed.functions}
        _, _, fix_role = self.detector.classify_function(funcs_by_name["auth_token"], "tests/test_fixtures.py", has_pytest_import=True)
        assert fix_role == TestEntityRole.FIXTURE

    def test_parameterized_test_classification(self):
        """Parameterized test functions must be recognized as TEST_CASE."""
        code = """
import pytest

@pytest.mark.parametrize("val,expected", [(1, 2), (2, 4)])
def test_doubling(val, expected):
    assert val * 2 == expected
"""
        parsed = self._parse_code(code, "tests/test_param.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")
        assert len(tests) == 1
        assert tests[0].test_name == "test_doubling"
        assert tests[0].role == TestEntityRole.TEST_CASE
        assert tests[0].framework == TestFramework.PYTEST

    def test_ordinary_code_with_test_name_in_production_file(self):
        """Functions starting with test_ in non-test files are ordinary code, not test cases."""
        code = """
import pytest

class TestimonialsService:
    def __init__(self):
        self.active = True

    def test_connection(self):
        return self.active

def test_connection():
    # Production health check function in src/db.py
    return True

def test_password_strength(password):
    return len(password) >= 8
"""
        parsed = self._parse_code(code, "src/db.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")
        # Must detect zero tests in production files
        assert len(tests) == 0

        funcs_by_name = {f.name: f for f in parsed.functions}
        _, _, role = self.detector.classify_function(funcs_by_name["test_connection"], "src/db.py", has_pytest_import=True)
        assert role == TestEntityRole.ORDINARY_CODE

        methods_by_name = {m.name: m for m in parsed.methods}
        classes_by_name = {c.name: c for c in parsed.classes}
        _, _, meth_role = self.detector.classify_method(
            methods_by_name["test_connection"],
            classes_by_name["TestimonialsService"],
            "src/db.py",
            has_pytest_import=True,
        )
        assert meth_role == TestEntityRole.ORDINARY_CODE

    def test_parametrize_on_helper_does_not_turn_into_test_case(self):
        """@pytest.mark.parametrize on a helper function or method must not make it a TEST_CASE."""
        code = """
import pytest

@pytest.mark.parametrize("payload", [{"a": 1}, {"b": 2}])
def helper_build_payload(payload):
    return payload

class TestPayloadSuite:
    @pytest.mark.parametrize("data", [1, 2])
    def helper_format_data(self, data):
        return f"data:{data}"

    def test_valid_payload(self):
        assert True
"""
        parsed = self._parse_code(code, "tests/test_payloads.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")

        # Only test_valid_payload should be collected as TEST_CASE
        assert len(tests) == 1
        assert tests[0].test_name == "TestPayloadSuite.test_valid_payload"

        funcs_by_name = {f.name: f for f in parsed.functions}
        _, _, func_role = self.detector.classify_function(funcs_by_name["helper_build_payload"], "tests/test_payloads.py", has_pytest_import=True)
        assert func_role == TestEntityRole.TEST_HELPER

        methods_by_name = {m.name: m for m in parsed.methods}
        classes_by_name = {c.name: c for c in parsed.classes}
        _, _, meth_role = self.detector.classify_method(
            methods_by_name["helper_format_data"],
            classes_by_name["TestPayloadSuite"],
            "tests/test_payloads.py",
            class_framework=TestFramework.PYTEST,
            has_pytest_import=True,
        )
        assert meth_role == TestEntityRole.TEST_HELPER

    def test_pytest_class_with_init_constructor_excluded(self):
        """Pytest collection rules explicitly reject Test* classes with __init__ constructor."""
        code = """
class TestWithConstructor:
    def __init__(self, arg):
        self.arg = arg

    def test_method_inside_invalid_class(self):
        pass
"""
        parsed = self._parse_code(code, "tests/test_invalid.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")
        # Must not collect methods from Test* class that has __init__
        assert len(tests) == 0

    def test_false_positive_exclusion_in_test_directory(self):
        code = """
# Utility file inside tests/ directory
def generate_random_seed():
    return 42

class TestFixtureHelper:
    def get_fixtures(self):
        return [1, 2, 3]
"""
        parsed = self._parse_code(code, "tests/conftest.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")

        # Zero tests detected in helper/fixture file with no test_* functions
        assert len(tests) == 0

    def test_nested_test_function(self):
        code = """
def test_outer_suite():
    def test_inner_helper():
        pass
    assert True
"""
        parsed = self._parse_code(code, "tests/test_nested.py")
        tests = self.detector.detect_tests_in_file(parsed, snapshot_id="snap_test")

        names = [t.test_name for t in tests]
        assert "test_outer_suite" in names
        assert "test_inner_helper" in names


# ==============================================================================
# 2. Test-to-Code Mapping Engine Tests
# ==============================================================================

class TestMappingEngine:
    """Tests for direct call-based mapping derivation and deduplication."""

    def test_direct_call_mapping_proposal(self):
        mapper = TestMapper()
        test_artifact = TestArtifact(
            id="func:snap1:tests/test_math.py:test_add",
            test_name="test_add",
            framework=TestFramework.PYTEST,
            file_path="tests/test_math.py",
            start_line=10,
            end_line=15,
            snapshot_id="snap1",
            discovery_method=TestDiscoveryMethod.AST_PATTERN,
        )

        rel = ExtractedRelationship(
            relationship_id="rel_1",
            source_entity_id="func:snap1:tests/test_math.py:test_add",
            target_entity_id="func:snap1:src/math.py:add",
            source_symbol_key="func:tests/test_math.py:test_add",
            relationship_type=RelationshipType.CALLS,
            source_file="tests/test_math.py",
            start_line=12,
            end_line=12,
            resolution_status=ResolutionStatus.DETERMINISTIC,
            snapshot_id="snap1",
        )

        mappings = mapper.map_direct_calls(
            tests=[test_artifact],
            relationships=[rel],
            snapshot_id="snap1",
            repository_id="repo:math",
        )

        assert len(mappings) == 1
        m = mappings[0]
        assert m.test_entity_id == "func:snap1:tests/test_math.py:test_add"
        assert m.code_entity_id == "func:snap1:src/math.py:add"
        assert m.status == TestMappingStatus.PROPOSED
        assert m.mapping_method == TestMappingMethod.DIRECT_CALL
        assert "Direct call" in m.evidence
        assert m.confidence == 0.8

    def test_deduplicates_multiple_calls_to_same_code_entity(self):
        mapper = TestMapper()
        test_artifact = TestArtifact(
            id="test1",
            test_name="test_repeated",
            framework=TestFramework.PYTEST,
            file_path="tests/test_foo.py",
            start_line=1,
            end_line=10,
            snapshot_id="snap1",
            discovery_method=TestDiscoveryMethod.AST_PATTERN,
        )

        rel1 = ExtractedRelationship(
            relationship_id="rel_dup_1",
            source_entity_id="test1",
            target_entity_id="target1",
            source_symbol_key="test1_key",
            relationship_type=RelationshipType.CALLS,
            source_file="tests/test_foo.py",
            start_line=3,
            end_line=3,
            resolution_status=ResolutionStatus.DETERMINISTIC,
            snapshot_id="snap1",
        )
        rel2 = ExtractedRelationship(
            relationship_id="rel_dup_2",
            source_entity_id="test1",
            target_entity_id="target1",
            source_symbol_key="test1_key",
            relationship_type=RelationshipType.CALLS,
            source_file="tests/test_foo.py",
            start_line=7,
            end_line=7,
            resolution_status=ResolutionStatus.DETERMINISTIC,
            snapshot_id="snap1",
        )

        mappings = mapper.map_direct_calls(
            tests=[test_artifact],
            relationships=[rel1, rel2],
            snapshot_id="snap1",
        )
        assert len(mappings) == 1

    def test_ignores_calls_between_tests(self):
        mapper = TestMapper()
        t1 = TestArtifact(
            id="test1",
            test_name="test_a",
            framework=TestFramework.PYTEST,
            file_path="tests/test_a.py",
            start_line=1,
            end_line=5,
            snapshot_id="snap1",
            discovery_method=TestDiscoveryMethod.AST_PATTERN,
        )
        t2 = TestArtifact(
            id="test2",
            test_name="test_b",
            framework=TestFramework.PYTEST,
            file_path="tests/test_b.py",
            start_line=1,
            end_line=5,
            snapshot_id="snap1",
            discovery_method=TestDiscoveryMethod.AST_PATTERN,
        )

        # test1 calls test2 (e.g. test fixture or runner)
        rel = ExtractedRelationship(
            relationship_id="rel_between_tests",
            source_entity_id="test1",
            target_entity_id="test2",
            source_symbol_key="test1_key",
            relationship_type=RelationshipType.CALLS,
            source_file="tests/test_a.py",
            start_line=2,
            end_line=2,
            resolution_status=ResolutionStatus.DETERMINISTIC,
            snapshot_id="snap1",
        )

        mappings = mapper.map_direct_calls(
            tests=[t1, t2],
            relationships=[rel],
            snapshot_id="snap1",
        )
        assert len(mappings) == 0


# ==============================================================================
# 3. Test Intelligence Service Lifecycle Tests
# ==============================================================================

class TestIntelligenceServiceLifecycle:
    """Mock-based unit tests for service operations, mapping verification, and errors."""

    def test_create_mapping_snapshot_isolation_rejection(self):
        mock_repo = MagicMock()
        mock_reader = MagicMock()
        mock_reader.get_entity.side_effect = lambda eid: MagicMock(id=eid, snapshot_id="snap_A" if "snap_A" in eid else "snap_B")

        svc = TestIntelligenceService(repository=mock_repo, graph_reader=mock_reader)

        # Attempt to map test in snap_A to code in snap_B
        with pytest.raises(CrossSnapshotMappingError):
            svc.create_test_mapping(
                test_entity_id="func:snap_A:test.py:test_foo",
                code_entity_id="func:snap_B:app.py:foo",
                snapshot_id="snap_A",
                status=TestMappingStatus.PROPOSED,
            )

    def test_cross_repository_mapping_rejection(self):
        mock_repo = MagicMock()
        mock_reader = MagicMock()
        mock_reader.get_entity.side_effect = lambda eid: MagicMock(id=eid, snapshot_id="snap_A" if "test" in eid else "snap_B")
        mock_reader.get_snapshot.side_effect = lambda sid: MagicMock(repository_id="repo_1" if sid == "snap_A" else "repo_2")

        svc = TestIntelligenceService(repository=mock_repo, graph_reader=mock_reader)

        with pytest.raises(CrossSnapshotMappingError):
            svc.create_test_mapping(
                test_entity_id="test_foo",
                code_entity_id="code_foo",
                snapshot_id="snap_A",
                status=TestMappingStatus.PROPOSED,
            )

    def test_duplicate_mapping_rejection(self):
        mock_repo = MagicMock()
        mock_reader = MagicMock()
        mock_reader.get_entity.return_value = MagicMock(id="e1", snapshot_id="snap1")
        mock_reader.get_snapshot.return_value = MagicMock(repository_id="repo1")
        # Simulate existing mapping found in database
        mock_repo.execute_read.return_value = [{"id": "map_test:t1:c1:snap1"}]

        svc = TestIntelligenceService(repository=mock_repo, graph_reader=mock_reader)

        with pytest.raises(DuplicateTestMappingError):
            svc.create_test_mapping(
                test_entity_id="t1",
                code_entity_id="c1",
                snapshot_id="snap1",
                status=TestMappingStatus.PROPOSED,
            )

    def test_heuristic_promotion_guard(self):
        """Heuristic mappings cannot be created as VERIFIED without human review."""
        mock_repo = MagicMock()
        mock_reader = MagicMock()
        mock_reader.get_entity.return_value = MagicMock(id="e1", snapshot_id="snap1")
        mock_reader.get_snapshot.return_value = MagicMock(repository_id="repo1")

        svc = TestIntelligenceService(repository=mock_repo, graph_reader=mock_reader)

        with pytest.raises(HeuristicPromotionError):
            svc.create_test_mapping(
                test_entity_id="t1",
                code_entity_id="c1",
                snapshot_id="snap1",
                status=TestMappingStatus.VERIFIED,
                mapping_method=TestMappingMethod.HEURISTIC,
                verified_by="lead_dev",
            )

    def test_verification_attribution_mandatory(self):
        """Promoting a mapping to VERIFIED mandates a non-empty reviewer attribution."""
        mock_repo = MagicMock()
        mock_reader = MagicMock()
        mock_reader.get_entity.return_value = MagicMock(id="e1", snapshot_id="snap1")
        mock_reader.get_snapshot.return_value = MagicMock(repository_id="repo1")

        svc = TestIntelligenceService(repository=mock_repo, graph_reader=mock_reader)

        # 1. Rejection on creation
        with pytest.raises(VerificationAttributionError):
            svc.create_test_mapping(
                test_entity_id="t1",
                code_entity_id="c1",
                snapshot_id="snap1",
                status=TestMappingStatus.VERIFIED,
                verified_by="",
            )

        # 2. Rejection on update
        mock_repo.execute_read.return_value = [{"id": "m1"}]
        with pytest.raises(VerificationAttributionError):
            svc.update_test_mapping(
                mapping_id="m1",
                status=TestMappingStatus.VERIFIED,
                verified_by="   ",
            )

    def test_direct_and_transitive_association_distinction(self):
        """
        Verify synthetic call graph:
        test_checkout() -> checkout_service() -> payment_processor()
        Distinguishes direct static association from transitive dependency association.
        """
        mock_repo = MagicMock()
        mock_reader = MagicMock()

        # Mock direct records: test_checkout() directly calls checkout_service()
        mock_repo.execute_read.side_effect = [
            [
                {
                    "test_id": "test_checkout",
                    "test_name": "test_checkout",
                    "framework": "pytest",
                    "file_path": "tests/test_shop.py",
                    "start_line": 10,
                    "end_line": 20,
                    "snapshot_id": "snap1",
                    "discovery_method": "ast_pattern",
                    "class_name": None,
                    "mapping_id": "map_direct",
                    "status": "verified",
                    "mapping_method": "direct_call",
                    "evidence": "Direct call from test_checkout",
                    "confidence": 1.0,
                    "created_at": "2026-11-10T00:00:00Z",
                }
            ],
            [],  # Indirect records for checkout_service: empty
        ]

        svc = TestIntelligenceService(repository=mock_repo, graph_reader=mock_reader)
        results = svc.get_entity_tests("checkout_service", "snap1")

        assert len(results) == 1
        assert results[0].is_direct is True
        assert results[0].test_entity.id == "test_checkout"
        assert results[0].mapping.status == TestMappingStatus.VERIFIED

        # Now test payment_processor (transitive association only):
        mock_repo.execute_read.side_effect = [
            [],  # Direct records: empty
            [    # Indirect records: test_checkout reached via checkout_service
                {
                    "test_id": "test_checkout",
                    "test_name": "test_checkout",
                    "framework": "pytest",
                    "file_path": "tests/test_shop.py",
                    "start_line": 10,
                    "end_line": 20,
                    "snapshot_id": "snap1",
                    "discovery_method": "ast_pattern",
                    "class_name": None,
                    "mapping_id": "map_indirect",
                    "status": "verified",
                    "mapping_method": "heuristic",
                    "evidence": "Caller: checkout_service",
                    "confidence": 0.5,
                    "created_at": "2026-11-10T00:00:00Z",
                }
            ],
        ]

        trans_results = svc.get_entity_tests("payment_processor", "snap1")
        assert len(trans_results) == 1
        assert trans_results[0].is_direct is False
        assert trans_results[0].test_entity.id == "test_checkout"
        assert "Indirect test coverage via dependency caller" in trans_results[0].mapping.evidence

    def test_update_mapping_status_transitions(self):
        mock_repo = MagicMock()
        # Return existing record for GET_TEST_MAPPING_BY_ID
        mock_repo.execute_read.return_value = [
            {
                "id": "map1",
                "test_entity_id": "t1",
                "code_entity_id": "c1",
                "snapshot_id": "snap1",
                "status": "verified",
                "mapping_method": "manual",
                "evidence": "Reviewed by lead",
                "confidence": 1.0,
                "verification_notes": "All branches checked",
                "created_at": "2026-11-10T00:00:00Z",
                "updated_at": "2026-11-10T00:01:00Z",
                "verified_at": "2026-11-10T00:01:00Z",
                "verified_by": "lead_eng",
            }
        ]
        mock_repo.execute_write.return_value = [{"id": "map1", "status": "verified"}]

        svc = TestIntelligenceService(repository=mock_repo)
        updated = svc.update_test_mapping(
            mapping_id="map1",
            status=TestMappingStatus.VERIFIED,
            verification_notes="All branches checked",
            verified_by="lead_eng",
        )

        assert updated.status == TestMappingStatus.VERIFIED
        assert updated.verified_by == "lead_eng"

    def test_coverage_metrics_calculation(self):
        mock_repo = MagicMock()
        # Mock responses for queries
        mock_repo.execute_read.side_effect = [
            [{"total": 10}],                    # COUNT_DISCOVERED_TESTS
            [{"status": "verified", "count": 4}, {"status": "proposed", "count": 6}], # GET_MAPPING_COUNTS_BY_STATUS
            [{"total": 20}],                    # GET_ELIGIBLE_CODE_ENTITIES_COUNT
            [{"total": 8}],                     # GET_VERIFIED_CODE_ENTITIES_COUNT
            [{"total": 5}],                     # GET_PROPOSED_CODE_ENTITIES_COUNT
            [                                   # GET_REQUIREMENT_TEST_TRACEABILITY
                {"requirement_id": "req1", "has_verified_test": True},
                {"requirement_id": "req2", "has_verified_test": False},
            ],
        ]
        mock_reader = MagicMock()
        mock_reader.get_snapshot.return_value = MagicMock(repository_id="repo1")

        svc = TestIntelligenceService(repository=mock_repo, graph_reader=mock_reader)
        metrics = svc.get_coverage_metrics("snap1")

        assert metrics.discovered_tests_count == 10
        assert metrics.verified_mappings_count == 4
        assert metrics.proposed_mappings_count == 6
        assert metrics.total_eligible_code_entities == 20
        assert metrics.code_entities_with_verified_tests == 8
        assert metrics.unmapped_eligible_code_entities == 12
        # (8 / 20) * 100.0 = 40.0%
        assert metrics.verified_test_mapping_coverage_percentage == 40.0
        assert "Verified test-mapping coverage" in metrics.explanation
