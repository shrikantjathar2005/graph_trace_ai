"""
End-to-end integration tests for GraphTrace AI FastAPI application against live Neo4j.

Validates the full pipeline:
ZIP upload -> ingestion -> AST parsing -> resolution -> persistence -> traversal query APIs.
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
    """
    TestClient running with real local Neo4j database.
    """
    driver_factory = Neo4jDriverFactory()
    try:
        driver_factory.verify_connectivity()
    except Exception as e:
        pytest.skip(f"Live Neo4j instance unreachable: {e}")

    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def uploaded_test_snapshot(live_client):
    """
    Upload a sample multi-file repository archive to test live REST API endpoints.
    Cleans up created snapshot nodes and relationships at teardown.
    """
    repo_name = "test_live_api_repo"

    math_ops_py = (
        "def add(a, b):\n"
        "    return a + b\n"
    )
    calculator_py = (
        "from math_ops import add\n\n"
        "class BaseCalc:\n"
        "    pass\n\n"
        "class Calculator(BaseCalc):\n"
        "    def compute(self, x, y):\n"
        "        return add(x, y)\n"
    )
    workflow_py = (
        "from calculator import Calculator\n\n"
        "def run_workflow():\n"
        "    calc = Calculator()\n"
        "    return calc.compute(10, 20)\n"
    )

    zip_bytes = BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("math_ops.py", math_ops_py)
        zf.writestr("calculator.py", calculator_py)
        zf.writestr("workflow.py", workflow_py)
    zip_bytes.seek(0)

    response = live_client.post(
        "/api/v1/repositories/upload",
        files={"file": ("test_live_api_repo.zip", zip_bytes, "application/zip")},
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

    # Teardown: purge test snapshot nodes and relationships
    driver_factory = Neo4jDriverFactory()
    repo = Neo4jRepository(driver_factory)
    repo.execute_write(
        "MATCH (n {snapshot_id: $snap}) DETACH DELETE n",
        {"snap": snapshot_id},
    )
    repo.execute_write(
        "MATCH (s:Snapshot {id: $snap}) DETACH DELETE s",
        {"snap": snapshot_id},
    )
    repo.execute_write(
        "MATCH (r:Repository {id: $repo}) DETACH DELETE r",
        {"repo": repo_id},
    )


def test_live_health_endpoint(live_client):
    response = live_client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["neo4j_connected"] is True
    assert "Neo4j" in data["neo4j_version"]


def test_live_repository_and_snapshot_listing(live_client, uploaded_test_snapshot):
    repo_id = uploaded_test_snapshot["repository_id"]
    snapshot_id = uploaded_test_snapshot["snapshot_id"]

    # 1. List repositories
    repos_res = live_client.get("/api/v1/repositories")
    assert repos_res.status_code == 200
    repos = repos_res.json()
    assert any(r["repository_id"] == repo_id for r in repos)

    # 2. List snapshots for repository
    snaps_res = live_client.get(f"/api/v1/repositories/{repo_id}/snapshots")
    assert snaps_res.status_code == 200
    snaps = snaps_res.json()
    assert any(s["snapshot_id"] == snapshot_id for s in snaps)


def test_live_snapshot_metrics(live_client, uploaded_test_snapshot):
    snapshot_id = uploaded_test_snapshot["snapshot_id"]
    response = live_client.get(f"/api/v1/snapshots/{snapshot_id}/metrics")
    assert response.status_code == 200
    data = response.json()
    assert data["snapshot_id"] == snapshot_id
    assert data["total_nodes"] > 0
    assert data["total_relationships"] > 0
    assert "Function" in data["node_counts"]
    assert "Class" in data["node_counts"]


def test_live_snapshot_graph(live_client, uploaded_test_snapshot):
    snapshot_id = uploaded_test_snapshot["snapshot_id"]
    response = live_client.get(f"/api/v1/snapshots/{snapshot_id}/graph?node_limit=100&edge_limit=200")
    assert response.status_code == 200
    data = response.json()
    assert data["snapshot_id"] == snapshot_id
    assert data["total_nodes"] > 0
    assert data["total_edges"] > 0
    assert len(data["nodes"]) == data["total_nodes"]
    assert len(data["edges"]) == data["total_edges"]
    assert any(n["type"] in ("Class", "Function", "Method") for n in data["nodes"])
    assert any(e["type"] in ("CALLS", "DEFINES", "CONTAINS", "EXTENDS") for e in data["edges"])


def test_live_search_and_filter_entities(live_client, uploaded_test_snapshot):
    snapshot_id = uploaded_test_snapshot["snapshot_id"]

    # Search for functions named 'add'
    res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/entities?entity_type=Function&query=add")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 1
    assert any(item["name"] == "add" for item in data["items"])


def test_live_entity_detail_lookup(live_client, uploaded_test_snapshot):
    snapshot_id = uploaded_test_snapshot["snapshot_id"]

    # Find the entity ID for 'add'
    entities_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/entities?query=add")
    items = entities_res.json()["items"]
    add_entity = next(i for i in items if i["name"] == "add")

    # Detail lookup
    detail_res = live_client.get(f"/api/v1/entities/{add_entity['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["name"] == "add"
    assert detail["type"] == "Function"
    assert detail["file_path"] == "math_ops.py"


def test_live_callers_and_callees(live_client, uploaded_test_snapshot):
    snapshot_id = uploaded_test_snapshot["snapshot_id"]

    # Find 'compute' method entity
    entities_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/entities?query=compute")
    items = entities_res.json()["items"]
    compute_entity = next(i for i in items if i["name"] == "compute")

    # Callees of 'compute' should include 'add'
    callees_res = live_client.get(f"/api/v1/entities/{compute_entity['id']}/callees")
    assert callees_res.status_code == 200
    callees = callees_res.json()
    assert any(c["target_name"] == "add" for c in callees)

    # Callers of 'add' should include 'compute'
    add_entity_id = next(c["target_id"] for c in callees if c["target_name"] == "add")
    callers_res = live_client.get(f"/api/v1/entities/{add_entity_id}/callers")
    assert callers_res.status_code == 200
    callers = callers_res.json()
    assert any(c["caller_name"] == "compute" for c in callers)


def test_live_dependency_traversal(live_client, uploaded_test_snapshot):
    snapshot_id = uploaded_test_snapshot["snapshot_id"]

    entities_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/entities?query=compute")
    items = entities_res.json()["items"]
    compute_entity = next(i for i in items if i["name"] == "compute")

    # Traverse dependencies from compute up to depth 2
    dep_res = live_client.get(f"/api/v1/entities/{compute_entity['id']}/dependencies?max_depth=2")
    assert dep_res.status_code == 200
    dep_data = dep_res.json()
    assert dep_data["total_entities"] >= 1
    assert dep_data["total_edges"] >= 1
    assert any(e["target_id"] == compute_entity["id"] or e["source_id"] == compute_entity["id"] for e in dep_data["edges"])


def test_live_class_hierarchy(live_client, uploaded_test_snapshot):
    snapshot_id = uploaded_test_snapshot["snapshot_id"]

    # Find Calculator class
    entities_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/entities?entity_type=Class&query=Calculator")
    items = entities_res.json()["items"]
    calc_entity = next(i for i in items if i["name"] == "Calculator")

    hierarchy_res = live_client.get(f"/api/v1/entities/{calc_entity['id']}/hierarchy")
    assert hierarchy_res.status_code == 200
    h_data = hierarchy_res.json()
    assert h_data["class_name"] == "Calculator"
    assert len(h_data["direct_parents"]) >= 1
    assert any(p["class_name"] == "BaseCalc" for p in h_data["direct_parents"])


def test_live_cycle_detection(live_client, uploaded_test_snapshot):
    snapshot_id = uploaded_test_snapshot["snapshot_id"]
    cycles_res = live_client.get(f"/api/v1/traversal/cycles?snapshot_id={snapshot_id}&relationship_type=CALLS")
    assert cycles_res.status_code == 200
    data = cycles_res.json()
    assert "has_cycles" in data
    assert "cycles" in data


def test_live_source_code_retrieval(live_client, uploaded_test_snapshot):
    snapshot_id = uploaded_test_snapshot["snapshot_id"]

    # Retrieve compute method entity
    entities_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/entities?query=compute")
    items = entities_res.json()["items"]
    compute_entity = next(i for i in items if i["name"] == "compute")

    # Request source code slice with 5 context lines
    source_res = live_client.get(
        f"/api/v1/snapshots/{snapshot_id}/source?entity_id={compute_entity['id']}&context_lines=5"
    )
    assert source_res.status_code == 200
    source_data = source_res.json()

    assert source_data["snapshot_id"] == snapshot_id
    assert source_data["entity_id"] == compute_entity["id"]
    assert source_data["file_path"] == "calculator.py"
    assert "def compute(self, x, y):" in source_data["content"]
    assert source_data["sha256_hash"] is not None
    assert len(source_data["lines"]) > 0

    # Verify that target lines are marked is_target=True
    target_lines = [l for l in source_data["lines"] if l["is_target"]]
    assert len(target_lines) >= 2
    assert any("def compute" in l["content"] for l in target_lines)


def test_live_source_persistence_across_app_restarts_and_snapshot_isolation(live_client, uploaded_test_snapshot):
    """
    Closure Audit Verification:
    1. Confirm source artifacts exist on disk in persistent storage.
    2. Retrieve source and record SHA-256 digest.
    3. Simulate application restart: instantiate fresh TestClient against the same storage.
    4. Retrieve source again and verify exact digest and content match.
    5. Verify snapshot isolation: different/bogus snapshot IDs cannot access this snapshot's source.
    """
    from src.api.dependencies import get_source_store

    snapshot_id = uploaded_test_snapshot["snapshot_id"]
    store = get_source_store()

    # 1. Verify source artifacts exist on disk permanently
    assert store.has_snapshot(snapshot_id)
    snapshot_dir = store.get_snapshot_dir(snapshot_id)
    assert (snapshot_dir / "manifest.json").exists()
    assert (snapshot_dir / "src" / "calculator.py").exists()

    # 2. Retrieve entity and original source
    entities_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/entities?query=compute")
    compute_entity = next(i for i in entities_res.json()["items"] if i["name"] == "compute")

    resp1 = live_client.get(f"/api/v1/snapshots/{snapshot_id}/source?entity_id={compute_entity['id']}&context_lines=3")
    assert resp1.status_code == 200
    data1 = resp1.json()
    digest1 = data1["sha256_hash"]
    content1 = data1["content"]

    # 3. Simulate process restart by creating fresh TestClient instance
    with TestClient(app) as fresh_client:
        resp2 = fresh_client.get(f"/api/v1/snapshots/{snapshot_id}/source?entity_id={compute_entity['id']}&context_lines=3")
        assert resp2.status_code == 200
        data2 = resp2.json()

        # 4. Verify content and digest are unchanged across restarts
        assert data2["sha256_hash"] == digest1
        assert data2["content"] == content1
        assert data2["lines"] == data1["lines"]

        # 5. Verify snapshot isolation: another snapshot ID cannot access these files
        bogus_resp = fresh_client.get(f"/api/v1/snapshots/snap_other_isolated/source?entity_id={compute_entity['id']}")
        assert bogus_resp.status_code == 404


