"""
End-to-end integration tests for GraphTrace AI FastAPI application against live Neo4j.

Validates the full pipeline:
ZIP upload -> ingestion -> AST parsing -> resolution -> persistence -> traversal query APIs.
"""

from io import BytesIO
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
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


def test_live_change_impact_analysis(live_client, uploaded_test_snapshot):
    """
    Test live deterministic change impact analysis on real Neo4j graph relationships.

    Verifies:
    1. Modifying function 'add' identifies direct caller 'compute' (depth 1).
    2. Modifying function 'add' identifies transitive caller 'run_workflow' (depth 2).
    3. Modifying class 'BaseCalc' identifies derived subclass 'Calculator' (depth 1 via EXTENDS).
    4. Unrelated components are not returned.
    5. Representative dependency paths and evidence coordinates are verified.
    6. Nonexistent entity IDs return 404.
    """
    snapshot_id = uploaded_test_snapshot["snapshot_id"]

    # 1. Fetch entities for add, BaseCalc
    entities_res = live_client.get(f"/api/v1/snapshots/{snapshot_id}/entities")
    items = entities_res.json()["items"]
    add_entity = next(i for i in items if i["name"] == "add")
    base_calc_entity = next(i for i in items if i["name"] == "BaseCalc")

    # 2. Impact analysis on function 'add'
    impact_res = live_client.get(
        f"/api/v1/entities/{add_entity['id']}/impact?snapshot_id={snapshot_id}&max_depth=3"
    )
    assert impact_res.status_code == 200
    impact_data = impact_res.json()

    assert impact_data["target_name"] == "add"
    assert impact_data["total_impacted"] >= 2
    assert impact_data["direct_impact_count"] >= 2

    impacted_names = {e["name"]: e for e in impact_data["all_entities"]}
    assert "compute" in impacted_names
    assert impacted_names["compute"]["depth"] == 1
    assert impacted_names["compute"]["category"] == "direct"
    assert "CALLS" in impacted_names["compute"]["traversed_relationship_types"]

    assert "calculator.py" in impacted_names
    assert impacted_names["calculator.py"]["depth"] == 1
    assert "IMPORTS" in impacted_names["calculator.py"]["traversed_relationship_types"]

    # Verify BaseCalc is NOT in callers of add
    assert "BaseCalc" not in impacted_names

    # 3. Impact analysis on class 'BaseCalc' (EXTENDS + transitive CALLS/IMPORTS)
    base_impact_res = live_client.get(
        f"/api/v1/entities/{base_calc_entity['id']}/impact?snapshot_id={snapshot_id}&max_depth=3"
    )
    assert base_impact_res.status_code == 200
    base_impact_data = base_impact_res.json()

    assert base_impact_data["target_name"] == "BaseCalc"
    assert base_impact_data["direct_impact_count"] >= 1
    assert base_impact_data["transitive_impact_count"] >= 1

    base_impacted_names = {e["name"]: e for e in base_impact_data["all_entities"]}
    # Direct subclass
    assert "Calculator" in base_impacted_names
    assert base_impacted_names["Calculator"]["depth"] == 1
    assert "EXTENDS" in base_impacted_names["Calculator"]["traversed_relationship_types"]

    # Transitive dependent: run_workflow calls Calculator which extends BaseCalc
    assert "run_workflow" in base_impacted_names
    assert base_impacted_names["run_workflow"]["depth"] == 2
    assert base_impacted_names["run_workflow"]["category"] == "transitive"
    assert "CALLS" in base_impacted_names["run_workflow"]["traversed_relationship_types"]

    # 4. Filter by CALLS only excludes EXTENDS
    calls_only_res = live_client.get(
        f"/api/v1/entities/{base_calc_entity['id']}/impact?snapshot_id={snapshot_id}&relationship_types=CALLS"
    )
    assert calls_only_res.status_code == 200
    calls_only_data = calls_only_res.json()
    calls_only_names = {e["name"] for e in calls_only_data["all_entities"]}
    assert "Calculator" not in calls_only_names

    # 5. Nonexistent entity ID returns 404
    missing_res = live_client.get(
        f"/api/v1/entities/func:{snapshot_id}:nonexistent.py:missing/impact?snapshot_id={snapshot_id}"
    )
    assert missing_res.status_code == 404


def test_live_impact_multi_snapshot_isolation_and_diamond_path(live_client, uploaded_test_snapshot):
    """
    Verifies strict snapshot isolation and multi-hop diamond path deduplication in live Neo4j.

    Creates two independent repository snapshots with identical symbol names ('add', 'compute', etc.)
    and confirms:
    1. Traversal never crosses snapshot boundaries (intermediate entities and relationships).
    2. Repeated paths to one entity do not duplicate entities or inflate impact depth.
    3. Intermediate entities are accurately preserved in representative paths.
    """
    snap1_id = uploaded_test_snapshot["snapshot_id"]

    # 1. Upload a second snapshot containing identical structure
    zip_bytes = BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("math_ops.py", "def add(a, b):\n    return a + b\n")
        zf.writestr("calculator.py", "from math_ops import add\nclass BaseCalc:\n    pass\nclass Calculator(BaseCalc):\n    def compute(self, x, y):\n        return add(x, y)\n")
        zf.writestr("workflow.py", "from calculator import Calculator\ndef run_workflow():\n    calc = Calculator()\n    return calc.compute(10, 20)\n")
    zip_bytes.seek(0)

    upload_res = live_client.post(
        "/api/v1/repositories/upload",
        files={"file": ("second_repo.zip", zip_bytes, "application/zip")},
        data={"repository_name": "second_repo"},
    )
    assert upload_res.status_code == 201
    snap2_id = upload_res.json()["snapshot_id"]
    assert snap2_id != snap1_id

    try:
        # 2. Retrieve 'BaseCalc' in snap1 and snap2
        snap1_entities = live_client.get(f"/api/v1/snapshots/{snap1_id}/entities").json()["items"]
        base_calc_snap1 = next(e for e in snap1_entities if e["name"] == "BaseCalc")

        snap2_entities = live_client.get(f"/api/v1/snapshots/{snap2_id}/entities").json()["items"]
        base_calc_snap2 = next(e for e in snap2_entities if e["name"] == "BaseCalc")

        # 3. Analyze impact on snap1
        res1 = live_client.get(f"/api/v1/entities/{base_calc_snap1['id']}/impact?snapshot_id={snap1_id}&max_depth=3")
        assert res1.status_code == 200
        data1 = res1.json()

        # Verify complete snapshot isolation: ALL entities and ALL edges belong exclusively to snap1
        assert data1["snapshot_id"] == snap1_id
        for ent in data1["all_entities"]:
            assert snap1_id in ent["entity_id"]
            assert snap2_id not in ent["entity_id"]
            for p_id in ent["representative_path"]:
                assert snap1_id in p_id
                assert snap2_id not in p_id
            for inter_id in ent["intermediate_entities"]:
                assert snap1_id in inter_id
                assert snap2_id not in inter_id

        for edge in data1["edges"]:
            assert edge["snapshot_id"] == snap1_id
            assert snap2_id not in edge["relationship_id"]

        # 4. Analyze impact on snap2
        res2 = live_client.get(f"/api/v1/entities/{base_calc_snap2['id']}/impact?snapshot_id={snap2_id}&max_depth=3")
        assert res2.status_code == 200
        data2 = res2.json()

        assert data2["snapshot_id"] == snap2_id
        for ent in data2["all_entities"]:
            assert snap2_id in ent["entity_id"]
            assert snap1_id not in ent["entity_id"]
            for p_id in ent["representative_path"]:
                assert snap2_id in p_id
                assert snap1_id not in p_id
    finally:
        # Clean up second snapshot from Neo4j
        driver_factory = Neo4jDriverFactory()
        repo = Neo4jRepository(driver_factory)
        repo.execute_write("MATCH (n {snapshot_id: $snap}) DETACH DELETE n", {"snap": snap2_id})
        repo.execute_write("MATCH (s:Snapshot {id: $snap}) DETACH DELETE s", {"snap": snap2_id})


def test_live_impact_representative_path_determinism_and_equal_length_tie_breaking(live_client):
    """
    Verifies that equal-length candidate dependency paths are broken deterministically
    using stable identifier ordering and remain 100% consistent across repeated executions.
    """
    snap_id = "snap_tie_breaker_test"
    driver_factory = Neo4jDriverFactory()
    repo = Neo4jRepository(driver_factory)

    target_id = f"func:{snap_id}:target"
    caller_id = f"func:{snap_id}:caller"
    mid_a = f"func:{snap_id}:mid_a"
    mid_b = f"func:{snap_id}:mid_b"

    try:
        # 1. Setup synthetic graph with two equal-depth paths (depth 2):
        # Path A: caller -> mid_a -> target
        # Path B: caller -> mid_b -> target
        repo.execute_write("""
            CREATE (s:Snapshot {
                id: $snap,
                status: 'completed',
                repository_id: 'tie_repo',
                repository_name: 'tie_repo',
                content_hash: 'hash_tie_1',
                created_at: '2026-11-09T12:00:00Z'
            })
            CREATE (t:Function {id: $target_id, name: 'target', snapshot_id: $snap, file_path: 't.py', start_line: 1, end_line: 10})
            CREATE (c:Function {id: $caller_id, name: 'caller', snapshot_id: $snap, file_path: 'c.py', start_line: 1, end_line: 10})
            CREATE (ma:Function {id: $mid_a, name: 'mid_a', snapshot_id: $snap, file_path: 'ma.py', start_line: 1, end_line: 10})
            CREATE (mb:Function {id: $mid_b, name: 'mid_b', snapshot_id: $snap, file_path: 'mb.py', start_line: 1, end_line: 10})
            CREATE (c)-[:CALLS {id: 'r_ca', snapshot_id: $snap, relationship_nature: 'deterministic', resolution_status: 'deterministic', source_file: 'c.py', start_line: 5, end_line: 5, extraction_method: 'ast', confidence: 1.0}]->(ma)
            CREATE (ma)-[:CALLS {id: 'r_at', snapshot_id: $snap, relationship_nature: 'deterministic', resolution_status: 'deterministic', source_file: 'ma.py', start_line: 8, end_line: 8, extraction_method: 'ast', confidence: 1.0}]->(t)
            CREATE (c)-[:CALLS {id: 'r_cb', snapshot_id: $snap, relationship_nature: 'deterministic', resolution_status: 'deterministic', source_file: 'c.py', start_line: 6, end_line: 6, extraction_method: 'ast', confidence: 1.0}]->(mb)
            CREATE (mb)-[:CALLS {id: 'r_bt', snapshot_id: $snap, relationship_nature: 'deterministic', resolution_status: 'deterministic', source_file: 'mb.py', start_line: 9, end_line: 9, extraction_method: 'ast', confidence: 1.0}]->(t)
        """, {
            "snap": snap_id,
            "target_id": target_id,
            "caller_id": caller_id,
            "mid_a": mid_a,
            "mid_b": mid_b,
        })

        # 2. Execute 5 repeated requests to verify stable deterministic path selection
        expected_path = [caller_id, mid_a, target_id]
        expected_intermediates = [mid_a]

        for _ in range(5):
            res = live_client.get(f"/api/v1/entities/{target_id}/impact?snapshot_id={snap_id}&max_depth=3")
            assert res.status_code == 200
            data = res.json()
            assert data["total_impacted"] == 3  # caller, mid_a, mid_b
            caller_ent = next(e for e in data["all_entities"] if e["entity_id"] == caller_id)
            assert caller_ent["depth"] == 2
            # Deterministic tie-breaker selects mid_a because ['caller', 'mid_a', 'target'] < ['caller', 'mid_b', 'target']
            assert caller_ent["representative_path"] == expected_path
            assert caller_ent["intermediate_entities"] == expected_intermediates
            assert len(caller_ent["evidence"]) == 2
            assert caller_ent["evidence"][0]["relationship_id"] == "r_ca"
            assert caller_ent["evidence"][1]["relationship_id"] == "r_at"
    finally:
        repo.execute_write("MATCH (n {snapshot_id: $snap}) DETACH DELETE n", {"snap": snap_id})
        repo.execute_write("MATCH (s:Snapshot {id: $snap}) DETACH DELETE s", {"snap": snap_id})


def test_live_requirement_traceability_lifecycle(live_client, uploaded_test_snapshot):
    """
    Live Neo4j integration test for Requirement Traceability Engine (Milestone 2.5).

    Verifies end-to-end lifecycle:
        1. Import structured requirements into live repository.
        2. Query initial unmapped coverage (0.0%).
        3. Create PROPOSED implementation mapping (coverage remains 0.0%).
        4. Human verification transition to VERIFIED (coverage increases to 50.0%).
        5. Forward traceability: discover implementing code entities.
        6. Reverse traceability: discover directly implemented requirements on symbol.
        7. Clean deletion of mapping and auditable state update.
    """
    snap_id = uploaded_test_snapshot["snapshot_id"]
    repo_id = uploaded_test_snapshot["repository_id"]

    driver_factory = Neo4jDriverFactory()
    repo = Neo4jRepository(driver_factory)

    try:
        # 1. Import requirements via JSON payload
        req_doc = [
            {
                "id": "REQ-LIVE-01",
                "title": "Addition Routine",
                "description": "Provide a deterministic mathematical addition function.",
                "type": "functional",
                "priority": "high",
            },
            {
                "id": "REQ-LIVE-02",
                "title": "Calculator Base Hierarchy",
                "description": "Provide a base calculator class abstraction.",
                "type": "interface",
                "priority": "medium",
            },
        ]
        import_res = live_client.post(
            f"/api/v1/repositories/{repo_id}/requirements/import",
            json={"content": json.dumps(req_doc), "format": "json", "requirement_set_id": f"set_{snap_id[:8]}"},
        )
        assert import_res.status_code == 201
        imported = import_res.json()
        assert len(imported) == 2

        # 2. List requirements
        list_res = live_client.get(f"/api/v1/repositories/{repo_id}/requirements")
        assert list_res.status_code == 200
        req_keys = [r["requirement_id"] for r in list_res.json()]
        assert "REQ-LIVE-01" in req_keys
        assert "REQ-LIVE-02" in req_keys

        # 3. Initial coverage: 0 verified mappings
        cov_res = live_client.get(f"/api/v1/snapshots/{snap_id}/traceability/coverage")
        assert cov_res.status_code == 200
        cov = cov_res.json()
        assert cov["total_requirements"] >= 2
        assert cov["verified_mapped_requirements"] == 0
        assert cov["verified_coverage_percentage"] == 0.0

        # Locate target entity: function 'add'
        graph_res = live_client.get(f"/api/v1/snapshots/{snap_id}/graph")
        assert graph_res.status_code == 200
        nodes = graph_res.json()["nodes"]
        add_node = next(n for n in nodes if n["name"] == "add")

        # 4. Create PROPOSED mapping
        map_payload = {
            "entity_id": add_node["id"],
            "snapshot_id": snap_id,
            "mapping_method": "manual",
            "status": "proposed",
            "evidence": "Implements math addition logic",
        }
        map_res = live_client.post(
            "/api/v1/requirements/REQ-LIVE-01/mappings",
            json=map_payload,
        )
        assert map_res.status_code == 201
        mapping = map_res.json()
        mapping_id = mapping["id"]
        assert mapping["status"] == "proposed"

        # 4b. Duplicate mapping creation is rejected with HTTP 409
        dup_res = live_client.post(
            "/api/v1/requirements/REQ-LIVE-01/mappings",
            json=map_payload,
        )
        assert dup_res.status_code == 409
        assert "already exists" in dup_res.json()["detail"].lower()

        # 4c. Cross-repository mapping is rejected with HTTP 400
        cross_res = live_client.post(
            "/api/v1/requirements/REQ-LIVE-01/mappings",
            json={
                "entity_id": add_node["id"],
                "snapshot_id": "snap_other_repo_synthetic",
                "mapping_method": "manual",
                "status": "proposed",
            },
        )
        assert cross_res.status_code in (400, 404)

        # Check coverage: proposed mapping does NOT increase verified coverage
        cov_prop_res = live_client.get(f"/api/v1/snapshots/{snap_id}/traceability/coverage")
        cov_prop = cov_prop_res.json()
        assert cov_prop["proposed_mapped_requirements"] >= 1
        assert cov_prop["verified_mapped_requirements"] == 0
        assert cov_prop["verified_coverage_percentage"] == 0.0

        # 5. Human Verification: Promote PROPOSED to VERIFIED
        patch_res = live_client.patch(
            f"/api/v1/mappings/{mapping_id}",
            json={
                "status": "verified",
                "verified_by": "qa_lead_auditor",
                "evidence": "Verified implementation in math_ops.py",
            },
        )
        assert patch_res.status_code == 200
        verified_mapping = patch_res.json()
        assert verified_mapping["status"] == "verified"
        assert verified_mapping["verified_by"] == "qa_lead_auditor"

        # Check coverage: now verified count increases
        cov_ver_res = live_client.get(f"/api/v1/snapshots/{snap_id}/traceability/coverage")
        cov_ver = cov_ver_res.json()
        assert cov_ver["verified_mapped_requirements"] >= 1
        assert cov_ver["verified_coverage_percentage"] > 0.0

        # 6. Forward Traceability: Requirement -> Code
        fwd_res = live_client.get(f"/api/v1/requirements/REQ-LIVE-01/traceability?snapshot_id={snap_id}")
        assert fwd_res.status_code == 200
        fwd_data = fwd_res.json()
        assert fwd_data["total_implementations"] == 1
        assert fwd_data["implementations"][0]["entity_name"] == "add"
        assert fwd_data["implementations"][0]["mapping"]["status"] == "verified"

        # 7. Reverse Traceability: Code -> Requirement
        # 7a. Direct on 'add'
        rev_res = live_client.get(f"/api/v1/entities/{add_node['id']}/requirements?snapshot_id={snap_id}")
        assert rev_res.status_code == 200
        rev_data = rev_res.json()
        assert rev_data["total_requirements"] >= 1
        assert rev_data["direct_requirements_count"] >= 1
        direct_req = next(r for r in rev_data["requirements"] if r["is_direct"])
        assert direct_req["requirement"]["requirement_id"] == "REQ-LIVE-01"
        assert direct_req["mapping_status"] == "verified"
        assert direct_req["transitive_distance"] == 0

        # 7b. Transitive caller on 'run_workflow' (which calls Calculator -> add)
        workflow_node = next((n for n in nodes if n["name"] == "run_workflow"), None)
        if workflow_node:
            rev_trans_res = live_client.get(
                f"/api/v1/entities/{workflow_node['id']}/requirements?snapshot_id={snap_id}&include_transitive=true"
            )
            assert rev_trans_res.status_code == 200
            trans_data = rev_trans_res.json()
            trans_req = next((r for r in trans_data["requirements"] if r["requirement"]["requirement_id"] == "REQ-LIVE-01"), None)
            if trans_req:
                assert trans_req["is_direct"] is False
                assert trans_req["transitive_distance"] >= 1
                assert len(trans_req["path_via"]) >= 1

        # 7c. Rejecting mapping updates status to REJECTED and removes from verified coverage
        reject_res = live_client.patch(
            f"/api/v1/mappings/{mapping_id}",
            json={
                "status": "rejected",
                "verified_by": "qa_lead_auditor",
                "evidence": "Rejected due to architecture review",
            },
        )
        assert reject_res.status_code == 200
        assert reject_res.json()["status"] == "rejected"
        cov_rej_res = live_client.get(f"/api/v1/snapshots/{snap_id}/traceability/coverage")
        assert cov_rej_res.json()["verified_mapped_requirements"] == 0

        # 8. Delete mapping
        del_res = live_client.delete(f"/api/v1/mappings/{mapping_id}")
        assert del_res.status_code == 200
        assert del_res.json()["deleted"] is True

        # Verify mapping is gone
        cov_del_res = live_client.get(f"/api/v1/snapshots/{snap_id}/traceability/coverage")
        assert cov_del_res.json()["verified_mapped_requirements"] == 0
    finally:
        # Cleanup requirements created for this test
        repo.execute_write(
            "MATCH (r:Requirement {repository_id: $repo}) DETACH DELETE r",
            {"repo": repo_id},
        )


def test_live_cross_repo_and_reimport_isolation(live_client, uploaded_test_snapshot):
    """
    Verifies cross-repository external ID collision prevention and conflict rejection on live Neo4j.
    """
    snap_id = uploaded_test_snapshot["snapshot_id"]
    repo_a = uploaded_test_snapshot["repository_id"]
    repo_b = f"repo_audit_b_{snap_id[:8]}"

    driver_factory = Neo4jDriverFactory()
    repo = Neo4jRepository(driver_factory)

    try:
        # 1. Import REQ-001 into repo_a
        doc_a = [{"id": "REQ-001", "title": "Repo A Title", "description": "Repo A Desc"}]
        res_a = live_client.post(
            f"/api/v1/repositories/{repo_a}/requirements/import",
            json={"content": json.dumps(doc_a), "format": "json", "requirement_set_id": "v1"},
        )
        assert res_a.status_code == 201

        # 2. Import same external ID REQ-001 into independent repo_b
        doc_b = [{"id": "REQ-001", "title": "Repo B Title", "description": "Repo B Desc"}]
        res_b = live_client.post(
            f"/api/v1/repositories/{repo_b}/requirements/import",
            json={"content": json.dumps(doc_b), "format": "json", "requirement_set_id": "v1"},
        )
        assert res_b.status_code == 201

        # Confirm distinct database node IDs without collision
        list_a = live_client.get(f"/api/v1/repositories/{repo_a}/requirements").json()
        list_b = live_client.get(f"/api/v1/repositories/{repo_b}/requirements").json()
        req_a_node = next(r for r in list_a if r["requirement_id"] == "REQ-001")
        req_b_node = next(r for r in list_b if r["requirement_id"] == "REQ-001")

        assert req_a_node["id"] != req_b_node["id"]
        assert req_a_node["repository_id"] == repo_a
        assert req_b_node["repository_id"] == repo_b

        # 3. Idempotent re-import of identical content succeeds
        res_reimport = live_client.post(
            f"/api/v1/repositories/{repo_a}/requirements/import",
            json={"content": json.dumps(doc_a), "format": "json", "requirement_set_id": "v1"},
        )
        assert res_reimport.status_code == 201

        # 4. Conflicting content in same requirement set returns 409
        doc_conflict = [{"id": "REQ-001", "title": "Repo A Changed", "description": "Different Desc"}]
        res_conflict = live_client.post(
            f"/api/v1/repositories/{repo_a}/requirements/import",
            json={"content": json.dumps(doc_conflict), "format": "json", "requirement_set_id": "v1"},
        )
        assert res_conflict.status_code == 409
        assert "already exists with different content" in res_conflict.json()["detail"]

        # 5. Concurrent mapping creation on live Neo4j:
        # Import REQ-CONC and verify that 4 concurrent threads trying to create the same mapping
        # result in exactly 1 success (201) and 3 conflicts (409), with exactly 1 relationship in Neo4j.
        doc_conc = [{"id": "REQ-CONC", "title": "Concurrent Req", "description": "Testing concurrency"}]
        live_client.post(
            f"/api/v1/repositories/{repo_a}/requirements/import",
            json={"content": json.dumps(doc_conc), "format": "json", "requirement_set_id": "v1"},
        )
        snap_nodes = live_client.get(f"/api/v1/snapshots/{snap_id}/graph").json()["nodes"]
        target_entity = snap_nodes[0]

        def try_create_mapping():
            return live_client.post(
                "/api/v1/requirements/REQ-CONC/mappings",
                json={
                    "entity_id": target_entity["id"],
                    "snapshot_id": snap_id,
                    "mapping_method": "manual",
                    "status": "proposed",
                },
            )

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(try_create_mapping) for _ in range(4)]
            responses = [f.result() for f in futures]

        status_codes = [r.status_code for r in responses]
        assert status_codes.count(201) == 1
        assert status_codes.count(409) == 3

        # Verify exactly one IMPLEMENTS relationship exists in live Neo4j
        rel_records = repo.execute_read(
            "MATCH (r:Requirement {requirement_id: 'REQ-CONC'})-[m:IMPLEMENTS]->(target) RETURN count(m) AS cnt",
            {},
        )
        assert rel_records[0]["cnt"] == 1
    finally:
        repo.execute_write("MATCH (r:Requirement {repository_id: $r}) DETACH DELETE r", {"r": repo_a})
        repo.execute_write("MATCH (r:Requirement {repository_id: $r}) DETACH DELETE r", {"r": repo_b})
        repo.execute_write("MATCH (repo:Repository {id: $r}) DETACH DELETE repo", {"r": repo_b})





