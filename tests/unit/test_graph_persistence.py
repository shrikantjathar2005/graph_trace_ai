"""
Unit and integration tests for Neo4j Knowledge Graph Persistence Engine (M1 Task 4).

Verifies configuration security, driver lifecycle, schema allowlists,
batch UNWIND persistence, snapshot staging lifecycle, individual call-site preservation,
unresolved reference auditing, and graph retrieval queries.
"""

from unittest.mock import MagicMock, patch
import pytest
from neo4j.exceptions import ServiceUnavailable, ConstraintError, Neo4jError

from src.domain.models import (
    FileClassification,
    FileEntry,
    FileStatus,
    SnapshotManifest,
)
from src.parsers.models import (
    ExtractedCallSite,
    ExtractedClass,
    ExtractedFunction,
    ExtractedImport,
    ExtractedMethod,
    ParsedFileResult,
    RepositoryExtractionResult,
)
from src.resolution.models import (
    ExtractedRelationship,
    RelationshipNature,
    RelationshipType,
    ResolutionStatus,
    ResolvedSnapshotGraph,
)
from src.integrations.neo4j.config import Neo4jConfig, get_neo4j_config, sanitize_uri
from src.parsers.python.parser import PythonAstParser
from src.resolution.relationship_builder import RelationshipBuilder
from src.integrations.neo4j.driver import (
    Neo4jDriverFactory,
    GraphConnectionError,
    GraphConstraintError,
    GraphQueryError,
)
from src.integrations.neo4j.repository import Neo4jRepository
from src.graph.models import (
    NodeLabel,
    SnapshotStatus,
    PersistenceResult,
)
from src.graph.schema import (
    ALLOWLIST_NODE_LABELS,
    ALLOWLIST_RELATIONSHIP_TYPES,
    SchemaInitializer,
    validate_node_label,
    validate_relationship_type,
)
from src.graph import queries
from src.graph.graph_writer import GraphWriter
from src.graph.graph_reader import GraphReader


# ==============================================================================
# Fixtures
# ==============================================================================

@pytest.fixture
def mock_neo4j_session():
    """Mock neo4j.Session providing execute_read and execute_write."""
    session = MagicMock()
    # execute_read invokes the callback with a mock transaction
    session.execute_read.side_effect = lambda work: work(session)
    session.execute_write.side_effect = lambda work: work(session)

    # mock tx.run consume() summary
    mock_summary = MagicMock()
    mock_summary.counters.nodes_created = 5
    mock_summary.counters.nodes_deleted = 0
    mock_summary.counters.relationships_created = 3
    mock_summary.counters.relationships_deleted = 0
    mock_summary.counters.properties_set = 10

    mock_result = MagicMock()
    mock_result.consume.return_value = mock_summary
    mock_result.__iter__.return_value = []
    session.run.return_value = mock_result

    return session


@pytest.fixture
def mock_driver_factory(mock_neo4j_session):
    """Mock Neo4jDriverFactory returning the mock session."""
    factory = MagicMock(spec=Neo4jDriverFactory)
    factory.get_session.return_value.__enter__.return_value = mock_neo4j_session
    factory.get_session.return_value.__exit__.return_value = None
    factory.config = Neo4jConfig()
    return factory


@pytest.fixture
def sample_snapshot_manifest() -> SnapshotManifest:
    """Creates a sample SnapshotManifest for testing graph persistence."""
    from datetime import datetime, timezone
    return SnapshotManifest(
        repository_name="test_service",
        snapshot_id="snap_12345678",
        source_type="directory",
        created_at=datetime.now(timezone.utc),
        content_hash="abc123hash",
        total_files_scanned=2,
        indexed_files_count=2,
        skipped_files_count=0,
        total_bytes_scanned=1312,
        files=(
            FileEntry(
                relative_path="auth.py",
                classification=FileClassification.SOURCE_CODE,
                size_bytes=512,
                line_count=60,
                sha256_hash="hash_auth",
                status=FileStatus.INDEXED,
            ),
            FileEntry(
                relative_path="token.py",
                classification=FileClassification.SOURCE_CODE,
                size_bytes=800,
                line_count=90,
                sha256_hash="hash_token",
                status=FileStatus.INDEXED,
            ),
        ),
    )


@pytest.fixture
def sample_resolved_graph(sample_snapshot_manifest: SnapshotManifest) -> ResolvedSnapshotGraph:
    """Creates a realistic ResolvedSnapshotGraph with classes, methods, multiple calls, and imports."""
    snap_id = sample_snapshot_manifest.snapshot_id

    # Auth class and methods
    method_verify = ExtractedMethod(
        entity_id=f"method:{snap_id}:auth.py:AuthService:verify",
        name="verify",
        class_name="AuthService",
        class_qualified_name="AuthService",
        qualified_name="AuthService.verify",
        symbol_key="method:auth.py:AuthService:verify",
        start_line=10,
        end_line=20,
        method_type="instance",
    )
    cls_auth = ExtractedClass(
        entity_id=f"class:{snap_id}:auth.py:AuthService",
        name="AuthService",
        qualified_name="AuthService",
        symbol_key="class:auth.py:AuthService",
        start_line=5,
        end_line=30,
    )

    # Token function
    fn_generate = ExtractedFunction(
        entity_id=f"func:{snap_id}:token.py:generate_token",
        name="generate_token",
        qualified_name="generate_token",
        symbol_key="func:token.py:generate_token",
        start_line=2,
        end_line=15,
    )

    extraction = RepositoryExtractionResult(
        snapshot_id=snap_id,
        repository_name=sample_snapshot_manifest.repository_name,
        total_files_parsed=2,
        total_classes=1,
        total_functions=1,
        total_methods=1,
        total_imports=0,
        total_calls=3,
        files=(
            ParsedFileResult(
                relative_path="auth.py",
                language="python",
                size_bytes=512,
                sha256_hash="hash_auth",
                classes=(cls_auth,),
                functions=(),
                methods=(method_verify,),
                imports=(),
                call_sites=(),
            ),
            ParsedFileResult(
                relative_path="token.py",
                language="python",
                size_bytes=800,
                sha256_hash="hash_token",
                classes=(),
                functions=(fn_generate,),
                methods=(),
                imports=(),
                call_sites=(),
            ),
        ),
    )

    # Relationships:
    # 1. Structural CONTAINS (SourceFile -> Class)
    rel_defines_cls = ExtractedRelationship(
        relationship_id=f"rel:{snap_id}:defines:auth.py:AuthService",
        source_entity_id=f"file:{snap_id}:auth.py",
        target_entity_id=cls_auth.entity_id,
        source_symbol_key="file:auth.py",
        target_symbol_key=cls_auth.symbol_key,
        relationship_type=RelationshipType.DEFINES,
        source_file="auth.py",
        start_line=5,
        end_line=30,
        extraction_method="tree_sitter_ast",
        resolution_status=ResolutionStatus.DETERMINISTIC,
        relationship_nature=RelationshipNature.DETERMINISTIC,
        snapshot_id=snap_id,
        confidence=1.0,
    )

    # 2. Structural CONTAINS_METHOD (Class -> Method)
    rel_contains_method = ExtractedRelationship(
        relationship_id=f"rel:{snap_id}:contains_method:AuthService:verify",
        source_entity_id=cls_auth.entity_id,
        target_entity_id=method_verify.entity_id,
        source_symbol_key=cls_auth.symbol_key,
        target_symbol_key=method_verify.symbol_key,
        relationship_type=RelationshipType.CONTAINS_METHOD,
        source_file="auth.py",
        start_line=10,
        end_line=20,
        extraction_method="tree_sitter_ast",
        resolution_status=ResolutionStatus.DETERMINISTIC,
        relationship_nature=RelationshipNature.DETERMINISTIC,
        snapshot_id=snap_id,
        confidence=1.0,
    )

    # 3 & 4. Multiple distinct CALLS from AuthService.verify -> generate_token
    # CRITICAL: Both calls must preserve their individual identity and lines!
    rel_call_1 = ExtractedRelationship(
        relationship_id=f"rel:{snap_id}:calls:verify:generate_token:12",
        source_entity_id=method_verify.entity_id,
        target_entity_id=fn_generate.entity_id,
        source_symbol_key=method_verify.symbol_key,
        target_symbol_key=fn_generate.symbol_key,
        relationship_type=RelationshipType.CALLS,
        source_file="auth.py",
        start_line=12,
        end_line=12,
        extraction_method="static_symbol_resolution",
        resolution_status=ResolutionStatus.DETERMINISTIC,
        relationship_nature=RelationshipNature.DETERMINISTIC,
        snapshot_id=snap_id,
        confidence=1.0,
    )
    rel_call_2 = ExtractedRelationship(
        relationship_id=f"rel:{snap_id}:calls:verify:generate_token:16",
        source_entity_id=method_verify.entity_id,
        target_entity_id=fn_generate.entity_id,
        source_symbol_key=method_verify.symbol_key,
        target_symbol_key=fn_generate.symbol_key,
        relationship_type=RelationshipType.CALLS,
        source_file="auth.py",
        start_line=16,
        end_line=16,
        extraction_method="static_symbol_resolution",
        resolution_status=ResolutionStatus.DETERMINISTIC,
        relationship_nature=RelationshipNature.DETERMINISTIC,
        snapshot_id=snap_id,
        confidence=1.0,
    )

    # 5. An unresolved external call (target_entity_id is None)
    rel_unresolved = ExtractedRelationship(
        relationship_id=f"rel:{snap_id}:calls:verify:external_jwt:18",
        source_entity_id=method_verify.entity_id,
        target_entity_id=None,
        source_symbol_key=method_verify.symbol_key,
        target_symbol_key="external:jwt.decode",
        relationship_type=RelationshipType.CALLS,
        source_file="auth.py",
        start_line=18,
        end_line=18,
        extraction_method="static_symbol_resolution",
        resolution_status=ResolutionStatus.UNRESOLVED_EXTERNAL,
        relationship_nature=RelationshipNature.DETERMINISTIC,
        snapshot_id=snap_id,
        confidence=0.5,
    )

    return ResolvedSnapshotGraph(
        snapshot_id=snap_id,
        repository_name=sample_snapshot_manifest.repository_name,
        total_nodes=5,
        total_relationships=5,
        deterministic_relationships_count=4,
        unresolved_relationships_count=1,
        relationships=(
            rel_defines_cls,
            rel_contains_method,
            rel_call_1,
            rel_call_2,
            rel_unresolved,
        ),
        extraction_result=extraction,
    )


# ==============================================================================
# 1. Config and Driver Lifecycle Tests
# ==============================================================================

class TestNeo4jConfigAndDriver:
    """Tests for secure configuration and driver factory lifecycle."""

    def test_config_defaults_and_env_override(self, monkeypatch):
        monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:7687")
        monkeypatch.setenv("NEO4J_USER", "custom_user")
        monkeypatch.setenv("NEO4J_PASSWORD", "secret123")
        monkeypatch.setenv("NEO4J_DATABASE", "graphdb")

        config = get_neo4j_config()
        assert config.uri == "bolt://127.0.0.1:7687"
        assert config.user == "custom_user"
        assert config.password == "secret123"
        assert config.database == "graphdb"

    def test_config_masks_password_in_repr(self):
        config = get_neo4j_config(password="super_secret_password")
        repr_str = repr(config)
        assert "super_secret_password" not in repr_str
        assert "****" in repr_str
        assert "super_secret_password" not in str(config)

    def test_driver_factory_lazy_init_and_close(self):
        with patch("src.integrations.neo4j.driver.GraphDatabase.driver") as mock_driver_fn:
            mock_drv = MagicMock()
            mock_driver_fn.return_value = mock_drv

            factory = Neo4jDriverFactory(get_neo4j_config(password="testpass"))
            assert factory._driver is None

            # First access initializes driver
            drv = factory.driver
            assert drv == mock_drv
            mock_driver_fn.assert_called_once()

            # Second access returns cached driver
            assert factory.driver == mock_drv
            assert mock_driver_fn.call_count == 1

            # Close tears down
            factory.close()
            mock_drv.close.assert_called_once()
            assert factory._driver is None

    def test_sanitize_uri_strips_credentials(self):
        assert sanitize_uri("bolt://user:pass@localhost:7687") == "bolt://localhost:7687"
        assert sanitize_uri("neo4j+s://admin:secret%40123@myhost.databases.neo4j.io:7687") == "neo4j+s://myhost.databases.neo4j.io:7687"
        assert sanitize_uri("bolt://localhost:7687") == "bolt://localhost:7687"
        assert sanitize_uri("bolt://user@localhost:7687") == "bolt://localhost:7687"

    def test_config_no_hardcoded_password_fallback(self, monkeypatch):
        monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
        # Patch load_env_file to return empty dict
        with patch("src.integrations.neo4j.config.load_env_file", return_value={}):
            config = get_neo4j_config()
            assert config.password is None

    def test_driver_logs_and_errors_use_sanitized_uri(self):
        with patch("src.integrations.neo4j.driver.GraphDatabase.driver") as mock_driver_fn:
            mock_drv = MagicMock()
            from neo4j.exceptions import AuthError
            mock_drv.verify_connectivity.side_effect = AuthError("Authentication failed")
            mock_driver_fn.return_value = mock_drv

            raw_uri = "bolt://admin:super_secret_raw_pass@localhost:7687"
            config = Neo4jConfig(uri=raw_uri, user="admin", password="super_secret_raw_pass")
            factory = Neo4jDriverFactory(config)

            with pytest.raises(GraphConnectionError) as exc_info:
                factory.verify_connectivity()

            err_msg = str(exc_info.value)
            assert "super_secret_raw_pass" not in err_msg
            assert "bolt://localhost:7687" in err_msg

            # When password is None, ensure guidance to NEO4J_PASSWORD is included
            config_no_pass = Neo4jConfig(uri=raw_uri, user="admin", password=None)
            factory_no_pass = Neo4jDriverFactory(config_no_pass)
            with pytest.raises(GraphConnectionError) as exc_info2:
                factory_no_pass.verify_connectivity()
            assert "NEO4J_PASSWORD" in str(exc_info2.value)


# ==============================================================================
# 2. Schema and Allowlist Security Tests
# ==============================================================================

class TestSchemaAndSecurityAllowlists:
    """Tests for strict Cypher injection prevention and schema initialization."""

    def test_valid_node_labels_pass_allowlist(self):
        for label in NodeLabel:
            assert validate_node_label(label.value) == label.value

    def test_invalid_or_malicious_labels_rejected(self):
        invalid_labels = [
            "Class; DROP CONSTRAINT ...",
            "RandomNode",
            "User",
            "class",  # Case-sensitive check
            "",
            "Repository\nMATCH (n) DELETE n",
        ]
        for bad_label in invalid_labels:
            with pytest.raises(ValueError, match="Disallowed node label"):
                validate_node_label(bad_label)

    def test_valid_relationship_types_pass_allowlist(self):
        for rel in RelationshipType:
            assert validate_relationship_type(rel.value) == rel.value

    def test_invalid_or_malicious_relationship_types_rejected(self):
        invalid_types = [
            "CALLS]->(n) DELETE n;--",
            "DEPENDS",
            "LIKES",
            "calls",
            "",
        ]
        for bad_type in invalid_types:
            with pytest.raises(ValueError, match="Disallowed relationship type"):
                validate_relationship_type(bad_type)

    def test_schema_initializer_executes_constraints_and_indexes(self, mock_driver_factory):
        repo = Neo4jRepository(mock_driver_factory)
        initializer = SchemaInitializer(repo)

        statements = initializer.initialize_schema()
        assert len(statements) == 24
        assert any("constraint_class_id" in s for s in statements)
        assert any("constraint_function_id" in s for s in statements)
        assert any("constraint_requirement_id" in s for s in statements)
        assert any("constraint_testcase_id" in s for s in statements)
        assert any("constraint_rel_implements_id" in s for s in statements)
        assert any("constraint_rel_tests_id" in s for s in statements)
        assert any("constraint_rel_calls_id" in s for s in statements)
        assert any("constraint_rel_imports_id" in s for s in statements)
        assert any("index_class_symbol_key" in s for s in statements)


# ==============================================================================
# 3. Repository and Transaction Error Handling Tests
# ==============================================================================

class TestNeo4jRepositoryErrorHandling:
    """Tests for transaction mapping and error translation."""

    def test_execute_write_translates_constraint_error(self, mock_neo4j_session, mock_driver_factory):
        mock_neo4j_session.run.side_effect = ConstraintError("Node already exists")
        repo = Neo4jRepository(mock_driver_factory)

        with pytest.raises(GraphConstraintError, match="Schema constraint violation"):
            repo.execute_write("CREATE (n:Class {id: 'c1'})")

    def test_execute_write_translates_generic_neo4j_error(self, mock_neo4j_session, mock_driver_factory):
        mock_neo4j_session.run.side_effect = Neo4jError("Syntax error in Cypher")
        repo = Neo4jRepository(mock_driver_factory)

        with pytest.raises(GraphQueryError, match="Cypher write error"):
            repo.execute_write("INVALID QUERY")

    def test_execute_batch_write_with_empty_batch_short_circuits(self, mock_driver_factory):
        repo = Neo4jRepository(mock_driver_factory)
        result = repo.execute_batch_write("UNWIND $batch AS x ...", [])
        assert result["nodes_created"] == 0
        assert result["relationships_created"] == 0


# ==============================================================================
# 4. GraphWriter Persistence Lifecycle & Call Site Preservation Tests
# ==============================================================================

class TestGraphWriterPersistence:
    """Verifies batch persistence, individual call sites, and snapshot lifecycle."""

    def test_persist_snapshot_lifecycle_success(
        self,
        mock_driver_factory,
        mock_neo4j_session,
        sample_snapshot_manifest,
        sample_resolved_graph,
    ):
        recorded_writes: list[tuple[str, dict]] = []

        def capture_write(work):
            # Intercept tx.run calls
            mock_tx = MagicMock()
            def run_mock(q, p=None):
                recorded_writes.append((q, p or {}))
                summary = MagicMock()
                summary.counters.nodes_created = 1
                summary.counters.relationships_created = 1
                res = MagicMock()
                res.consume.return_value = summary
                return res
            mock_tx.run.side_effect = run_mock
            return work(mock_tx)

        mock_neo4j_session.execute_write.side_effect = capture_write
        repo = Neo4jRepository(mock_driver_factory)
        writer = GraphWriter(repository=repo, batch_size=50)

        result = writer.persist_snapshot(sample_resolved_graph, sample_snapshot_manifest)

        assert result.status == SnapshotStatus.COMPLETED
        assert result.snapshot_id == sample_snapshot_manifest.snapshot_id
        assert result.repository_id == f"repo:{sample_snapshot_manifest.repository_name}"
        assert result.nodes_created == 5  # 2 files + 1 class + 1 method + 1 func
        assert result.relationships_created == 4  # 4 resolved relationships
        assert result.unresolved_relationships_recorded == 1  # 1 external call

        # 1. Staging status was verified
        staging_calls = [
            (q, p) for q, p in recorded_writes
            if p.get("status") == SnapshotStatus.STAGING.value
        ]
        assert len(staging_calls) >= 1

        # 2. Completion status was verified
        completion_calls = [
            (q, p) for q, p in recorded_writes
            if p.get("status") == SnapshotStatus.COMPLETED.value
        ]
        assert len(completion_calls) >= 1
        assert completion_calls[0][1]["node_count"] == 5
        assert completion_calls[0][1]["relationship_count"] == 4

        # 3. Verify Multiple Call Sites Preserved:
        # Check UNWIND batches for CALLS
        calls_batch_calls = [
            p["batch"] for q, p in recorded_writes
            if "MERGE (src)-[r:CALLS {id: item.id}]->(tgt)" in q
        ]
        assert len(calls_batch_calls) == 1
        calls_items = calls_batch_calls[0]
        # Both distinct call sites from line 12 and line 16 must be in the batch!
        assert len(calls_items) == 2
        call_ids = {item["id"] for item in calls_items}
        assert f"rel:{sample_resolved_graph.snapshot_id}:calls:verify:generate_token:12" in call_ids
        assert f"rel:{sample_resolved_graph.snapshot_id}:calls:verify:generate_token:16" in call_ids

        # 4. Verify Unresolved References Recorded without fake nodes
        unresolved_calls = [
            p for q, p in recorded_writes
            if "s.unresolved_references_json = $unresolved_json" in q
        ]
        assert len(unresolved_calls) == 1
        unresolved_payload = unresolved_calls[0]["unresolved_json"]
        assert "external:jwt.decode" in unresolved_payload
        assert "unresolved_external" in unresolved_payload

    def test_persist_snapshot_marks_failure_on_exception(
        self,
        mock_driver_factory,
        mock_neo4j_session,
        sample_snapshot_manifest,
        sample_resolved_graph,
    ):
        call_count = 0
        def fail_on_third_write(work):
            nonlocal call_count
            call_count += 1
            if call_count >= 3:
                raise Neo4jError("Simulated disk full or transaction deadlock")
            mock_tx = MagicMock()
            mock_res = MagicMock()
            mock_res.consume.return_value = MagicMock(counters=MagicMock(nodes_created=1, relationships_created=0))
            mock_tx.run.return_value = mock_res
            return work(mock_tx)

        mock_neo4j_session.execute_write.side_effect = fail_on_third_write
        repo = Neo4jRepository(mock_driver_factory)
        writer = GraphWriter(repository=repo)

        result = writer.persist_snapshot(sample_resolved_graph, sample_snapshot_manifest)

        assert result.status == SnapshotStatus.FAILED
        assert "Simulated disk full" in (result.error_message or "")


# ==============================================================================
# 5. GraphReader Retrieval and Inspection Tests
# ==============================================================================

class TestGraphReaderInspection:
    """Verifies graph inspection, incoming callers, outgoing dependencies, and metrics."""

    def test_list_snapshots_and_get_snapshot(self, mock_driver_factory, mock_neo4j_session):
        mock_neo4j_session.execute_read.side_effect = lambda work: [
            {
                "snapshot_id": "snap_1",
                "repository_id": "repo:sample",
                "repository_name": "sample",
                "content_hash": "hash1",
                "status": "completed",
                "created_at": "2026-11-09T10:00:00Z",
                "node_count": 10,
                "relationship_count": 8,
                "error_message": None,
            }
        ]
        repo = Neo4jRepository(mock_driver_factory)
        reader = GraphReader(repo)

        snapshots = reader.list_snapshots("repo:sample")
        assert len(snapshots) == 1
        assert snapshots[0].snapshot_id == "snap_1"
        assert snapshots[0].status == SnapshotStatus.COMPLETED

        snap = reader.get_snapshot("snap_1")
        assert snap is not None
        assert snap.node_count == 10

    def test_find_incoming_callers(self, mock_driver_factory, mock_neo4j_session):
        mock_neo4j_session.execute_read.side_effect = lambda work: [
            {
                "caller_id": "func:snap1:service.py:handle_request",
                "caller_name": "handle_request",
                "caller_type": "Function",
                "caller_file": "service.py",
                "caller_start_line": 20,
                "call_site_line": 25,
                "relationship_id": "rel:snap1:calls:handle:jwt:25",
                "confidence": 1.0,
            }
        ]
        repo = Neo4jRepository(mock_driver_factory)
        reader = GraphReader(repo)

        callers = reader.find_incoming_callers("func:snap1:auth.py:verify", "snap1")
        assert len(callers) == 1
        assert callers[0].caller_name == "handle_request"
        assert callers[0].call_site_line == 25
        assert callers[0].relationship_id == "rel:snap1:calls:handle:jwt:25"

    def test_find_outgoing_dependencies(self, mock_driver_factory, mock_neo4j_session):
        mock_neo4j_session.execute_read.side_effect = lambda work: [
            {
                "target_id": "class:snap1:db.py:DatabaseConnection",
                "target_name": "DatabaseConnection",
                "target_type": "Class",
                "relationship_type": "CALLS",
                "target_file": "db.py",
                "target_start_line": 15,
                "relationship_id": "rel:snap1:calls:init:db:30",
            }
        ]
        repo = Neo4jRepository(mock_driver_factory)
        reader = GraphReader(repo)

        deps = reader.find_outgoing_dependencies("func:snap1:app.py:init_app", "snap1")
        assert len(deps) == 1
        assert deps[0].target_name == "DatabaseConnection"
        assert deps[0].relationship_type == "CALLS"

    def test_get_relationship_evidence(self, mock_driver_factory, mock_neo4j_session):
        mock_neo4j_session.execute_read.side_effect = lambda work: [
            {
                "relationship_id": "rel:snap1:calls:1",
                "source_entity_id": "fn:1",
                "target_entity_id": "fn:2",
                "relationship_type": "CALLS",
                "source_file": "app.py",
                "start_line": 14,
                "end_line": 14,
                "extraction_method": "static_symbol_resolution",
                "resolution_status": "deterministic",
                "relationship_nature": "deterministic",
                "confidence": 1.0,
                "snapshot_id": "snap1",
            }
        ]
        repo = Neo4jRepository(mock_driver_factory)
        reader = GraphReader(repo)

        evidence = reader.get_relationship_evidence("rel:snap1:calls:1")
        assert evidence is not None
        assert evidence.source_file == "app.py"
        assert evidence.start_line == 14
        assert evidence.relationship_nature == "deterministic"

    def test_count_nodes_and_relationships(self, mock_driver_factory, mock_neo4j_session):
        call_count = 0
        def return_metrics(work):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return [{"nodes": [{"type": "Class", "count": 5}, {"type": "Function", "count": 12}]}]
            else:
                return [{"relationships": [{"type": "CALLS", "count": 9}, {"type": "IMPORTS", "count": 4}]}]

        mock_neo4j_session.execute_read.side_effect = return_metrics
        repo = Neo4jRepository(mock_driver_factory)
        reader = GraphReader(repo)

        metrics = reader.count_nodes_and_relationships("snap1")
        assert metrics.total_nodes == 17
        assert metrics.total_relationships == 13
        assert metrics.node_counts["Class"] == 5
        assert metrics.relationship_counts["CALLS"] == 9

    def test_reader_returns_empty_when_snapshot_uncompleted(self, mock_driver_factory, mock_neo4j_session):
        """Uncompleted or failed snapshots must return empty lists or zero metrics."""
        mock_neo4j_session.execute_read.side_effect = lambda work: []
        repo = Neo4jRepository(mock_driver_factory)
        reader = GraphReader(repo)

        assert reader.get_classes_and_functions("uncompleted_snap") == []
        assert reader.find_outgoing_dependencies("any_id", "uncompleted_snap") == []
        assert reader.find_incoming_callers("any_id", "uncompleted_snap") == []

    def test_staging_query_clears_error_message(self):
        """Retry of a failed snapshot must clear previous error_message."""
        assert "s.error_message = null" in queries.MERGE_SNAPSHOT


# ==============================================================================
# 5. Relationship Identity and Collision-Resistance Tests
# ==============================================================================

class TestRelationshipIdentityAndDisambiguation:
    """Verifies that call sites and relationships maintain unique identity across complex syntax."""

    def test_same_line_identical_calls_preserve_distinct_coordinates_and_ids(self, tmp_path):
        source = "def caller():\n    return foo() + foo()\n"
        py_file = tmp_path / "calls.py"
        py_file.write_text(source)

        parser = PythonAstParser()
        parsed = parser.parse_file(py_file, "calls.py", "snap1", "dummy_hash_1")

        assert len(parsed.call_sites) == 2
        call1, call2 = parsed.call_sites[0], parsed.call_sites[1]

        # Same line but distinct column coordinates
        assert call1.start_line == 2
        assert call2.start_line == 2
        assert call1.start_column != call2.start_column
        assert call1.entity_id != call2.entity_id
        assert f":{call1.start_column}:" in call1.entity_id
        assert f":{call2.start_column}:" in call2.entity_id

        # Build repository extraction & resolve relationships
        repo_extraction = RepositoryExtractionResult(
            snapshot_id="snap1",
            repository_name="test_repo",
            total_files_parsed=1,
            total_classes=0,
            total_functions=1,
            total_methods=0,
            total_imports=0,
            total_calls=2,
            files=(parsed,),
        )
        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(repo_extraction)

        call_rels = [r for r in graph.relationships if r.relationship_type == RelationshipType.CALLS]
        assert len(call_rels) == 2
        assert call_rels[0].relationship_id != call_rels[1].relationship_id
        assert call_rels[0].start_column is not None
        assert call_rels[1].start_column is not None
        assert call_rels[0].start_column != call_rels[1].start_column

    def test_nested_identical_calls_preserve_distinct_coordinates_and_ids(self, tmp_path):
        source = "def caller(x):\n    return wrap(wrap(x))\n"
        py_file = tmp_path / "nested.py"
        py_file.write_text(source)

        parser = PythonAstParser()
        parsed = parser.parse_file(py_file, "nested.py", "snap1", "dummy_hash_2")

        assert len(parsed.call_sites) == 2
        call_outer, call_inner = parsed.call_sites[0], parsed.call_sites[1]
        assert call_outer.entity_id != call_inner.entity_id
        assert call_outer.start_column != call_inner.start_column

        repo_extraction = RepositoryExtractionResult(
            snapshot_id="snap1",
            repository_name="test_repo",
            total_files_parsed=1,
            total_classes=0,
            total_functions=1,
            total_methods=0,
            total_imports=0,
            total_calls=2,
            files=(parsed,),
        )
        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(repo_extraction)

        call_rels = [r for r in graph.relationships if r.relationship_type == RelationshipType.CALLS]
        assert len(call_rels) == 2
        assert call_rels[0].relationship_id != call_rels[1].relationship_id

    def test_multiple_calls_across_different_lines(self, tmp_path):
        source = "def caller():\n    foo()\n    foo()\n"
        py_file = tmp_path / "multiline.py"
        py_file.write_text(source)

        parser = PythonAstParser()
        parsed = parser.parse_file(py_file, "multiline.py", "snap1", "dummy_hash_3")

        assert len(parsed.call_sites) == 2
        assert parsed.call_sites[0].start_line == 2
        assert parsed.call_sites[1].start_line == 3
        assert parsed.call_sites[0].entity_id != parsed.call_sites[1].entity_id

    def test_writer_includes_column_coordinates_in_batch_payload(self, sample_resolved_graph, mock_driver_factory):
        repo = MagicMock(spec=Neo4jRepository)
        repo.execute_batch_write.return_value = MagicMock()
        writer = GraphWriter(repo)
        writer._persist_all_relationships(sample_resolved_graph)

        # Inspect execute_batch_write calls
        assert repo.execute_batch_write.called
        all_call_batches = [call_args[0][1] for call_args in repo.execute_batch_write.call_args_list]
        flattened_items = [item for batch in all_call_batches for item in batch]
        assert len(flattened_items) >= 2
        for item in flattened_items:
            assert "start_column" in item["properties"]
            assert "end_column" in item["properties"]

