"""
Frontend Integration and Static File Serving Verification Suite (M2.2).

Note on Scope:
- These tests verify HTTP-level static asset serving and API route coexistence using Starlette TestClient.
- TestFrontendAPIWorkflowEmulation tests the sequential REST API requests issued by the frontend UI
  (ZIP upload, repository listing, snapshot graph query, entity inspection, and cycle detection).
- These tests do NOT use a headless browser automation framework (such as Playwright or Selenium)
  and do not execute client-side JavaScript or HTML5 Canvas rendering in a browser engine.
"""

import io
import zipfile
import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.integrations.neo4j.driver import Neo4jDriverFactory


def _make_test_zip() -> bytes:
    """Create a minimal Python repository zip for end-to-end frontend testing."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "service/auth.py",
            "class AuthService:\n"
            "    def authenticate(self, user: str) -> bool:\n"
            "        return self.verify(user)\n"
            "    def verify(self, user: str) -> bool:\n"
            "        return len(user) > 0\n",
        )
        zf.writestr(
            "service/client.py",
            "from service.auth import AuthService\n"
            "def handle_login(username: str) -> bool:\n"
            "    svc = AuthService()\n"
            "    return svc.authenticate(username)\n",
        )
    return buf.getvalue()


@pytest.fixture(scope="module")
def app_client():
    app = create_app()
    with TestClient(app) as client:
        yield client


class TestStaticAssetsServing:
    """Test that FastAPI correctly serves frontend files directly."""

    def test_serve_index_html(self, app_client: TestClient):
        response = app_client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert "GraphTrace" in response.text
        assert '<script defer src="/api.js"></script>' in response.text
        assert '<script defer src="/app.js"></script>' in response.text
        assert 'data-view="evidence"' in response.text
        assert "Evidence explorer" in response.text

    def test_serve_styles_css(self, app_client: TestClient):
        response = app_client.get("/styles.css")
        assert response.status_code == 200
        assert "text/css" in response.headers["content-type"]
        assert "--primary" in response.text or "body" in response.text
        assert ".certainty-badge" in response.text
        assert ".certainty-deterministic" in response.text
        assert ".evidence-metrics-bar" in response.text
        assert ".evidence-tabs-nav" in response.text

    def test_serve_api_client_js(self, app_client: TestClient):
        response = app_client.get("/api.js")
        assert response.status_code == 200
        assert "javascript" in response.headers["content-type"]
        assert "GraphTraceAPI" in response.text
        assert "getSnapshotEntitySource" in response.text
        assert "retrieveEvidence" in response.text

    def test_serve_app_js(self, app_client: TestClient):
        response = app_client.get("/app.js")
        assert response.status_code == 200
        assert "javascript" in response.headers["content-type"]
        assert "GraphTraceApp" in response.text
        assert "renderInspectorSource" in response.text
        assert "evidencePage" in response.text
        assert "loadEvidenceBundle" in response.text
        assert "generateEvidenceResultsHTML" in response.text
        assert "renderCertaintyBadge" in response.text


class TestAPIRouteCoexistence:
    """Test that static file mounting does not shadow API or OpenAPI endpoints."""

    def test_health_endpoint(self, app_client: TestClient):
        response = app_client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "version" in data

    def test_docs_endpoint(self, app_client: TestClient):
        response = app_client.get("/docs")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]

    def test_openapi_spec(self, app_client: TestClient):
        response = app_client.get("/openapi.json")
        assert response.status_code == 200
        spec = response.json()
        assert "/api/v1/snapshots/{snapshot_id}/graph" in spec["paths"]
        assert "/api/v1/repositories/upload" in spec["paths"]


class TestFrontendAPIWorkflowEmulation:
    """Test the sequential REST API workflow executed by the frontend UI with live Neo4j."""

    @pytest.fixture(autouse=True)
    def skip_if_no_neo4j(self):
        try:
            Neo4jDriverFactory().verify_connectivity()
        except Exception as e:
            pytest.skip(f"Live Neo4j instance unavailable: {e}")

    def test_full_frontend_api_workflow(self, app_client: TestClient):
        # 1. Upload repository archive (simulates dropzone submit)
        zip_bytes = _make_test_zip()
        upload_resp = app_client.post(
            "/api/v1/repositories/upload",
            files={"file": ("frontend_test_repo.zip", zip_bytes, "application/zip")},
            data={"repository_name": "frontend-test-repo"},
        )
        assert upload_resp.status_code == 201
        upload_data = upload_resp.json()
        repo_id = upload_data["repository_id"]
        snap_id = upload_data["snapshot_id"]
        assert upload_data["nodes_created"] > 0
        assert upload_data["relationships_created"] > 0

        # 2. Fetch repositories list (simulates Repository Selector modal)
        repos_resp = app_client.get("/api/v1/repositories")
        assert repos_resp.status_code == 200
        repo_ids = [r["repository_id"] for r in repos_resp.json()]
        assert repo_id in repo_ids

        # 3. Fetch snapshots list (simulates Snapshot view in selector)
        snaps_resp = app_client.get(f"/api/v1/repositories/{repo_id}/snapshots")
        assert snaps_resp.status_code == 200
        snap_ids = [s["snapshot_id"] for s in snaps_resp.json()]
        assert snap_id in snap_ids

        # 4. Fetch snapshot metrics (simulates Overview metrics counters)
        metrics_resp = app_client.get(f"/api/v1/snapshots/{snap_id}/metrics")
        assert metrics_resp.status_code == 200
        metrics = metrics_resp.json()
        assert metrics["total_nodes"] > 0
        assert metrics["total_relationships"] > 0

        # 5. Fetch snapshot graph (simulates Knowledge Graph canvas rendering)
        graph_resp = app_client.get(f"/api/v1/snapshots/{snap_id}/graph?limit=100")
        assert graph_resp.status_code == 200
        graph = graph_resp.json()
        assert graph["snapshot_id"] == snap_id
        assert len(graph["nodes"]) > 0
        assert len(graph["edges"]) > 0

        # Validate node attributes expected by canvas renderer
        first_node = graph["nodes"][0]
        assert "id" in first_node
        assert "name" in first_node
        assert "type" in first_node

        # Validate edge attributes
        first_edge = graph["edges"][0]
        assert "source_id" in first_edge
        assert "target_id" in first_edge
        assert "type" in first_edge

        # 6. Fetch entity details & dependencies (simulates Node Inspector panel)
        auth_svc_nodes = [n for n in graph["nodes"] if "AuthService" in n["name"]]
        assert len(auth_svc_nodes) > 0
        auth_node_id = auth_svc_nodes[0]["id"]

        entity_resp = app_client.get(f"/api/v1/entities/{auth_node_id}")
        assert entity_resp.status_code == 200
        entity_data = entity_resp.json()
        assert entity_data["id"] == auth_node_id
        assert entity_data["name"] == "AuthService"

        deps_resp = app_client.get(f"/api/v1/entities/{auth_node_id}/dependencies")
        assert deps_resp.status_code == 200
        deps_data = deps_resp.json()
        assert "entities" in deps_data
        assert "edges" in deps_data

        # 7. Cycle detection (simulates Cycle check button)
        cycle_resp = app_client.get(f"/api/v1/traversal/cycles?snapshot_id={snap_id}")
        assert cycle_resp.status_code == 200
        cycle_data = cycle_resp.json()
        assert "has_cycles" in cycle_data
        assert "cycles" in cycle_data

        # 8. Fetch source code slice (simulates Entity Inspector Code tab)
        source_resp = app_client.get(f"/api/v1/snapshots/{snap_id}/source?entity_id={auth_node_id}&context_lines=5")
        assert source_resp.status_code == 200
        source_data = source_resp.json()
        assert source_data["snapshot_id"] == snap_id
        assert source_data["entity_id"] == auth_node_id
        assert source_data["file_path"] == "service/auth.py"
        assert "class AuthService:" in source_data["content"]
        assert len(source_data["lines"]) > 0
        assert any(l["is_target"] for l in source_data["lines"])

        # 9. Evidence retrieval (simulates Evidence Explorer workflow)
        evidence_resp = app_client.post(
            "/api/v1/evidence/retrieve",
            json={
                "target_entity_id": auth_node_id,
                "snapshot_id": snap_id,
                "max_depth": 3,
                "max_evidence_items": 50,
                "include_heuristic": False,
                "include_source_excerpts": True,
            },
        )
        assert evidence_resp.status_code == 200
        bundle = evidence_resp.json()
        assert bundle["target_entity_id"] == auth_node_id
        assert bundle["snapshot_id"] == snap_id
        assert bundle["target_entity"]["name"] == "AuthService"
        assert "items" in bundle
        assert "statistics" in bundle
        assert "requirements" in bundle
        assert "dependency_relationships" in bundle
        assert "impact_summary" in bundle
        assert "tests" in bundle
        assert "source_excerpts" in bundle
        assert bundle["is_truncated"] is False
        assert bundle["include_heuristic"] is False

        # Verify target source excerpt is present
        assert len(bundle["source_excerpts"]) > 0
        target_excerpt = bundle["source_excerpts"][0]
        assert "class AuthService:" in target_excerpt["content"]
        assert len(target_excerpt["source_hash"]) == 64

        # Verify non-existent entity returns 404
        missing_resp = app_client.post(
            "/api/v1/evidence/retrieve",
            json={
                "target_entity_id": f"class:{snap_id}:service/ghost.py:Missing",
                "snapshot_id": snap_id,
            },
        )
        assert missing_resp.status_code == 404


class TestWorkspaceStateServing:
    """Verifies that static assets correctly implement and serve all 6 workspace states and disclaimers."""

    def test_workspace_states_in_styles_css(self, app_client: TestClient):
        response = app_client.get("/styles.css")
        assert response.status_code == 200
        css = response.text
        # Verify classes for all 6 discrete workspace states
        assert ".live-status" in css
        assert ".connected-status" in css
        assert ".ingesting-status" in css
        assert ".failed-status" in css
        assert ".degraded-status" in css
        assert ".offline-status" in css

    def test_workspace_states_in_app_js(self, app_client: TestClient):
        response = app_client.get("/app.js")
        assert response.status_code == 200
        js = response.text
        # Verify state machine logic handles all 6 states
        assert "function updateWorkspaceStatus" in js
        assert 'case "live":' in js
        assert 'case "connected_no_snapshot":' in js
        assert 'case "ingesting":' in js
        assert 'case "ingestion_failed":' in js
        assert 'case "degraded":' in js
        assert 'case "offline":' in js

        # Verify demo metrics disclaimer prevents sample data from claiming real intelligence
        assert "Sample entities" in js
        assert "Illustrative demo nodes" in js
        assert "Sample relationships" in js
        assert "Illustrative demo links" in js

    def test_initial_index_html_disclaimer(self, app_client: TestClient):
        response = app_client.get("/")
        assert response.status_code == 200
        html = response.text
        # Verify initial placeholder is "Sample Project" and "Illustrative Preview" (never spring-boot)
        assert "Sample Project" in html
        assert "Illustrative Preview" in html
        assert "spring-boot" not in html
