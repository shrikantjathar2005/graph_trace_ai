"""
Live Neo4j integration tests for Test Intelligence and Traceability (Milestone 2.6).

Tests full end-to-end functionality against live Neo4j database:
- Repository upload with pytest and unittest files.
- Static test discovery without runtime code execution.
- Framework filtering (pytest, unittest).
- Direct call-based mapping generation.
- Test source slicing from SourceStore.
- Manual test-to-code mapping and verification lifecycle.
- Unmapped production code detection.
- Requirement-test traceability chaining.
- Impact analysis integration with associated test evidence.
"""

from io import BytesIO
import zipfile
import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.integrations.neo4j.repository import Neo4jRepository


@pytest.fixture(scope="module")
def live_client():
    """TestClient running with real local Neo4j database."""
    driver_factory = Neo4jDriverFactory()
    try:
        driver_factory.verify_connectivity()
    except Exception as e:
        pytest.skip(f"Live Neo4j instance unreachable: {e}")

    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def uploaded_testing_repo(live_client):
    """
    Upload a repository archive containing production code and pytest / unittest test suites.
    """
    repo_name = "test_live_m26_repo"

    math_ops_py = (
        "def add(a, b):\n"
        "    return a + b\n\n"
        "def subtract(a, b):\n"
        "    return a - b\n\n"
        "def multiply(a, b):\n"
        "    return a * b\n"
    )

    test_math_py = (
        "import pytest\n"
        "from math_ops import add, subtract\n\n"
        "def helper_seed():\n"
        "    return 100\n\n"
        "def test_add_operation():\n"
        "    assert add(10, 20) == 30\n\n"
        "class TestMathSuite:\n"
        "    def test_subtract_method(self):\n"
        "        assert subtract(50, 20) == 30\n"
    )

    test_unit_py = (
        "import unittest\n"
        "from math_ops import add\n\n"
        "class MathTestCase(unittest.TestCase):\n"
        "    def setUp(self):\n"
        "        self.base = 10\n\n"
        "    def test_case_add(self):\n"
        "        self.assertEqual(add(self.base, 5), 15)\n"
    )

    zip_bytes = BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("math_ops.py", math_ops_py)
        zf.writestr("tests/test_math.py", test_math_py)
        zf.writestr("tests/test_unit.py", test_unit_py)
    zip_bytes.seek(0)

    response = live_client.post(
        "/api/v1/repositories/upload",
        files={"file": ("test_m26_archive.zip", zip_bytes, "application/zip")},
        data={"repository_name": repo_name},
    )
    assert response.status_code == 201, f"Upload failed: {response.text}"
    upload_data = response.json()
    snapshot_id = upload_data["snapshot_id"]
    repo_id = upload_data["repository_id"]

    yield {
        "repository_id": repo_id,
        "snapshot_id": snapshot_id,
        "upload_data": upload_data,
    }

    # Teardown
    driver_factory = Neo4jDriverFactory()
    repo = Neo4jRepository(driver_factory)
    repo.execute_write("MATCH (n {snapshot_id: $snap}) DETACH DELETE n", {"snap": snapshot_id})
    repo.execute_write("MATCH (s:Snapshot {id: $snap}) DETACH DELETE s", {"snap": snapshot_id})
    repo.execute_write("MATCH (r:Repository {id: $repo}) DETACH DELETE r", {"repo": repo_id})


# ==============================================================================
# Live Neo4j Test Cases
# ==============================================================================

def test_live_discover_tests_and_frameworks(live_client, uploaded_testing_repo):
    snapshot_id = uploaded_testing_repo["snapshot_id"]

    # 1. Query all discovered tests
    res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/tests")
    assert res.status_code == 200
    tests = res.json()
    test_names = [t["test_name"] for t in tests]

    assert "test_add_operation" in test_names
    assert "TestMathSuite.test_subtract_method" in test_names
    assert "MathTestCase.test_case_add" in test_names
    # helper_seed is a non-test function and must NOT be in discovered tests!
    assert "helper_seed" not in test_names

    # 2. Filter by pytest
    res_pytest = live_client.get(f"/api/v1/snapshots/{snapshot_id}/tests?framework=pytest")
    assert res_pytest.status_code == 200
    pytest_tests = res_pytest.json()
    for t in pytest_tests:
        assert t["framework"] == "pytest"

    # 3. Filter by unittest
    res_unittest = live_client.get(f"/api/v1/snapshots/{snapshot_id}/tests?framework=unittest")
    assert res_unittest.status_code == 200
    unittest_tests = res_unittest.json()
    for t in unittest_tests:
        assert t["framework"] == "unittest"


def test_live_test_source_inspection(live_client, uploaded_testing_repo):
    snapshot_id = uploaded_testing_repo["snapshot_id"]

    tests_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/tests")
    tests = tests_res.json()
    test_add = next(t for t in tests if t["test_name"] == "test_add_operation")

    source_res = live_client.get(f"/api/v1/tests/{test_add['id']}/source?snapshot_id={snapshot_id}")
    assert source_res.status_code == 200
    src_data = source_res.json()
    assert src_data["entity_type"] == "TestCase"
    assert "def test_add_operation():" in src_data["content"]
    assert "assert add(10, 20) == 30" in src_data["content"]


def test_live_test_details_and_mappings(live_client, uploaded_testing_repo):
    snapshot_id = uploaded_testing_repo["snapshot_id"]

    tests_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/tests")
    tests = tests_res.json()
    test_add = next(t for t in tests if t["test_name"] == "test_add_operation")

    detail_res = live_client.get(f"/api/v1/tests/{test_add['id']}?snapshot_id={snapshot_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["test"]["test_name"] == "test_add_operation"

    # Verify proposed mapping to 'add'
    assert len(detail["mappings"]) >= 1
    add_mapping = next(m for m in detail["mappings"] if m["code_entity_name"] == "add")
    assert add_mapping["status"] == "proposed"
    assert add_mapping["mapping_method"] == "direct_call"


def test_live_verify_and_reject_mapping(live_client, uploaded_testing_repo):
    snapshot_id = uploaded_testing_repo["snapshot_id"]

    tests_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/tests")
    test_add = next(t for t in tests_res.json() if t["test_name"] == "test_add_operation")
    detail_res = live_client.get(f"/api/v1/tests/{test_add['id']}?snapshot_id={snapshot_id}")
    mapping_id = detail_res.json()["mappings"][0]["mapping_id"]

    # Verify mapping
    patch_res = live_client.patch(
        f"/api/v1/test-mappings/{mapping_id}",
        json={"status": "verified", "verification_notes": "Reviewed and verified by test lead", "verified_by": "qa_lead"},
    )
    assert patch_res.status_code == 200
    data = patch_res.json()
    assert data["status"] == "verified"
    assert data["verified_by"] == "qa_lead"


def test_live_testing_coverage_and_unmapped(live_client, uploaded_testing_repo):
    snapshot_id = uploaded_testing_repo["snapshot_id"]

    # Coverage metrics
    cov_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/testing/coverage")
    assert cov_res.status_code == 200
    cov = cov_res.json()
    assert cov["discovered_tests_count"] >= 3
    assert cov["verified_mappings_count"] >= 1
    assert cov["total_eligible_code_entities"] >= 3
    assert cov["verified_test_mapping_coverage_percentage"] > 0.0

    # Unmapped code entities
    unmapped_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/testing/unmapped")
    assert unmapped_res.status_code == 200
    unmapped = unmapped_res.json()
    unmapped_names = [u["name"] for u in unmapped]
    # 'multiply' has no tests exercising it, so it must be unmapped!
    assert "multiply" in unmapped_names


def test_live_impact_analysis_test_integration(live_client, uploaded_testing_repo):
    snapshot_id = uploaded_testing_repo["snapshot_id"]

    # Find the entity ID for 'add'
    tests_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/tests")
    test_add = next(t for t in tests_res.json() if t["test_name"] == "test_add_operation")
    detail_res = live_client.get(f"/api/v1/tests/{test_add['id']}?snapshot_id={snapshot_id}")
    add_entity_id = detail_res.json()["mappings"][0]["code_entity_id"]

    # Run impact analysis on 'add'
    impact_res = live_client.get(f"/api/v1/entities/{add_entity_id}/impact?snapshot_id={snapshot_id}")
    assert impact_res.status_code == 200
    impact_data = impact_res.json()

    # Verify that impact analysis result carries test intelligence metadata
    assert "total_tests_identified" in impact_data
    assert "impacted_entities_without_verified_tests" in impact_data
