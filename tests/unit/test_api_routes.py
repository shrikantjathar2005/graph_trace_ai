"""
Unit tests for GraphTrace AI FastAPI application and REST endpoints.

Tests all route behaviors, schemas, query parameters, dependency overrides,
and centralized exception handling without requiring live Neo4j database.
"""

from io import BytesIO
import zipfile
from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.api.dependencies import (
    get_driver_factory,
    get_graph_reader,
    get_traversal_service,
    get_pipeline_service,
    get_source_store,
    get_impact_analyzer,
    get_traceability_service,
    get_test_intelligence_service,
    get_evidence_retriever,
)
from src.evidence.models import (
    CodeEntityEvidence,
    EvidenceBundle,
    EvidenceSnapshotNotCompletedError,
    EvidenceStatistics,
    EvidenceTargetNotFoundError,
    EvidenceValidationError,
)
from src.requirements.traceability_service import (
    DuplicateMappingError,
    RequirementConflictError,
)
from src.requirements.models import (
    EntityTraceabilityItem,
    MappingMethod,
    MappingStatus,
    RequirementArtifact,
    RequirementMapping,
    RequirementPriority,
    RequirementTraceabilityItem,
    RequirementType,
    TraceabilityCoverage,
)
from src.testing.models import (
    ForwardTestTraceabilityItem,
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
from src.testing.test_intelligence_service import (
    CodeEntityNotFoundError,
    CrossRepositoryMappingError,
    CrossSnapshotMappingError,
    DuplicateTestMappingError,
    HeuristicPromotionError,
    TestMappingNotFoundError,
    TestNotFoundError,
    VerificationAttributionError,
)
from src.services.source_store import SourceSliceResult, SourceLineItem
from src.graph.models import (
    CallerNode,
    DependencyEdge,
    EntityGraphNode,
    EvidenceRelationship,
    GraphEdgeItem,
    GraphMetrics,
    GraphSnapshotInfo,
    RepositoryInfo,
    SnapshotGraphData,
    SnapshotStatus,
)
from src.services.pipeline_service import PipelineExecutionResult
from src.traversal.models import (
    ClassHierarchyNode,
    ClassHierarchyResult,
    CycleDetectionResult,
    DependencyCycle,
    DependencyGraphResult,
    EntityPath,
    PathResult,
    TraversalDirection,
    TraversedEdge,
    TraversedEntity,
)
from src.integrations.neo4j.driver import GraphConnectionError
from src.integrations.neo4j.repository import GraphQueryError
from src.infrastructure.security import PathSecurityError
from src.services.zip_extractor import ZipExtractionError
from src.services.source_store import (
    SourceIntegrityError,
    SourceLineItem,
    SourceNotFoundError,
    SourcePathSecurityError,
    SourceSliceResult,
)
from src.impact.models import (
    ImpactAnalysisResult,
    ImpactCategory,
    ImpactEvidence,
    ImpactedEntity,
)
from src.impact.impact_analyzer import EntityNotFoundError


@pytest.fixture
def mock_driver_factory():
    factory = MagicMock()
    factory.config.database = "neo4j"
    factory.config.sanitized_uri = "bolt://localhost:7687"
    factory.verify_connectivity.return_value = True
    server_info = MagicMock()
    server_info.agent = "Neo4j/2026.10.2"
    factory.driver.get_server_info.return_value = server_info
    return factory


@pytest.fixture
def mock_reader():
    return MagicMock()


@pytest.fixture
def mock_traversal():
    return MagicMock()


@pytest.fixture
def mock_pipeline():
    return MagicMock()


@pytest.fixture
def mock_source_store():
    store = MagicMock()
    store.has_snapshot.return_value = True
    return store


@pytest.fixture
def mock_impact_analyzer():
    return MagicMock()


@pytest.fixture
def mock_traceability():
    return MagicMock()


@pytest.fixture
def mock_test_service():
    return MagicMock()


@pytest.fixture
def mock_evidence_retriever():
    return MagicMock()


@pytest.fixture
def client(
    mock_driver_factory,
    mock_reader,
    mock_traversal,
    mock_pipeline,
    mock_source_store,
    mock_impact_analyzer,
    mock_traceability,
    mock_test_service,
    mock_evidence_retriever,
):
    """
    TestClient with mocked application dependencies.
    """
    app.dependency_overrides[get_driver_factory] = lambda: mock_driver_factory
    app.dependency_overrides[get_graph_reader] = lambda: mock_reader
    app.dependency_overrides[get_traversal_service] = lambda: mock_traversal
    app.dependency_overrides[get_pipeline_service] = lambda: mock_pipeline
    app.dependency_overrides[get_source_store] = lambda: mock_source_store
    app.dependency_overrides[get_impact_analyzer] = lambda: mock_impact_analyzer
    app.dependency_overrides[get_traceability_service] = lambda: mock_traceability
    app.dependency_overrides[get_test_intelligence_service] = lambda: mock_test_service
    app.dependency_overrides[get_evidence_retriever] = lambda: mock_evidence_retriever

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


# ==================== Health Endpoint Tests ====================


def test_health_endpoint_healthy(client, mock_driver_factory):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["neo4j_connected"] is True
    assert data["neo4j_version"] == "Neo4j/2026.10.2"
    assert data["database"] == "neo4j"
    assert "timestamp" in data


def test_health_endpoint_degraded(client, mock_driver_factory):
    mock_driver_factory.verify_connectivity.side_effect = Exception("Connection refused")
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "degraded"
    assert data["neo4j_connected"] is False
    assert data["neo4j_version"] is None


# ==================== Repositories Endpoints Tests ====================


def test_get_ingestion_configuration(client):
    response = client.get("/api/v1/repositories/config")
    assert response.status_code == 200
    data = response.json()
    assert data["max_archive_size_bytes"] == 100 * 1024 * 1024
    assert data["max_archive_size_mb"] == 100.0
    assert data["max_extracted_size_bytes"] == 250 * 1024 * 1024
    assert data["max_archive_entries"] == 100000
    assert data["max_accepted_files"] == 5000
    assert data["max_compression_ratio"] == 100.0
    assert ".git" in data["ignored_directories"]
    assert "node_modules" in data["ignored_directories"]


def test_list_repositories(client, mock_reader):
    mock_reader.list_repositories.return_value = [
        RepositoryInfo(
            repository_id="repo:service_a",
            name="service_a",
            created_at="2026-11-09T10:00:00Z",
            snapshot_count=2,
        )
    ]
    response = client.get("/api/v1/repositories")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["repository_id"] == "repo:service_a"
    assert data[0]["name"] == "service_a"
    assert data[0]["snapshot_count"] == 2


def test_list_snapshots_for_repository(client, mock_reader):
    mock_reader.list_snapshots.return_value = [
        GraphSnapshotInfo(
            snapshot_id="snap_123",
            repository_id="repo:service_a",
            repository_name="service_a",
            content_hash="abc123hash",
            status=SnapshotStatus.COMPLETED,
            created_at="2026-11-09T10:05:00Z",
            node_count=45,
            relationship_count=60,
        )
    ]
    response = client.get("/api/v1/repositories/repo:service_a/snapshots")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["snapshot_id"] == "snap_123"
    assert data[0]["node_count"] == 45


def test_upload_repository_success(client, mock_pipeline):
    mock_pipeline.process_zip_archive.return_value = PipelineExecutionResult(
        status="completed",
        repository_id="repo:demo_repo",
        snapshot_id="snap_upload_01",
        repository_name="demo_repo",
        content_hash="hash999",
        total_files_scanned=5,
        total_nodes_created=12,
        total_relationships_created=8,
        duration_ms=45.2,
    )

    zip_bytes = BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("module.py", "def hello(): pass")
    zip_bytes.seek(0)

    response = client.post(
        "/api/v1/repositories/upload",
        files={"file": ("demo_repo.zip", zip_bytes, "application/zip")},
        data={"repository_name": "demo_repo"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "completed"
    assert data["repository_id"] == "repo:demo_repo"
    assert data["nodes_created"] == 12


def test_upload_repository_non_zip_rejected(client):
    response = client.post(
        "/api/v1/repositories/upload",
        files={"file": ("script.py", b"print(1)", "text/plain")},
    )
    assert response.status_code == 400
    data = response.json()
    assert "Invalid file format" in data["detail"]


def test_upload_repository_pipeline_failure(client, mock_pipeline):
    mock_pipeline.process_zip_archive.return_value = PipelineExecutionResult(
        status="failed",
        repository_id="repo:fail",
        snapshot_id="snap_fail",
        repository_name="fail",
        content_hash="",
        total_files_scanned=0,
        total_nodes_created=0,
        total_relationships_created=0,
        duration_ms=10.0,
        error_message="Syntax tree corrupt",
    )

    zip_bytes = BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("file.py", "invalid")
    zip_bytes.seek(0)

    response = client.post(
        "/api/v1/repositories/upload",
        files={"file": ("fail.zip", zip_bytes, "application/zip")},
    )
    assert response.status_code == 500
    data = response.json()
    assert "Syntax tree corrupt" in data["detail"]


# ==================== Snapshots Endpoints Tests ====================


def test_get_snapshot_metrics(client, mock_reader):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap_abc",
        repository_id="repo:sample",
        repository_name="sample",
        content_hash="h1",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T00:00:00Z",
    )
    mock_reader.count_nodes_and_relationships.return_value = GraphMetrics(
        snapshot_id="snap_abc",
        node_counts={"Function": 10, "Class": 2},
        relationship_counts={"CALLS": 5},
        total_nodes=12,
        total_relationships=5,
    )

    response = client.get("/api/v1/snapshots/snap_abc/metrics")
    assert response.status_code == 200
    data = response.json()
    assert data["snapshot_id"] == "snap_abc"
    assert data["total_nodes"] == 12
    assert data["node_counts"]["Function"] == 10


def test_get_snapshot_metrics_not_found(client, mock_reader):
    mock_reader.get_snapshot.return_value = None
    response = client.get("/api/v1/snapshots/snap_nonexistent/metrics")
    assert response.status_code == 404


def test_get_snapshot_entities_search_and_paginate(client, mock_reader):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap_abc",
        repository_id="repo:sample",
        repository_name="sample",
        content_hash="h1",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T00:00:00Z",
    )
    mock_reader.search_entities.return_value = (
        [
            EntityGraphNode(
                id="func:snap_abc:core.py:calculate",
                label="Function",
                name="calculate",
                qualified_name="core.calculate",
                file_path="core.py",
                start_line=10,
                end_line=25,
                symbol_key="func:core.py:calculate",
                snapshot_id="snap_abc",
            )
        ],
        1,
    )

    response = client.get("/api/v1/snapshots/snap_abc/entities?query=calc&skip=0&limit=10")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["name"] == "calculate"


def test_get_snapshot_graph_success(client, mock_reader):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap_graph_1",
        repository_id="repo:sample",
        repository_name="sample",
        content_hash="h1",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T00:00:00Z",
    )
    mock_reader.get_snapshot_graph.return_value = SnapshotGraphData(
        snapshot_id="snap_graph_1",
        nodes=[
            EntityGraphNode(
                id="func:snap_graph_1:a.py:hello",
                label="Function",
                name="hello",
                snapshot_id="snap_graph_1",
            ),
            EntityGraphNode(
                id="func:snap_graph_1:a.py:world",
                label="Function",
                name="world",
                snapshot_id="snap_graph_1",
            ),
        ],
        edges=[
            GraphEdgeItem(
                id="rel:1",
                source_id="func:snap_graph_1:a.py:hello",
                target_id="func:snap_graph_1:a.py:world",
                type="CALLS",
                relationship_nature="deterministic",
                confidence=1.0,
            ),
        ],
        total_nodes=2,
        total_edges=1,
    )

    response = client.get("/api/v1/snapshots/snap_graph_1/graph?node_limit=100&edge_limit=200")
    assert response.status_code == 200
    data = response.json()
    assert data["snapshot_id"] == "snap_graph_1"
    assert data["total_nodes"] == 2
    assert data["total_edges"] == 1
    assert len(data["nodes"]) == 2
    assert len(data["edges"]) == 1
    assert data["edges"][0]["type"] == "CALLS"


def test_get_snapshot_graph_not_found(client, mock_reader):
    mock_reader.get_snapshot.return_value = None
    response = client.get("/api/v1/snapshots/snap_missing/graph")
    assert response.status_code == 404


def test_get_snapshot_source_success(client, mock_reader, mock_source_store):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap_123",
        repository_id="repo:demo",
        repository_name="demo",
        content_hash="hash123",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T10:00:00Z",
        node_count=5,
        relationship_count=4,
    )
    mock_reader.get_entity.return_value = EntityGraphNode(
        id="func:snap_123:calc.py:add",
        label="Function",
        name="add",
        qualified_name="calc.add",
        file_path="calc.py",
        start_line=10,
        end_line=15,
        docstring="Adds two numbers",
    )
    mock_source_store.has_snapshot.return_value = True
    mock_source_store.get_source_slice.return_value = SourceSliceResult(
        snapshot_id="snap_123",
        file_path="calc.py",
        start_line=8,
        end_line=17,
        target_start_line=10,
        target_end_line=15,
        total_file_lines=25,
        content="def add(a, b):\n    return a + b",
        lines=[
            SourceLineItem(line_number=8, content="# Header", is_target=False),
            SourceLineItem(line_number=9, content="", is_target=False),
            SourceLineItem(line_number=10, content="def add(a, b):", is_target=True),
            SourceLineItem(line_number=11, content="    return a + b", is_target=True),
        ],
        source_hash="sha256_mock_hash",
        encoding="utf-8",
    )

    response = client.get("/api/v1/snapshots/snap_123/source?entity_id=func:snap_123:calc.py:add&context_lines=2")
    assert response.status_code == 200
    data = response.json()
    assert data["snapshot_id"] == "snap_123"
    assert data["entity_id"] == "func:snap_123:calc.py:add"
    assert data["file_path"] == "calc.py"
    assert data["slice_start_line"] == 8
    assert data["slice_end_line"] == 17
    assert data["target_start_line"] == 10
    assert data["target_end_line"] == 15
    assert data["total_lines"] == 25
    assert len(data["lines"]) == 4
    assert data["lines"][2]["is_target"] is True
    assert data["sha256_hash"] == "sha256_mock_hash"
    assert data["encoding"] == "utf-8"


def test_get_snapshot_source_snapshot_not_found(client, mock_reader):
    mock_reader.get_snapshot.return_value = None
    response = client.get("/api/v1/snapshots/snap_nonexistent/source?entity_id=func:1")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_get_snapshot_source_entity_not_found(client, mock_reader):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap_123",
        repository_id="repo:demo",
        repository_name="demo",
        content_hash="hash123",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T10:00:00Z",
        node_count=5,
        relationship_count=4,
    )
    mock_reader.get_entity.return_value = None
    response = client.get("/api/v1/snapshots/snap_123/source?entity_id=missing_entity")
    assert response.status_code == 404
    assert "entity 'missing_entity' not found in snapshot" in response.json()["detail"].lower()


def test_get_snapshot_source_path_security_error(client, mock_reader, mock_source_store):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap_123",
        repository_id="repo:demo",
        repository_name="demo",
        content_hash="hash123",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T10:00:00Z",
        node_count=5,
        relationship_count=4,
    )
    mock_reader.get_entity.return_value = EntityGraphNode(
        id="func:snap_123:evil.py:hack",
        label="Function",
        name="hack",
        qualified_name="evil.hack",
        file_path="../../etc/passwd",
        start_line=1,
        end_line=5,
    )
    mock_source_store.get_source_slice.side_effect = SourcePathSecurityError("Path traversal rejected")

    response = client.get("/api/v1/snapshots/snap_123/source?entity_id=func:snap_123:evil.py:hack")
    assert response.status_code == 400
    assert "Path traversal rejected" in response.json()["detail"]


def test_get_snapshot_source_integrity_error(client, mock_reader, mock_source_store):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap_123",
        repository_id="repo:demo",
        repository_name="demo",
        content_hash="hash123",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T10:00:00Z",
        node_count=5,
        relationship_count=4,
    )
    mock_reader.get_entity.return_value = EntityGraphNode(
        id="func:snap_123:tampered.py:run",
        label="Function",
        name="run",
        qualified_name="tampered.run",
        file_path="tampered.py",
        start_line=1,
        end_line=5,
    )
    mock_source_store.get_source_slice.side_effect = SourceIntegrityError("Integrity check failed")

    response = client.get("/api/v1/snapshots/snap_123/source?entity_id=func:snap_123:tampered.py:run")
    assert response.status_code == 409
    assert "Integrity check failed" in response.json()["detail"]


# ==================== Entity Details & Traversal Endpoints Tests ====================


def test_get_entity_detail_success(client, mock_reader):
    mock_reader.get_entity.return_value = EntityGraphNode(
        id="func:snap1:foo.py:bar",
        label="Function",
        name="bar",
        qualified_name="foo.bar",
        file_path="foo.py",
        start_line=5,
        end_line=10,
        symbol_key="func:foo.py:bar",
        snapshot_id="snap1",
    )
    response = client.get("/api/v1/entities/func:snap1:foo.py:bar")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "func:snap1:foo.py:bar"
    assert data["type"] == "Function"


def test_get_entity_detail_not_found(client, mock_reader):
    mock_reader.get_entity.return_value = None
    response = client.get("/api/v1/entities/func:missing")
    assert response.status_code == 404


def test_get_entity_callers(client, mock_reader):
    mock_reader.get_entity.return_value = EntityGraphNode(
        id="func:snap1:a.py:target",
        label="Function",
        name="target",
        snapshot_id="snap1",
    )
    mock_reader.find_incoming_callers.return_value = [
        CallerNode(
            caller_id="func:snap1:a.py:caller_fn",
            caller_name="caller_fn",
            caller_type="Function",
            caller_file="a.py",
            caller_start_line=1,
            call_site_line=2,
            relationship_id="rel_c1",
            confidence=1.0,
        )
    ]
    response = client.get("/api/v1/entities/func:snap1:a.py:target/callers")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["caller_name"] == "caller_fn"
    assert data[0]["confidence"] == 1.0


def test_get_entity_callees(client, mock_reader):
    mock_reader.get_entity.return_value = EntityGraphNode(
        id="func:snap1:a.py:main",
        label="Function",
        name="main",
        snapshot_id="snap1",
    )
    mock_reader.find_outgoing_dependencies.return_value = [
        DependencyEdge(
            target_id="func:snap1:a.py:helper",
            target_name="helper",
            target_type="Function",
            relationship_type="CALLS",
            target_file="a.py",
            target_start_line=10,
            relationship_id="rel_callee_1",
        )
    ]
    response = client.get("/api/v1/entities/func:snap1:a.py:main/callees")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["target_name"] == "helper"
    assert data[0]["relationship_type"] == "CALLS"


def test_get_entity_dependencies(client, mock_reader, mock_traversal):
    mock_reader.get_entity.return_value = EntityGraphNode(
        id="func:snap1:a.py:main",
        label="Function",
        name="main",
        snapshot_id="snap1",
    )
    mock_traversal.traverse.return_value = DependencyGraphResult(
        root_entity_id="func:snap1:a.py:main",
        snapshot_id="snap1",
        direction=TraversalDirection.OUTGOING,
        max_depth_reached=2,
        total_entities=3,
        total_edges=2,
        entities=(
            TraversedEntity(id="func:snap1:a.py:main", label="Function", name="main", depth=0),
            TraversedEntity(id="func:snap1:a.py:helper", label="Function", name="helper", depth=1),
        ),
        edges=(
            TraversedEdge(
                source_id="func:snap1:a.py:main",
                target_id="func:snap1:a.py:helper",
                relationship_type="CALLS",
                relationship_id="rel_edge_1",
                depth=1,
                evidence=EvidenceRelationship(
                    relationship_id="rel_edge_1",
                    source_entity_id="func:snap1:a.py:main",
                    target_entity_id="func:snap1:a.py:helper",
                    relationship_type="CALLS",
                    source_file="a.py",
                    start_line=2,
                    end_line=2,
                    extraction_method="tree_sitter_ast",
                    resolution_status="resolved",
                    relationship_nature="deterministic",
                    confidence=1.0,
                    snapshot_id="snap1",
                ),
            ),
        ),
    )
    response = client.get("/api/v1/entities/func:snap1:a.py:main/dependencies?max_depth=2")
    assert response.status_code == 200
    data = response.json()
    assert data["root_entity_id"] == "func:snap1:a.py:main"
    assert data["total_entities"] == 3
    assert len(data["edges"]) == 1


def test_get_class_hierarchy(client, mock_reader, mock_traversal):
    mock_reader.get_entity.return_value = EntityGraphNode(
        id="class:snap1:models.py:Child",
        label="Class",
        name="Child",
        snapshot_id="snap1",
    )
    mock_traversal.get_class_hierarchy.return_value = ClassHierarchyResult(
        class_id="class:snap1:models.py:Child",
        class_name="Child",
        snapshot_id="snap1",
        direct_parents=(
            ClassHierarchyNode(class_id="class:snap1:models.py:Parent", class_name="Parent", distance=1),
        ),
        ancestors=(
            ClassHierarchyNode(class_id="class:snap1:models.py:Parent", class_name="Parent", distance=1),
        ),
        direct_children=(),
        descendants=(),
        edges=(
            TraversedEdge(
                source_id="class:snap1:models.py:Child",
                target_id="class:snap1:models.py:Parent",
                relationship_type="EXTENDS",
                relationship_id="rel_ext_1",
                depth=1,
                evidence=EvidenceRelationship(
                    relationship_id="rel_ext_1",
                    source_entity_id="class:snap1:models.py:Child",
                    target_entity_id="class:snap1:models.py:Parent",
                    relationship_type="EXTENDS",
                    source_file="models.py",
                    start_line=5,
                    end_line=5,
                    extraction_method="tree_sitter_ast",
                    resolution_status="resolved",
                    relationship_nature="deterministic",
                    confidence=1.0,
                    snapshot_id="snap1",
                ),
            ),
        ),
    )
    response = client.get("/api/v1/entities/class:snap1:models.py:Child/hierarchy")
    assert response.status_code == 200
    data = response.json()
    assert data["class_name"] == "Child"
    assert len(data["direct_parents"]) == 1
    assert data["direct_parents"][0]["class_name"] == "Parent"


# ==================== Deterministic Change Impact Analysis Endpoints ====================


def test_get_entity_impact_success(client, mock_reader, mock_impact_analyzer):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap1",
        repository_id="repo1",
        repository_name="test_repo",
        content_hash="abc",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T12:00:00Z",
    )
    mock_impact_analyzer.analyze_impact.return_value = ImpactAnalysisResult(
        target_entity_id="func:snap1:auth.py:verify_token",
        target_name="verify_token",
        target_type="Function",
        target_file_path="auth.py",
        target_start_line=10,
        target_end_line=25,
        snapshot_id="snap1",
        max_depth_requested=3,
        max_depth_reached=2,
        total_impacted=2,
        direct_impact_count=1,
        transitive_impact_count=1,
        heuristic_impact_count=0,
        direct_entities=(
            ImpactedEntity(
                entity_id="func:snap1:routes.py:login",
                name="login",
                type="Function",
                depth=1,
                category=ImpactCategory.DIRECT,
                traversed_relationship_types=("CALLS",),
                representative_path=("func:snap1:routes.py:login", "func:snap1:auth.py:verify_token"),
                evidence=(
                    ImpactEvidence(
                        relationship_id="rel_1",
                        relationship_type="CALLS",
                        source_entity_id="func:snap1:routes.py:login",
                        target_entity_id="func:snap1:auth.py:verify_token",
                        source_file="routes.py",
                        start_line=40,
                        end_line=40,
                        confidence=1.0,
                        snapshot_id="snap1",
                    ),
                ),
            ),
        ),
        transitive_entities=(
            ImpactedEntity(
                entity_id="func:snap1:app.py:main",
                name="main",
                type="Function",
                depth=2,
                category=ImpactCategory.TRANSITIVE,
                traversed_relationship_types=("CALLS",),
                representative_path=("func:snap1:app.py:main", "func:snap1:routes.py:login", "func:snap1:auth.py:verify_token"),
                evidence=(
                    ImpactEvidence(
                        relationship_id="rel_2",
                        relationship_type="CALLS",
                        source_entity_id="func:snap1:app.py:main",
                        target_entity_id="func:snap1:routes.py:login",
                        source_file="app.py",
                        start_line=12,
                        end_line=12,
                        confidence=1.0,
                        snapshot_id="snap1",
                    ),
                ),
            ),
        ),
        all_entities=(
            ImpactedEntity(
                entity_id="func:snap1:routes.py:login",
                name="login",
                type="Function",
                depth=1,
                category=ImpactCategory.DIRECT,
            ),
            ImpactedEntity(
                entity_id="func:snap1:app.py:main",
                name="main",
                type="Function",
                depth=2,
                category=ImpactCategory.TRANSITIVE,
            ),
        ),
        edges=(
            ImpactEvidence(
                relationship_id="rel_1",
                relationship_type="CALLS",
                source_entity_id="func:snap1:routes.py:login",
                target_entity_id="func:snap1:auth.py:verify_token",
                source_file="routes.py",
                start_line=40,
                end_line=40,
                confidence=1.0,
                snapshot_id="snap1",
            ),
        ),
    )

    response = client.get(
        "/api/v1/entities/func:snap1:auth.py:verify_token/impact?snapshot_id=snap1&max_depth=3"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["target_name"] == "verify_token"
    assert data["total_impacted"] == 2
    assert data["direct_impact_count"] == 1
    assert data["transitive_impact_count"] == 1
    assert len(data["direct_entities"]) == 1
    assert data["direct_entities"][0]["name"] == "login"
    assert data["direct_entities"][0]["depth"] == 1
    assert len(data["transitive_entities"]) == 1
    assert data["transitive_entities"][0]["name"] == "main"
    assert data["transitive_entities"][0]["depth"] == 2


def test_get_entity_impact_infer_snapshot(client, mock_reader, mock_impact_analyzer):
    mock_reader.get_entity.return_value = EntityGraphNode(
        id="func:snap1:auth.py:verify_token",
        label="Function",
        name="verify_token",
        snapshot_id="snap1",
    )
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap1",
        repository_id="repo1",
        repository_name="test_repo",
        content_hash="abc",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T12:00:00Z",
    )
    mock_impact_analyzer.analyze_impact.return_value = ImpactAnalysisResult(
        target_entity_id="func:snap1:auth.py:verify_token",
        target_name="verify_token",
        target_type="Function",
        snapshot_id="snap1",
        max_depth_requested=3,
        total_impacted=0,
    )

    response = client.get("/api/v1/entities/func:snap1:auth.py:verify_token/impact")
    assert response.status_code == 200
    assert response.json()["snapshot_id"] == "snap1"


def test_get_entity_impact_entity_not_found(client, mock_reader, mock_impact_analyzer):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap1",
        repository_id="repo1",
        repository_name="test_repo",
        content_hash="abc",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T12:00:00Z",
    )
    mock_impact_analyzer.analyze_impact.side_effect = EntityNotFoundError("Target entity not found")

    response = client.get("/api/v1/entities/func:snap1:missing/impact?snapshot_id=snap1")
    assert response.status_code == 404
    assert "Target entity not found" in response.json()["detail"]


def test_get_entity_impact_snapshot_not_completed(client, mock_reader):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap1",
        repository_id="repo1",
        repository_name="test_repo",
        content_hash="abc",
        status=SnapshotStatus.STAGING,
        created_at="2026-11-09T12:00:00Z",
    )

    response = client.get("/api/v1/entities/func:snap1:f/impact?snapshot_id=snap1")
    assert response.status_code == 400
    assert "requires a completed snapshot" in response.json()["detail"]


def test_get_entity_impact_invalid_depth(client):
    # Depth must be between 1 and 10
    response = client.get("/api/v1/entities/func:snap1:f/impact?snapshot_id=snap1&max_depth=0")
    assert response.status_code == 422
    response2 = client.get("/api/v1/entities/func:snap1:f/impact?snapshot_id=snap1&max_depth=15")
    assert response2.status_code == 422


def test_get_entity_impact_invalid_relationship_type(client, mock_reader, mock_impact_analyzer):
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap1",
        repository_id="repo1",
        repository_name="test_repo",
        content_hash="abc",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T12:00:00Z",
    )
    mock_impact_analyzer.analyze_impact.side_effect = ValueError("Unsupported impact relationship type 'CONTAINS'")

    response = client.get(
        "/api/v1/entities/func:snap1:f/impact?snapshot_id=snap1&relationship_types=CONTAINS"
    )
    assert response.status_code == 400
    assert "Unsupported impact relationship type" in response.json()["detail"]


def test_get_entity_impact_path_like_id_and_intermediate_entities(client, mock_reader, mock_impact_analyzer):
    """Verifies that entity IDs containing nested forward slashes route correctly and return intermediate entities."""
    nested_id = "func:snap1:src/core/utils/helper.py:FormatHandler.process"
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap1",
        repository_id="repo1",
        repository_name="test_repo",
        content_hash="abc",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T12:00:00Z",
    )
    mock_impact_analyzer.analyze_impact.return_value = ImpactAnalysisResult(
        target_entity_id=nested_id,
        target_name="process",
        target_type="Method",
        snapshot_id="snap1",
        max_depth_requested=3,
        total_impacted=1,
        direct_impact_count=0,
        transitive_impact_count=1,
        transitive_entities=(
            ImpactedEntity(
                entity_id="func:snap1:src/main.py:run",
                name="run",
                type="Function",
                depth=2,
                category=ImpactCategory.TRANSITIVE,
                representative_path=(
                    "func:snap1:src/main.py:run",
                    "func:snap1:src/intermediate.py:step",
                    nested_id,
                ),
                intermediate_entities=("func:snap1:src/intermediate.py:step",),
            ),
        ),
        all_entities=(
            ImpactedEntity(
                entity_id="func:snap1:src/main.py:run",
                name="run",
                type="Function",
                depth=2,
                category=ImpactCategory.TRANSITIVE,
                representative_path=(
                    "func:snap1:src/main.py:run",
                    "func:snap1:src/intermediate.py:step",
                    nested_id,
                ),
                intermediate_entities=("func:snap1:src/intermediate.py:step",),
            ),
        ),
    )

    response = client.get(f"/api/v1/entities/{nested_id}/impact?snapshot_id=snap1")
    assert response.status_code == 200
    data = response.json()
    assert data["target_entity_id"] == nested_id
    assert len(data["transitive_entities"]) == 1
    transitive = data["transitive_entities"][0]
    assert transitive["entity_id"] == "func:snap1:src/main.py:run"
    assert transitive["intermediate_entities"] == ["func:snap1:src/intermediate.py:step"]


def test_get_entity_impact_include_heuristic_param(client, mock_reader, mock_impact_analyzer):
    """Verifies that include_heuristic=true is passed through to analyzer."""
    mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap1",
        repository_id="repo1",
        repository_name="test_repo",
        content_hash="abc",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-09T12:00:00Z",
    )
    mock_impact_analyzer.analyze_impact.return_value = ImpactAnalysisResult(
        target_entity_id="func:snap1:app.py:target",
        target_name="target",
        target_type="Function",
        snapshot_id="snap1",
        max_depth_requested=3,
        total_impacted=0,
    )

    response = client.get(
        "/api/v1/entities/func:snap1:app.py:target/impact?snapshot_id=snap1&include_heuristic=true"
    )
    assert response.status_code == 200
    call_args = mock_impact_analyzer.analyze_impact.call_args
    filter_arg = call_args[1]["filter_opts"]
    assert filter_arg.include_heuristic is True



# ==================== Traversal Routes Tests ====================


def test_traversal_path_finding(client, mock_traversal):
    edge = TraversedEdge(
        source_id="func:snap1:a.py:src",
        target_id="func:snap1:b.py:dst",
        relationship_type="CALLS",
        relationship_id="rel_edge_path",
        depth=1,
        evidence=EvidenceRelationship(
            relationship_id="rel_edge_path",
            source_entity_id="func:snap1:a.py:src",
            target_entity_id="func:snap1:b.py:dst",
            relationship_type="CALLS",
            source_file="a.py",
            start_line=1,
            end_line=1,
            extraction_method="tree_sitter_ast",
            resolution_status="resolved",
            relationship_nature="deterministic",
            confidence=1.0,
            snapshot_id="snap1",
        ),
    )
    mock_traversal.find_paths.return_value = PathResult(
        start_entity_id="func:snap1:a.py:src",
        target_entity_id="func:snap1:b.py:dst",
        snapshot_id="snap1",
        paths=(
            EntityPath(
                start_entity_id="func:snap1:a.py:src",
                target_entity_id="func:snap1:b.py:dst",
                length=1,
                nodes=(
                    TraversedEntity(id="func:snap1:a.py:src", label="Function", name="src", depth=0),
                    TraversedEntity(id="func:snap1:b.py:dst", label="Function", name="dst", depth=1),
                ),
                edges=(edge,),
            ),
        ),
        total_paths_found=1,
        shortest_path_length=1,
    )
    response = client.get(
        "/api/v1/traversal/path?start_entity_id=func:snap1:a.py:src&target_entity_id=func:snap1:b.py:dst&snapshot_id=snap1"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total_paths_found"] == 1
    assert data["shortest_path_length"] == 1


def test_traversal_cycle_detection(client, mock_traversal):
    mock_traversal.detect_cycles.return_value = CycleDetectionResult(
        snapshot_id="snap1",
        relationship_type="CALLS",
        cycles=(
            DependencyCycle(
                cycle_id="cycle_123",
                length=2,
                relationship_type="CALLS",
                entity_ids=("func:snap1:a.py:fn_a", "func:snap1:a.py:fn_b", "func:snap1:a.py:fn_a"),
                edges=(),
            ),
        ),
        total_cycles=1,
        has_cycles=True,
    )
    response = client.get("/api/v1/traversal/cycles?snapshot_id=snap1&relationship_type=CALLS")
    assert response.status_code == 200
    data = response.json()
    assert data["has_cycles"] is True
    assert data["total_cycles"] == 1
    assert len(data["cycles"]) == 1


# ==================== Exception Handlers & Security Tests ====================


def test_exception_handler_value_error(client, mock_traversal):
    mock_traversal.detect_cycles.side_effect = ValueError("Invalid relationship type 'HACK'")
    response = client.get("/api/v1/traversal/cycles?snapshot_id=snap1&relationship_type=HACK")
    assert response.status_code == 400
    data = response.json()
    assert data["code"] == "INVALID_ARGUMENT"
    assert "Invalid relationship type" in data["detail"]


def test_exception_handler_path_security(client, mock_pipeline):
    mock_pipeline.process_zip_archive.side_effect = PathSecurityError("Path traversal escape detected")
    zip_bytes = BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("secrets.py", "dummy")
    zip_bytes.seek(0)

    response = client.post(
        "/api/v1/repositories/upload",
        files={"file": ("repo.zip", zip_bytes, "application/zip")},
    )
    assert response.status_code == 400
    data = response.json()
    assert data["code"] == "PATH_SECURITY_VIOLATION"


def test_exception_handler_zip_extraction(client, mock_pipeline):
    mock_pipeline.process_zip_archive.side_effect = ZipExtractionError("Unsafe symlink detected")
    zip_bytes = BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("dummy.txt", "content")
    zip_bytes.seek(0)

    response = client.post(
        "/api/v1/repositories/upload",
        files={"file": ("repo.zip", zip_bytes, "application/zip")},
    )
    assert response.status_code == 400
    data = response.json()
    assert data["code"] == "ZIP_EXTRACTION_ERROR"


def test_exception_handler_zip_extraction_with_structured_diagnostics(client, mock_pipeline):
    mock_pipeline.process_zip_archive.side_effect = ZipExtractionError(
        message="ZIP contains 5001 files, exceeding limit of 5000.",
        raw_entry_count=13358,
        accepted_file_count=5001,
        max_archive_entries=100000,
        max_accepted_files=5000,
        ignored_by_reason={"ignored directory '.git'": 8357},
        recommendation="Exclude generated or dependency directories.",
    )
    zip_bytes = BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("dummy.txt", "content")
    zip_bytes.seek(0)

    response = client.post(
        "/api/v1/repositories/upload",
        files={"file": ("repo.zip", zip_bytes, "application/zip")},
    )
    assert response.status_code == 400
    data = response.json()
    assert data["code"] == "ZIP_EXTRACTION_ERROR"
    assert data["raw_entry_count"] == 13358
    assert data["accepted_file_count"] == 5001
    assert data["max_archive_entries"] == 100000
    assert data["max_accepted_files"] == 5000
    assert data["ignored_by_reason"] == {"ignored directory '.git'": 8357}
    assert data["recommendation"] == "Exclude generated or dependency directories."


def test_cors_middleware_headers(client):
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["access-control-allow-credentials"] == "true"


# ==================== Milestone 2.5: Requirement Traceability Tests ====================


def test_import_requirements_multipart(client, mock_traceability):
    mock_artifact = RequirementArtifact(
        id="req:repo1:REQ-101",
        requirement_id="REQ-101",
        repository_id="repo1",
        requirement_set_id="set1",
        title="Authentication Token",
        description="Generate JWT tokens.",
        requirement_type=RequirementType.SECURITY,
        priority=RequirementPriority.HIGH,
        document_name="spec.json",
        location=None,
        content_hash="hash123",
        created_at="2026-11-09T00:00:00Z",
    )
    mock_traceability.import_requirements.return_value = ("set1", [mock_artifact])

    file_bytes = b'[{"id": "REQ-101", "title": "Authentication Token", "description": "Generate JWT tokens.", "type": "security", "priority": "high"}]'
    response = client.post(
        "/api/v1/repositories/repo1/requirements/import",
        files={"file": ("spec.json", file_bytes, "application/json")},
    )
    assert response.status_code == 201
    data = response.json()
    assert len(data) == 1
    assert data[0]["requirement_id"] == "REQ-101"
    assert data[0]["requirement_type"] == "security"


def test_import_requirements_json_body(client, mock_traceability):
    mock_artifact = RequirementArtifact(
        id="req:repo1:REQ-102",
        requirement_id="REQ-102",
        repository_id="repo1",
        requirement_set_id="set2",
        title="Rate Limiter",
        description="Limit requests.",
        requirement_type=RequirementType.PERFORMANCE,
        priority=RequirementPriority.MEDIUM,
        document_name="body.json",
        location=None,
        content_hash="hash456",
        created_at="2026-11-09T00:00:00Z",
    )
    mock_traceability.import_requirements.return_value = ("set2", [mock_artifact])

    response = client.post(
        "/api/v1/repositories/repo1/requirements/import",
        json={"content": '[{"id": "REQ-102", "title": "Rate Limiter", "description": "Limit requests."}]', "format": "json"},
    )
    assert response.status_code == 201
    data = response.json()
    assert len(data) == 1
    assert data[0]["requirement_id"] == "REQ-102"


def test_list_repository_requirements(client, mock_traceability):
    mock_artifact = RequirementArtifact(
        id="req:repo1:REQ-101",
        requirement_id="REQ-101",
        repository_id="repo1",
        requirement_set_id="set1",
        title="Authentication Token",
        description="Generate JWT tokens.",
        requirement_type=RequirementType.SECURITY,
        priority=RequirementPriority.HIGH,
        document_name="spec.json",
        location=None,
        content_hash="hash123",
        created_at="2026-11-09T00:00:00Z",
    )
    mock_traceability.list_requirements.return_value = [mock_artifact]

    response = client.get("/api/v1/repositories/repo1/requirements")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["requirement_id"] == "REQ-101"


def test_get_requirement_by_id(client, mock_traceability):
    mock_artifact = RequirementArtifact(
        id="req:repo1:REQ-101",
        requirement_id="REQ-101",
        repository_id="repo1",
        requirement_set_id="set1",
        title="Authentication Token",
        description="Generate JWT tokens.",
        requirement_type=RequirementType.SECURITY,
        priority=RequirementPriority.HIGH,
        document_name="spec.json",
        location=None,
        content_hash="hash123",
        created_at="2026-11-09T00:00:00Z",
    )
    mock_traceability.get_requirement.return_value = mock_artifact

    response = client.get("/api/v1/requirements/REQ-101")
    assert response.status_code == 200
    data = response.json()
    assert data["requirement_id"] == "REQ-101"
    assert data["title"] == "Authentication Token"


def test_get_requirement_not_found(client, mock_traceability):
    mock_traceability.get_requirement.return_value = None

    response = client.get("/api/v1/requirements/REQ-UNKNOWN")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"]


def test_get_forward_traceability(client, mock_traceability):
    mock_artifact = RequirementArtifact(
        id="req:repo1:REQ-101",
        requirement_id="REQ-101",
        repository_id="repo1",
        requirement_set_id="set1",
        title="Authentication Token",
        description="Generate JWT tokens.",
        requirement_type=RequirementType.SECURITY,
        priority=RequirementPriority.HIGH,
        document_name="spec.json",
        location=None,
        content_hash="hash123",
        created_at="2026-11-09T00:00:00Z",
    )
    mock_mapping = RequirementMapping(
        id="map:REQ-101:func1:snap1",
        requirement_id="REQ-101",
        code_entity_id="func1",
        repository_id="repo1",
        snapshot_id="snap1",
        status=MappingStatus.VERIFIED,
        mapping_method=MappingMethod.MANUAL,
        evidence="Manual link",
        created_at="2026-11-09T00:00:00Z",
        verified_at="2026-11-09T00:00:00Z",
        verified_by="lead_dev",
        confidence=1.0,
    )
    trace_item = RequirementTraceabilityItem(
        mapping=mock_mapping,
        entity_id="func1",
        entity_name="generate_token",
        entity_type="Function",
        file_path="src/auth.py",
        start_line=10,
        end_line=25,
    )

    mock_traceability.get_requirement.return_value = mock_artifact
    mock_traceability.get_forward_traceability.return_value = [trace_item]

    response = client.get("/api/v1/requirements/REQ-101/traceability?snapshot_id=snap1")
    assert response.status_code == 200
    data = response.json()
    assert data["requirement"]["requirement_id"] == "REQ-101"
    assert data["total_implementations"] == 1
    assert data["implementations"][0]["entity_name"] == "generate_token"
    assert data["implementations"][0]["mapping"]["status"] == "verified"


def test_create_mapping_endpoint(client, mock_traceability):
    mock_mapping = RequirementMapping(
        id="map:REQ-101:func1:snap1",
        requirement_id="REQ-101",
        code_entity_id="func1",
        repository_id="repo1",
        snapshot_id="snap1",
        status=MappingStatus.PROPOSED,
        mapping_method=MappingMethod.MANUAL,
        evidence="Link notes",
        created_at="2026-11-09T00:00:00Z",
        verified_at=None,
        verified_by=None,
        confidence=1.0,
    )
    mock_traceability.create_mapping.return_value = mock_mapping

    response = client.post(
        "/api/v1/requirements/REQ-101/mappings",
        json={
            "entity_id": "func1",
            "snapshot_id": "snap1",
            "mapping_method": "manual",
            "status": "proposed",
            "confidence": 1.0,
            "evidence": "Link notes",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["id"] == "map:REQ-101:func1:snap1"
    assert data["status"] == "proposed"


def test_update_mapping_status_endpoint(client, mock_traceability):
    mock_mapping = RequirementMapping(
        id="map:REQ-101:func1:snap1",
        requirement_id="REQ-101",
        code_entity_id="func1",
        repository_id="repo1",
        snapshot_id="snap1",
        status=MappingStatus.VERIFIED,
        mapping_method=MappingMethod.MANUAL,
        evidence="Approved by auditor",
        created_at="2026-11-09T00:00:00Z",
        verified_at="2026-11-09T01:00:00Z",
        verified_by="lead_auditor",
        confidence=1.0,
    )
    mock_traceability.update_mapping.return_value = mock_mapping

    response = client.patch(
        "/api/v1/mappings/map:REQ-101:func1:snap1",
        json={
            "status": "verified",
            "verified_by": "lead_auditor",
            "evidence": "Approved by auditor",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "verified"
    assert data["verified_by"] == "lead_auditor"


def test_delete_mapping_endpoint(client, mock_traceability):
    mock_traceability.delete_mapping.return_value = True

    response = client.delete("/api/v1/mappings/map:REQ-101:func1:snap1")
    assert response.status_code == 200
    data = response.json()
    assert data["deleted"] is True
    assert data["mapping_id"] == "map:REQ-101:func1:snap1"


def test_get_entity_requirements_endpoint(client, mock_traceability):
    mock_artifact = RequirementArtifact(
        id="req:repo1:REQ-101",
        requirement_id="REQ-101",
        repository_id="repo1",
        requirement_set_id="set1",
        title="Authentication Token",
        description="Generate JWT tokens.",
        requirement_type=RequirementType.SECURITY,
        priority=RequirementPriority.HIGH,
        document_name="spec.json",
        location=None,
        content_hash="hash123",
        created_at="2026-11-09T00:00:00Z",
    )
    item = EntityTraceabilityItem(
        requirement=mock_artifact,
        mapping_status=MappingStatus.VERIFIED,
        mapping_method=MappingMethod.MANUAL,
        evidence="direct link",
        is_direct=True,
        transitive_distance=0,
        path_via=(),
    )
    mock_traceability.get_reverse_traceability.return_value = [item]

    response = client.get("/api/v1/entities/func:snap1:auth.py:generate/requirements?snapshot_id=snap1")
    assert response.status_code == 200
    data = response.json()
    assert data["total_requirements"] == 1
    assert data["direct_requirements_count"] == 1
    assert data["requirements"][0]["requirement"]["requirement_id"] == "REQ-101"


def test_get_traceability_coverage_endpoint(client, mock_traceability):
    cov = TraceabilityCoverage(
        snapshot_id="snap1",
        repository_id="repo1",
        total_requirements=10,
        verified_mapped_requirements=8,
        proposed_mapped_requirements=1,
        unmapped_requirements=1,
        total_mappings=9,
        verified_mappings=8,
        proposed_mappings=1,
        rejected_mappings=0,
        verified_coverage_percentage=80.0,
    )
    mock_traceability.get_coverage.return_value = cov

    response = client.get("/api/v1/snapshots/snap1/traceability/coverage")
    assert response.status_code == 200
    data = response.json()
    assert data["total_requirements"] == 10
    assert data["verified_mapped_requirements"] == 8
    assert data["verified_coverage_percentage"] == 80.0


def test_import_requirements_conflict_409(client, mock_traceability):
    mock_traceability.import_requirements.side_effect = RequirementConflictError(
        "Requirement already exists with different content."
    )
    response = client.post(
        "/api/v1/repositories/repo1/requirements/import",
        json={"content": '[{"id": "REQ-1", "title": "T", "description": "D"}]'},
    )
    assert response.status_code == 409
    assert "already exists with different content" in response.json()["detail"]


def test_import_requirements_file_too_large_413(client, mock_traceability):
    oversized = "x" * (5 * 1024 * 1024 + 10)
    response = client.post(
        "/api/v1/repositories/repo1/requirements/import",
        json={"content": oversized},
    )
    assert response.status_code == 413
    assert "exceeds maximum allowed size" in response.json()["detail"]


def test_create_mapping_duplicate_409(client, mock_traceability):
    mock_traceability.create_mapping.side_effect = DuplicateMappingError(
        "Implementation mapping already exists."
    )
    response = client.post(
        "/api/v1/requirements/REQ-101/mappings",
        json={
            "entity_id": "func1",
            "snapshot_id": "snap1",
            "mapping_method": "manual",
            "status": "proposed",
        },
    )
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


def test_create_mapping_cross_repo_rejected_400(client, mock_traceability):
    mock_traceability.create_mapping.side_effect = ValueError(
        "Cross-repository mapping rejected: Requirement belongs to repository 'repo1', but snapshot belongs to 'repo2'."
    )
    response = client.post(
        "/api/v1/requirements/REQ-101/mappings",
        json={
            "entity_id": "func1",
            "snapshot_id": "snap_repo2",
            "mapping_method": "manual",
            "status": "proposed",
        },
    )
    assert response.status_code == 400
    assert "Cross-repository mapping rejected" in response.json()["detail"]


def test_update_mapping_missing_attribution_400(client, mock_traceability):
    mock_traceability.update_mapping.side_effect = ValueError(
        "Verification requires a supplied verifier attribution (verified_by)."
    )
    response = client.patch(
        "/api/v1/mappings/map1",
        json={
            "status": "verified",
            "verified_by": "",
        },
    )
    assert response.status_code == 400
    assert "supplied verifier attribution" in response.json()["detail"]


# ==================== Milestone 2.6 Test Intelligence Endpoint Tests ====================

def test_list_snapshot_tests_success(client, mock_reader, mock_test_service):
    mock_reader.get_snapshot.return_value = MagicMock(id="snap1", status="completed")
    test_artifact = TestArtifact(
        id="func:snap1:tests/test_calc.py:test_add",
        test_name="test_add",
        framework=TestFramework.PYTEST,
        file_path="tests/test_calc.py",
        start_line=10,
        end_line=15,
        snapshot_id="snap1",
        discovery_method=TestDiscoveryMethod.AST_PATTERN,
    )
    mock_test_service.list_snapshot_tests.return_value = ([test_artifact], 1)

    response = client.get("/api/v1/snapshots/snap1/tests")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["test_name"] == "test_add"
    assert data[0]["framework"] == "pytest"


def test_list_snapshot_tests_not_found(client, mock_reader):
    mock_reader.get_snapshot.return_value = None
    response = client.get("/api/v1/snapshots/nonexistent/tests")
    assert response.status_code == 404


def test_get_testing_coverage_success(client, mock_reader, mock_test_service):
    mock_reader.get_snapshot.return_value = MagicMock(id="snap1", status="completed")
    mock_test_service.get_coverage_metrics.return_value = TestCoverageMetrics(
        snapshot_id="snap1",
        repository_id="repo1",
        discovered_tests_count=5,
        proposed_mappings_count=3,
        verified_mappings_count=2,
        rejected_mappings_count=0,
        total_eligible_code_entities=10,
        code_entities_with_verified_tests=4,
        code_entities_with_proposed_tests=2,
        unmapped_eligible_code_entities=6,
        total_requirements=2,
        requirements_with_verified_tests=1,
        verified_test_mapping_coverage_percentage=40.0,
    )

    response = client.get("/api/v1/snapshots/snap1/testing/coverage")
    assert response.status_code == 200
    data = response.json()
    assert data["snapshot_id"] == "snap1"
    assert data["verified_test_mapping_coverage_percentage"] == 40.0
    assert "Verified test-mapping coverage" in data["explanation"]


def test_testing_endpoints_reject_incomplete_snapshot_400(client, mock_reader):
    mock_reader.get_snapshot.return_value = MagicMock(id="snap_staging", status="staging")

    resp_cov = client.get("/api/v1/snapshots/snap_staging/testing/coverage")
    assert resp_cov.status_code == 400
    assert "staging" in resp_cov.json()["detail"]

    resp_tests = client.get("/api/v1/snapshots/snap_staging/tests")
    assert resp_tests.status_code == 400

    resp_unmapped = client.get("/api/v1/snapshots/snap_staging/testing/unmapped")
    assert resp_unmapped.status_code == 400

    resp_reqs = client.get("/api/v1/snapshots/snap_staging/testing/requirements")
    assert resp_reqs.status_code == 400


def test_get_unmapped_code_entities_success(client, mock_reader, mock_test_service):
    mock_reader.get_snapshot.return_value = MagicMock(id="snap1", status="completed")
    unmapped_item = UnmappedCodeEntity(
        entity_id="func:snap1:src/calc.py:power",
        name="power",
        type="Function",
        file_path="src/calc.py",
        start_line=45,
        end_line=50,
        has_proposed_mapping=False,
        proposed_test_count=0,
    )
    mock_test_service.get_unmapped_code_entities.return_value = ([unmapped_item], 1)

    response = client.get("/api/v1/snapshots/snap1/testing/unmapped")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["name"] == "power"
    assert data[0]["has_proposed_mapping"] is False


def test_get_requirement_test_traceability_success(client, mock_reader, mock_test_service):
    mock_reader.get_snapshot.return_value = MagicMock(id="snap1", status="completed")
    req_item = RequirementTestTraceabilityItem(
        requirement_id="req1",
        requirement_title="Basic Math",
        requirement_external_id="REQ-001",
        implementing_entity_id="func1",
        implementing_entity_name="add",
        implementing_entity_type="Function",
        implementing_file_path="src/math.py",
        test_entity_id="test1",
        test_name="test_add",
        test_file="tests/test_math.py",
        test_mapping_status="verified",
        has_verified_test=True,
    )
    mock_test_service.get_requirement_test_traceability.return_value = ([req_item], 1)

    response = client.get("/api/v1/snapshots/snap1/testing/requirements")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["requirement_external_id"] == "REQ-001"
    assert data[0]["has_verified_test"] is True


def test_get_entity_tests_success(client, mock_reader, mock_test_service):
    mock_reader.get_entity.return_value = MagicMock(id="func1", snapshot_id="snap1")
    test_artifact = TestArtifact(
        id="t1",
        test_name="test_func1",
        framework=TestFramework.PYTEST,
        file_path="tests/test_f.py",
        start_line=1,
        end_line=5,
        snapshot_id="snap1",
        discovery_method=TestDiscoveryMethod.AST_PATTERN,
    )
    mapping = TestToCodeMapping(
        id="map1",
        test_entity_id="t1",
        code_entity_id="func1",
        snapshot_id="snap1",
        status=TestMappingStatus.VERIFIED,
        mapping_method=TestMappingMethod.DIRECT_CALL,
        evidence="Direct call",
        created_at="2026-11-10T00:00:00Z",
    )
    item = ForwardTestTraceabilityItem(
        test_entity=test_artifact,
        mapping=mapping,
        is_direct=True,
    )
    mock_test_service.get_entity_tests.return_value = [item]

    response = client.get("/api/v1/entities/func1/tests")
    assert response.status_code == 200
    data = response.json()
    assert data["entity_id"] == "func1"
    assert data["total_tests"] == 1
    assert data["direct_tests_count"] == 1
    assert data["tests"][0]["mapping"]["status"] == "verified"


def test_get_test_detail_success(client, mock_test_service):
    test_artifact = TestArtifact(
        id="t1",
        test_name="test_login",
        framework=TestFramework.PYTEST,
        file_path="tests/test_auth.py",
        start_line=10,
        end_line=20,
        snapshot_id="snap1",
        discovery_method=TestDiscoveryMethod.AST_PATTERN,
    )
    mapping = TestToCodeMapping(
        id="map1",
        test_entity_id="t1",
        code_entity_id="func_auth",
        snapshot_id="snap1",
        status=TestMappingStatus.PROPOSED,
        mapping_method=TestMappingMethod.DIRECT_CALL,
        evidence="Direct invocation",
        created_at="2026-11-10T00:00:00Z",
    )
    trace_item = TestTraceabilityItem(
        test_entity=test_artifact,
        mapping=mapping,
        code_entity_id="func_auth",
        code_entity_name="authenticate",
        code_entity_type="Function",
        code_entity_file="src/auth.py",
        code_entity_start_line=50,
        code_entity_end_line=75,
        is_direct=True,
    )
    mock_test_service.get_test_detail.return_value = (test_artifact, [trace_item])

    response = client.get("/api/v1/tests/t1?snapshot_id=snap1")
    assert response.status_code == 200
    data = response.json()
    assert data["test"]["test_name"] == "test_login"
    assert len(data["mappings"]) == 1
    assert data["mappings"][0]["code_entity_name"] == "authenticate"


def test_get_test_source_success(client, mock_test_service):
    slice_res = SourceSliceResult(
        snapshot_id="snap1",
        relative_path="tests/test_auth.py",
        file_path="/data/tests/test_auth.py",
        start_line=10,
        end_line=15,
        target_start_line=10,
        target_end_line=15,
        total_file_lines=50,
        content="def test_auth():\n    pass\n",
        lines=[
            SourceLineItem(line_number=10, content="def test_auth():", is_target=True),
            SourceLineItem(line_number=11, content="    pass", is_target=True),
        ],
        source_hash="sha256_mock_hash",
        encoding="utf-8",
    )
    mock_test_service.get_test_source.return_value = slice_res

    response = client.get("/api/v1/tests/t1/source?snapshot_id=snap1")
    assert response.status_code == 200
    data = response.json()
    assert data["entity_type"] == "TestCase"
    assert len(data["lines"]) == 2
    assert "def test_auth():" in data["content"]


def test_create_test_mapping_success(client, mock_test_service):
    mapping = TestToCodeMapping(
        id="map_new",
        test_entity_id="t1",
        code_entity_id="c1",
        snapshot_id="snap1",
        status=TestMappingStatus.VERIFIED,
        mapping_method=TestMappingMethod.MANUAL,
        evidence="Manually verified",
        created_at="2026-11-10T00:00:00Z",
        verified_by="reviewer",
    )
    mock_test_service.create_test_mapping.return_value = mapping

    response = client.post(
        "/api/v1/tests/t1/mappings",
        json={
            "code_entity_id": "c1",
            "snapshot_id": "snap1",
            "status": "verified",
            "verified_by": "reviewer",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["id"] == "map_new"
    assert data["status"] == "verified"


def test_create_test_mapping_duplicate_409(client, mock_test_service):
    mock_test_service.create_test_mapping.side_effect = DuplicateTestMappingError("Mapping exists")
    response = client.post(
        "/api/v1/tests/t1/mappings",
        json={
            "code_entity_id": "c1",
            "snapshot_id": "snap1",
            "status": "verified",
        },
    )
    assert response.status_code == 409


def test_update_test_mapping_success(client, mock_test_service):
    mapping = TestToCodeMapping(
        id="map1",
        test_entity_id="t1",
        code_entity_id="c1",
        snapshot_id="snap1",
        status=TestMappingStatus.REJECTED,
        mapping_method=TestMappingMethod.DIRECT_CALL,
        evidence="Call was only a mock stub",
        verification_notes="Mock only",
        created_at="2026-11-10T00:00:00Z",
    )
    mock_test_service.update_test_mapping.return_value = mapping

    response = client.patch(
        "/api/v1/test-mappings/map1",
        json={
            "status": "rejected",
            "verification_notes": "Mock only",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "rejected"
    assert data["verification_notes"] == "Mock only"


def test_delete_test_mapping_success(client, mock_test_service):
    mock_test_service.delete_test_mapping.return_value = True
    response = client.delete("/api/v1/test-mappings/map1")
    assert response.status_code == 200
    assert response.json()["success"] is True


def test_path_like_entity_ids_and_source_not_shadowed(client, mock_test_service, mock_reader):
    """Verify that path-like IDs with slashes route correctly and /source is not shadowed."""
    path_test_id = "func:snap1:tests/unit/test_auth.py:test_login:test_login"
    test_artifact = TestArtifact(
        id=path_test_id,
        test_name="test_login",
        framework=TestFramework.PYTEST,
        file_path="tests/unit/test_auth.py",
        start_line=10,
        end_line=20,
        snapshot_id="snap1",
        discovery_method=TestDiscoveryMethod.AST_PATTERN,
    )
    mock_test_service.get_test_detail.return_value = (test_artifact, [])
    
    # Detail route
    resp_detail = client.get(f"/api/v1/tests/{path_test_id}?snapshot_id=snap1")
    assert resp_detail.status_code == 200
    assert resp_detail.json()["test"]["id"] == path_test_id
    mock_test_service.get_test_detail.assert_called_with(test_entity_id=path_test_id, snapshot_id="snap1")

    # Source route with the same path-like ID must NOT be shadowed by detail route
    slice_res = SourceSliceResult(
        snapshot_id="snap1",
        relative_path="tests/unit/test_auth.py",
        file_path="/data/tests/unit/test_auth.py",
        start_line=10,
        end_line=20,
        target_start_line=10,
        target_end_line=20,
        total_file_lines=50,
        content="def test_login(): pass\n",
        lines=[SourceLineItem(line_number=10, content="def test_login(): pass", is_target=True)],
        source_hash="hash123",
        encoding="utf-8",
    )
    mock_test_service.get_test_source.return_value = slice_res
    resp_source = client.get(f"/api/v1/tests/{path_test_id}/source?snapshot_id=snap1")
    assert resp_source.status_code == 200
    assert resp_source.json()["entity_type"] == "TestCase"
    mock_test_service.get_test_source.assert_called_with(
        test_entity_id=path_test_id, snapshot_id="snap1", context_lines=5, max_lines=300
    )

    # Entity tests route with path-like code entity ID
    path_code_id = "func:snap1:src/core/security.py:verify_token:verify_token"
    mock_reader.get_entity.return_value = MagicMock(id=path_code_id, snapshot_id="snap1")
    mock_test_service.get_entity_tests.return_value = []
    resp_entity_tests = client.get(f"/api/v1/entities/{path_code_id}/tests")
    assert resp_entity_tests.status_code == 200
    assert resp_entity_tests.json()["entity_id"] == path_code_id


def test_create_test_mapping_attribution_and_policy_errors(client, mock_test_service):
    # VerificationAttributionError -> 400
    mock_test_service.create_test_mapping.side_effect = VerificationAttributionError("Attribution mandatory")
    resp = client.post(
        "/api/v1/tests/t1/mappings",
        json={"code_entity_id": "c1", "snapshot_id": "snap1", "status": "verified"},
    )
    assert resp.status_code == 400
    assert "Attribution mandatory" in resp.json()["detail"]

    # HeuristicPromotionError -> 400
    mock_test_service.create_test_mapping.side_effect = HeuristicPromotionError("Cannot create verified heuristic")
    resp = client.post(
        "/api/v1/tests/t1/mappings",
        json={"code_entity_id": "c1", "snapshot_id": "snap1", "status": "verified", "verified_by": "alice"},
    )
    assert resp.status_code == 400
    assert "Cannot create verified heuristic" in resp.json()["detail"]

    # CrossRepositoryMappingError -> 400
    mock_test_service.create_test_mapping.side_effect = CrossRepositoryMappingError("Different repositories")
    resp = client.post(
        "/api/v1/tests/t1/mappings",
        json={"code_entity_id": "c1", "snapshot_id": "snap1"},
    )
    assert resp.status_code == 400
    assert "Different repositories" in resp.json()["detail"]


def test_update_test_mapping_attribution_error(client, mock_test_service):
    mock_test_service.update_test_mapping.side_effect = VerificationAttributionError("Attribution mandatory")
    resp = client.patch(
        "/api/v1/test-mappings/map1",
        json={"status": "verified"},
    )
    assert resp.status_code == 400
    assert "Attribution mandatory" in resp.json()["detail"]


# ==================== Milestone 3.1 Evidence Retrieval Tests ====================

def test_retrieve_evidence_bundle_success(client, mock_evidence_retriever):
    mock_bundle = EvidenceBundle(
        request_id="ev_req_123",
        repository_id="repo1",
        snapshot_id="snap1",
        target_entity_id="func:snap1:src/auth.py:login",
        target_entity=CodeEntityEvidence(
            entity_id="func:snap1:src/auth.py:login",
            name="login",
            entity_type="Function",
            file_path="src/auth.py",
            start_line=10,
            end_line=25,
            role="target",
        ),
        requirements=(),
        code_entities=(),
        dependency_relationships=(),
        impact_summary={"total_impacted": 0},
        tests=(),
        source_excerpts=(),
        items=(),
        statistics=EvidenceStatistics(total_items=1),
    )
    mock_evidence_retriever.retrieve_evidence.return_value = mock_bundle

    resp = client.post(
        "/api/v1/evidence/retrieve",
        json={
            "target_entity_id": "func:snap1:src/auth.py:login",
            "snapshot_id": "snap1",
            "include_heuristic": False,
            "include_source_excerpts": True,
            "max_depth": 3,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["request_id"] == "ev_req_123"
    assert data["target_entity_id"] == "func:snap1:src/auth.py:login"
    assert data["target_entity"]["name"] == "login"


def test_retrieve_evidence_target_not_found(client, mock_evidence_retriever):
    mock_evidence_retriever.retrieve_evidence.side_effect = EvidenceTargetNotFoundError(
        "Target entity not found: non_existent"
    )
    resp = client.post(
        "/api/v1/evidence/retrieve",
        json={
            "target_entity_id": "non_existent",
            "snapshot_id": "snap1",
        },
    )
    assert resp.status_code == 404
    assert "Target entity not found" in resp.json()["detail"]


def test_retrieve_evidence_snapshot_not_found(client, mock_evidence_retriever):
    mock_evidence_retriever.retrieve_evidence.side_effect = EvidenceSnapshotNotCompletedError(
        "Snapshot not found: snap_missing"
    )
    resp = client.post(
        "/api/v1/evidence/retrieve",
        json={
            "target_entity_id": "func:snap:test",
            "snapshot_id": "snap_missing",
        },
    )
    assert resp.status_code == 404
    assert "Snapshot not found" in resp.json()["detail"]


def test_retrieve_evidence_snapshot_not_completed(client, mock_evidence_retriever):
    mock_evidence_retriever.retrieve_evidence.side_effect = EvidenceSnapshotNotCompletedError(
        "Snapshot snap1 is in status 'in_progress', not 'completed'"
    )
    resp = client.post(
        "/api/v1/evidence/retrieve",
        json={
            "target_entity_id": "func:snap:test",
            "snapshot_id": "snap1",
        },
    )
    assert resp.status_code == 400
    assert "not 'completed'" in resp.json()["detail"]


def test_retrieve_evidence_validation_error(client, mock_evidence_retriever):
    mock_evidence_retriever.retrieve_evidence.side_effect = EvidenceValidationError(
        "Invalid relationship endpoint"
    )
    resp = client.post(
        "/api/v1/evidence/retrieve",
        json={
            "target_entity_id": "func:snap:test",
            "snapshot_id": "snap1",
        },
    )
    assert resp.status_code == 400
    assert "Invalid relationship endpoint" in resp.json()["detail"]


def test_retrieve_evidence_invalid_parameters(client):
    # Missing required target_entity_id
    resp = client.post(
        "/api/v1/evidence/retrieve",
        json={
            "snapshot_id": "snap1",
        },
    )
    assert resp.status_code == 422

    # max_depth out of allowed bounds (max is 5)
    resp2 = client.post(
        "/api/v1/evidence/retrieve",
        json={
            "target_entity_id": "func:snap:test",
            "max_depth": 99,
        },
    )
    assert resp2.status_code == 422

    # extra field forbidden by model_config
    resp3 = client.post(
        "/api/v1/evidence/retrieve",
        json={
            "target_entity_id": "func:snap:test",
            "forbidden_extra": "unexpected",
        },
    )
    assert resp3.status_code == 422




