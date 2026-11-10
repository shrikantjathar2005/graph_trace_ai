"""
Live Neo4j integration tests for Deterministic Evidence Retrieval Engine (Milestone 3.1).

Tests full end-to-end multi-source evidence assembly against live Neo4j database:
- Repository upload with production code and test suites.
- Requirement artifact ingestion and human verification.
- Automatic test discovery and mapping.
- AST dependency extraction and caller discovery.
- Change impact analysis blast radius calculation.
- Source excerpt retrieval and SHA-256 integrity verification.
- Evidence bundle retrieval via POST /api/v1/evidence/retrieve.
- Bounded ranking, provenance metadata, and deterministic tiering.
"""

from io import BytesIO
import json
import zipfile
import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.integrations.neo4j.repository import Neo4jRepository


@pytest.fixture(scope="module")
def live_client():
    """TestClient running against real local Neo4j database."""
    driver_factory = Neo4jDriverFactory()
    try:
        driver_factory.verify_connectivity()
    except Exception as e:
        pytest.skip(f"Live Neo4j instance unreachable: {e}")

    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def uploaded_evidence_repo(live_client):
    """
    Upload a repository archive containing production code, callers, and test suites,
    plus ingest a requirement and verify its mapping to target code entity.
    """
    repo_name = "test_live_m31_evidence_repo"

    auth_service_py = (
        "def hash_password(pwd: str) -> str:\n"
        "    return f'hash_{pwd}'\n\n"
        "def authenticate_user(username: str, pwd: str) -> bool:\n"
        "    hashed = hash_password(pwd)\n"
        "    return username == 'admin' and hashed == 'hash_secret'\n\n"
        "def login_endpoint(request: dict) -> bool:\n"
        "    return authenticate_user(request.get('user'), request.get('pass'))\n"
    )

    test_auth_py = (
        "import pytest\n"
        "from auth_service import authenticate_user\n\n"
        "def test_authenticate_success():\n"
        "    assert authenticate_user('admin', 'secret') is True\n"
    )

    zip_bytes = BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("auth_service.py", auth_service_py)
        zf.writestr("tests/test_auth.py", test_auth_py)
    zip_bytes.seek(0)

    response = live_client.post(
        "/api/v1/repositories/upload",
        files={"file": ("test_m31_archive.zip", zip_bytes, "application/zip")},
        data={"repository_name": repo_name},
    )
    assert response.status_code == 201, f"Upload failed: {response.text}"
    upload_data = response.json()
    snapshot_id = upload_data["snapshot_id"]
    repo_id = upload_data["repository_id"]

    # Ingest requirement
    req_json = {
        "requirements": [
            {
                "id": "REQ-SEC-001",
                "title": "Secure User Authentication",
                "description": "System shall authenticate admin users with hashed credentials.",
                "priority": "high",
                "type": "security",
            }
        ]
    }
    req_file_bytes = BytesIO(json.dumps(req_json).encode("utf-8"))
    req_resp = live_client.post(
        f"/api/v1/repositories/{repo_id}/requirements/import",
        files={"file": ("srs.json", req_file_bytes, "application/json")},
        data={"requirement_set_id": "reqset_m31_live"},
    )
    assert req_resp.status_code == 201, f"Req import failed: {req_resp.text}"

    # Locate authenticate_user entity ID
    graph_resp = live_client.get(f"/api/v1/snapshots/{snapshot_id}/graph")
    assert graph_resp.status_code == 200
    graph_nodes = graph_resp.json()["nodes"]
    auth_node = next(n for n in graph_nodes if n["name"] == "authenticate_user")
    auth_entity_id = auth_node["id"]

    # Create and verify requirement mapping
    map_resp = live_client.post(
        f"/api/v1/requirements/req:{repo_id}:reqset_m31_live:REQ-SEC-001/mappings",
        json={
            "entity_id": auth_entity_id,
            "snapshot_id": snapshot_id,
            "evidence": "Implements password verification logic",
        },
    )
    assert map_resp.status_code == 201, f"Mapping failed: {map_resp.text}"
    mapping_id = map_resp.json()["id"]

    verify_resp = live_client.patch(
        f"/api/v1/mappings/{mapping_id}",
        json={"status": "verified", "verified_by": "auditor"},
    )
    assert verify_resp.status_code == 200, f"Verify mapping failed: {verify_resp.text}"

    yield {
        "repository_id": repo_id,
        "snapshot_id": snapshot_id,
        "target_entity_id": auth_entity_id,
    }

    # Teardown
    repo = Neo4jRepository(Neo4jDriverFactory())
    repo.execute_write(
        "MATCH (n) WHERE n.repository_id = $repo_id OR n.snapshot_id = $snap_id DETACH DELETE n",
        {"repo_id": repo_id, "snap_id": snapshot_id},
    )


def test_evidence_retrieval_live_e2e(live_client, uploaded_evidence_repo):
    """
    Verify complete multi-source evidence bundle assembly against live Neo4j graph.
    """
    target_id = uploaded_evidence_repo["target_entity_id"]
    snapshot_id = uploaded_evidence_repo["snapshot_id"]
    repo_id = uploaded_evidence_repo["repository_id"]

    req_payload = {
        "target_entity_id": target_id,
        "snapshot_id": snapshot_id,
        "repository_id": repo_id,
        "include_heuristic": False,
        "include_source_excerpts": True,
        "max_depth": 3,
        "max_evidence_items": 50,
    }

    resp = live_client.post("/api/v1/evidence/retrieve", json=req_payload)
    assert resp.status_code == 200, f"Evidence retrieval failed: {resp.text}"
    bundle = resp.json()

    # Target entity assertions
    assert bundle["target_entity_id"] == target_id
    assert bundle["snapshot_id"] == snapshot_id
    assert bundle["repository_id"] == repo_id
    assert bundle["target_entity"]["name"] == "authenticate_user"
    assert bundle["target_entity"]["role"] == "target"

    # Requirements evidence assertions (Verified requirement present)
    assert len(bundle["requirements"]) >= 1
    req_item = next(r for r in bundle["requirements"] if r["external_id"] == "REQ-SEC-001")
    assert req_item["mapping_status"] == "verified"
    assert req_item["is_direct"] is True
    assert req_item["title"] == "Secure User Authentication"

    # Test evidence assertions (Direct test discovered and mapped)
    assert len(bundle["tests"]) >= 1
    test_item = next(t for t in bundle["tests"] if "test_authenticate_success" in t["test_name"])
    assert test_item["is_direct"] is True
    assert test_item["framework"] == "pytest"

    # Dependency relationships (Outgoing call to hash_password)
    assert len(bundle["dependency_relationships"]) >= 1
    dep_hash = next(d for d in bundle["dependency_relationships"] if "hash_password" in d["target_id"])
    assert dep_hash["relationship_type"] == "CALLS"
    assert dep_hash["certainty"] == "deterministic"

    # Change impact blast radius (login_endpoint depends on authenticate_user)
    assert bundle["impact_summary"]["total_impacted"] >= 1
    assert bundle["impact_summary"]["direct_impacted_count"] >= 1

    # Source excerpt assertions
    assert len(bundle["source_excerpts"]) >= 1
    excerpt = bundle["source_excerpts"][0]
    assert excerpt["file_path"] == "auth_service.py"
    assert "def authenticate_user" in excerpt["content"]
    assert len(excerpt["source_hash"]) == 64  # valid SHA-256 hex string

    # Ranked evidence items assertions
    items = bundle["items"]
    assert len(items) >= 4
    # Item 1 is target entity (Rank 1)
    assert items[0]["evidence_type"] == "target_entity"
    assert items[0]["rank"] == 1
    # Check that ranks are monotonic 1-based
    ranks = [it["rank"] for it in items]
    assert ranks == list(range(1, len(items) + 1))

    # Evidence Statistics assertions
    stats = bundle["statistics"]
    assert stats["total_items"] == len(items)
    assert stats["deterministic_count"] >= 1
    assert stats["requirements_count"] >= 1
    assert stats["tests_count"] >= 1
    assert stats["dependencies_count"] >= 1
    assert stats["source_excerpts_count"] >= 1
    assert stats["retrieval_duration_ms"] > 0


def test_evidence_retrieval_non_existent_entity_returns_404(live_client, uploaded_evidence_repo):
    snapshot_id = uploaded_evidence_repo["snapshot_id"]
    resp = live_client.post(
        "/api/v1/evidence/retrieve",
        json={
            "target_entity_id": f"func:{snapshot_id}:ghost.py:missing",
            "snapshot_id": snapshot_id,
        },
    )
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_evidence_retrieval_non_existent_snapshot_returns_404(live_client, uploaded_evidence_repo):
    target_id = uploaded_evidence_repo["target_entity_id"]
    resp = live_client.post(
        "/api/v1/evidence/retrieve",
        json={
            "target_entity_id": target_id,
            "snapshot_id": "snap_non_existent_12345",
        },
    )
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_evidence_retrieval_live_truncation_integrity(live_client, uploaded_evidence_repo):
    """
    Live Neo4j audit test: verify small max_evidence_items produces a consistent,
    dependency-aware bundle with no dangling endpoints and accurate truncation reasons.
    """
    target_id = uploaded_evidence_repo["target_entity_id"]
    snapshot_id = uploaded_evidence_repo["snapshot_id"]
    repo_id = uploaded_evidence_repo["repository_id"]

    req_payload = {
        "target_entity_id": target_id,
        "snapshot_id": snapshot_id,
        "repository_id": repo_id,
        "include_heuristic": False,
        "include_source_excerpts": True,
        "max_evidence_items": 2,
    }

    resp = live_client.post("/api/v1/evidence/retrieve", json=req_payload)
    assert resp.status_code == 200, f"Evidence retrieval failed: {resp.text}"
    bundle = resp.json()

    assert bundle["is_truncated"] is True
    assert len(bundle["items"]) == 2
    assert len(bundle["truncation_reasons"]) >= 1
    assert any("max_evidence_items=2" in r for r in bundle["truncation_reasons"])
    assert bundle["include_heuristic"] is False

    # Check endpoints invariant on live database bundle
    known_ce_ids = {ce["entity_id"] for ce in bundle["code_entities"]}
    for rel in bundle["dependency_relationships"]:
        assert rel["source_id"] in known_ce_ids, f"Dangling source {rel['source_id']}"
        assert rel["target_id"] in known_ce_ids, f"Dangling target {rel['target_id']}"

    # Retained subcollections must not exceed retained items
    retained_item_source_ids = {it["source_entity_id"] for it in bundle["items"]}
    for req in bundle["requirements"]:
        assert req["requirement_id"] in retained_item_source_ids
    for test in bundle["tests"]:
        assert test["test_entity_id"] in retained_item_source_ids


def test_evidence_retrieval_live_heuristic_flag(live_client, uploaded_evidence_repo):
    """
    Live Neo4j audit test: verify include_heuristic flag propagation in response bundle.
    """
    target_id = uploaded_evidence_repo["target_entity_id"]
    snapshot_id = uploaded_evidence_repo["snapshot_id"]
    repo_id = uploaded_evidence_repo["repository_id"]

    req_payload = {
        "target_entity_id": target_id,
        "snapshot_id": snapshot_id,
        "repository_id": repo_id,
        "include_heuristic": True,
        "max_evidence_items": 10,
    }

    resp = live_client.post("/api/v1/evidence/retrieve", json=req_payload)
    assert resp.status_code == 200, f"Evidence retrieval failed: {resp.text}"
    bundle = resp.json()

    assert bundle["include_heuristic"] is True
