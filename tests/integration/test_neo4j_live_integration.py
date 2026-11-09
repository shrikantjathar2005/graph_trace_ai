"""
Live integration tests for Neo4j Knowledge Graph Persistence Engine against local Neo4j.

Executes real end-to-end ingestion, schema initialization, batch UNWIND persistence,
multiple call-site evidence preservation, snapshot isolation, and retrieval queries
against a live local Neo4j Community Edition instance.

Skips gracefully with an informative message if local Neo4j is not currently running.
"""

import os
import uuid
from pathlib import Path
import pytest
from neo4j import GraphDatabase

from src.services.ingestion import IngestionService
from src.parsers.base import ParsingOrchestrator
from src.parsers.python.parser import PythonAstParser
from src.resolution.relationship_builder import RelationshipBuilder
from src.integrations.neo4j.config import get_neo4j_config
from src.integrations.neo4j.driver import Neo4jDriverFactory, GraphConstraintError
from src.integrations.neo4j.repository import Neo4jRepository
from src.graph.schema import SchemaInitializer
from src.graph.graph_writer import GraphWriter
from src.graph.graph_reader import GraphReader
from src.graph.models import SnapshotStatus


def is_live_neo4j_available() -> bool:
    """Check whether a real local Neo4j instance is responsive."""
    config = get_neo4j_config()
    try:
        auth = (config.user, config.password) if config.password else None
        with GraphDatabase.driver(config.uri, auth=auth, connection_timeout=2.0) as driver:
            driver.verify_connectivity()
            return True
    except Exception:
        return False


NEO4J_AVAILABLE = is_live_neo4j_available()
skip_if_no_neo4j = pytest.mark.skipif(
    not NEO4J_AVAILABLE,
    reason="Local Neo4j instance is not running on bolt://localhost:7687. Start Neo4j Community to run live integration tests.",
)


@pytest.fixture(scope="module")
def live_driver_factory():
    """Provides a connected Neo4j driver factory for live integration testing."""
    if not NEO4J_AVAILABLE:
        pytest.skip("Local Neo4j instance not available")
    config = get_neo4j_config()
    factory = Neo4jDriverFactory(config)
    yield factory
    factory.close()


@pytest.fixture(scope="module")
def live_repository(live_driver_factory):
    """Provides a Neo4jRepository connected to the live database."""
    return Neo4jRepository(live_driver_factory)


@pytest.fixture(scope="module")
def live_schema(live_repository):
    """Initializes schema constraints and indexes on the live database."""
    initializer = SchemaInitializer(live_repository)
    initializer.initialize_schema()
    return initializer


@pytest.mark.integration
class TestLiveNeo4jPersistence:
    """Full live integration test suite against local Neo4j Community Edition."""

    @skip_if_no_neo4j
    def test_live_schema_initialization(self, live_schema, live_repository):
        """Verifies node and relationship schema constraints and indexes exist in the live database."""
        # Query constraints from live Neo4j
        result = live_repository.execute_read("SHOW CONSTRAINTS")
        constraint_names = {rec.get("name") for rec in result}
        # Node uniqueness constraints
        assert "constraint_class_id" in constraint_names
        assert "constraint_function_id" in constraint_names
        assert "constraint_snapshot_id" in constraint_names
        # Relationship uniqueness constraints (supported in Community 5+/2025+/2026+)
        assert "constraint_rel_calls_id" in constraint_names
        assert "constraint_rel_imports_id" in constraint_names
        assert "constraint_rel_extends_id" in constraint_names
        assert "constraint_rel_defines_id" in constraint_names
        assert "constraint_rel_contains_id" in constraint_names
        assert "constraint_rel_contains_method_id" in constraint_names

    @skip_if_no_neo4j
    def test_live_snapshot_persistence_end_to_end(
        self,
        tmp_path: Path,
        live_repository,
        live_schema,
    ):
        """
        Executes real end-to-end repository ingestion, parsing, resolution, and
        batch UNWIND persistence into live Neo4j with full call-site preservation.
        """
        run_uuid = uuid.uuid4().hex[:8]
        repo_name = f"live_test_repo_{run_uuid}"
        repo_dir = tmp_path / repo_name
        repo_dir.mkdir()

        # Create two Python source files with multiple call sites and inheritance
        (repo_dir / "math_lib.py").write_text(
            '''def add_numbers(a: int, b: int) -> int:
    return a + b

class CalculatorBase:
    def base_compute(self):
        return 0

class AdvancedCalculator(CalculatorBase):
    def compute(self, x: int) -> int:
        return self.base_compute() + x
'''
        )

        (repo_dir / "service.py").write_text(
            '''from math_lib import add_numbers, AdvancedCalculator

def run_calculation():
    calc = AdvancedCalculator()
    v1 = add_numbers(10, 20)
    v2 = add_numbers(30, 40)
    return v1 + v2
'''
        )

        # 1. Ingest
        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, repo_name)

        # 2. Parse
        orchestrator = ParsingOrchestrator([PythonAstParser()])
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        # 3. Resolve
        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        # 4. Persist to Live Neo4j
        writer = GraphWriter(live_repository, batch_size=100)
        result = writer.persist_snapshot(graph, manifest)

        assert result.status == SnapshotStatus.COMPLETED
        assert result.snapshot_id == manifest.snapshot_id
        assert result.nodes_created >= 4
        assert result.relationships_created >= 5

        # 5. Query Live Neo4j with GraphReader
        reader = GraphReader(live_repository)
        snapshot_info = reader.get_snapshot(manifest.snapshot_id)
        assert snapshot_info is not None
        assert snapshot_info.status == SnapshotStatus.COMPLETED
        assert snapshot_info.node_count == result.nodes_created

        # 6. Verify Multiple Call Sites Preserved in Live Neo4j
        # run_calculation calls add_numbers twice (lines 6 and 7). Both edges must exist in Neo4j!
        calls_records = live_repository.execute_read(
            """
            MATCH (caller:Function)-[r:CALLS]->(callee:Function)
            WHERE r.snapshot_id = $snapshot_id AND callee.name = 'add_numbers'
            RETURN r.id AS rel_id, r.start_line AS line
            ORDER BY r.start_line ASC
            """,
            {"snapshot_id": manifest.snapshot_id},
        )
        assert len(calls_records) == 2
        lines = [r["line"] for r in calls_records]
        assert lines == [5, 6]
        rel_ids = [r["rel_id"] for r in calls_records]
        assert rel_ids[0] != rel_ids[1]  # Distinct individual relationship IDs!

        # 7. Verify Idempotent Ingestion (Repeated write does not duplicate nodes/edges)
        second_result = writer.persist_snapshot(graph, manifest)
        assert second_result.status == SnapshotStatus.COMPLETED

        # Check total nodes for this snapshot did not double
        node_count_rec = live_repository.execute_read(
            "MATCH (n) WHERE n.snapshot_id = $snapshot_id RETURN count(n) AS cnt",
            {"snapshot_id": manifest.snapshot_id},
        )
        assert node_count_rec[0]["cnt"] == result.nodes_created

        # 8. Test GraphReader Traversal APIs
        classes_and_funcs = reader.get_classes_and_functions(manifest.snapshot_id)
        names = {item.name for item in classes_and_funcs}
        assert "CalculatorBase" in names
        assert "AdvancedCalculator" in names
        assert "add_numbers" in names
        assert "run_calculation" in names

        # Incoming callers: add_numbers should have callers from run_calculation
        add_numbers_id = next(item.id for item in classes_and_funcs if item.name == "add_numbers")
        callers = reader.find_incoming_callers(add_numbers_id, manifest.snapshot_id)
        assert len(callers) == 2
        assert all(c.caller_name == "run_calculation" for c in callers)

        # Relationship evidence
        rel_evidence = reader.get_relationship_evidence(rel_ids[0])
        assert rel_evidence is not None
        assert rel_evidence.source_file == "service.py"
        assert rel_evidence.start_line == 5
        assert rel_evidence.relationship_type == "CALLS"

        # Safe Scoped Cleanup (Never broad destructive queries!)
        live_repository.execute_write(
            "MATCH (n) WHERE n.snapshot_id = $snapshot_id DETACH DELETE n",
            {"snapshot_id": manifest.snapshot_id},
        )
        live_repository.execute_write(
            "MATCH (r:Repository {id: $repo_id}) DETACH DELETE r",
            {"repo_id": f"repo:{repo_name}"},
        )

    @skip_if_no_neo4j
    def test_live_snapshot_versioning_and_isolation(
        self,
        tmp_path: Path,
        live_repository,
        live_schema,
    ):
        """
        Verifies that multiple snapshots for the same repository can be ingested
        and remain strictly isolated without cross-snapshot relationship contamination.
        """
        run_uuid = uuid.uuid4().hex[:8]
        repo_name = f"versioned_repo_{run_uuid}"
        repo_dir = tmp_path / repo_name
        repo_dir.mkdir()

        # Version 1 of file
        file_path = repo_dir / "calc.py"
        file_path.write_text("def compute():\n    return 42\n")

        ingestion = IngestionService()
        manifest_v1 = ingestion.ingest_directory(repo_dir, repo_name)
        orchestrator = ParsingOrchestrator([PythonAstParser()])
        extraction_v1 = orchestrator.parse_snapshot(manifest_v1, repo_dir)
        builder = RelationshipBuilder()
        graph_v1 = builder.build_snapshot_graph(extraction_v1)

        writer = GraphWriter(live_repository)
        res_v1 = writer.persist_snapshot(graph_v1, manifest_v1)
        assert res_v1.status == SnapshotStatus.COMPLETED

        # Version 2 of file: modified code
        file_path.write_text("def compute():\n    return 100\n\ndef extra():\n    return True\n")
        manifest_v2 = ingestion.ingest_directory(repo_dir, repo_name)
        assert manifest_v1.snapshot_id != manifest_v2.snapshot_id
        extraction_v2 = orchestrator.parse_snapshot(manifest_v2, repo_dir)
        graph_v2 = builder.build_snapshot_graph(extraction_v2)

        res_v2 = writer.persist_snapshot(graph_v2, manifest_v2)
        assert res_v2.status == SnapshotStatus.COMPLETED

        reader = GraphReader(live_repository)
        snapshots = reader.list_snapshots(f"repo:{repo_name}")
        assert len(snapshots) == 2
        snap_ids = {s.snapshot_id for s in snapshots}
        assert manifest_v1.snapshot_id in snap_ids
        assert manifest_v2.snapshot_id in snap_ids

        # Verify isolation: V1 has 1 function, V2 has 2 functions
        funcs_v1 = [f for f in reader.get_classes_and_functions(manifest_v1.snapshot_id) if f.label == "Function"]
        funcs_v2 = [f for f in reader.get_classes_and_functions(manifest_v2.snapshot_id) if f.label == "Function"]
        assert len(funcs_v1) == 1
        assert len(funcs_v2) == 2

        # Scoped Cleanup
        for s_id in (manifest_v1.snapshot_id, manifest_v2.snapshot_id):
            live_repository.execute_write(
                "MATCH (n) WHERE n.snapshot_id = $snapshot_id DETACH DELETE n",
                {"snapshot_id": s_id},
            )
        live_repository.execute_write(
            "MATCH (r:Repository {id: $repo_id}) DETACH DELETE r",
            {"repo_id": f"repo:{repo_name}"},
        )

    @skip_if_no_neo4j
    def test_live_same_line_and_nested_calls_preserve_identity(
        self,
        tmp_path: Path,
        live_repository,
        live_schema,
    ):
        """
        Verifies that multiple call sites on the same line and nested call sites
        are persisted as distinct CALLS edges with exact coordinates and unique identities
        without colliding or silently dropping edges.
        """
        run_uuid = uuid.uuid4().hex[:8]
        repo_name = f"calls_repo_{run_uuid}"
        repo_dir = tmp_path / repo_name
        repo_dir.mkdir()

        code_file = repo_dir / "math_ops.py"
        code_file.write_text(
            "def double(x):\n"
            "    return x * 2\n"
            "\n"
            "def compute():\n"
            "    val = double(1) + double(2)\n"
            "    nested = double(double(3))\n"
            "    return val + nested\n"
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, repo_name)
        orchestrator = ParsingOrchestrator([PythonAstParser()])
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)
        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        writer = GraphWriter(live_repository)
        res = writer.persist_snapshot(graph, manifest)
        assert res.status == SnapshotStatus.COMPLETED

        reader = GraphReader(live_repository)

        # Retrieve callers to 'double'
        double_id = f"func:{manifest.snapshot_id}:math_ops.py:double"
        callers = reader.find_incoming_callers(double_id, manifest.snapshot_id)

        # There should be exactly 4 call sites from compute -> double
        assert len(callers) == 4
        call_ids = {c.relationship_id for c in callers}
        assert len(call_ids) == 4  # All 4 IDs are strictly distinct

        # Group by line
        line_5_calls = [c for c in callers if c.call_site_line == 5]
        assert len(line_5_calls) == 2
        # Verify same-line calls have distinct start_column
        assert line_5_calls[0].call_site_column != line_5_calls[1].call_site_column

        # Verify evidence retrieves proper column info
        for c in callers:
            ev = reader.get_relationship_evidence(c.relationship_id)
            assert ev is not None
            assert ev.start_line in (5, 6)
            assert ev.start_column is not None

        # Scoped Cleanup
        live_repository.execute_write(
            "MATCH (n) WHERE n.snapshot_id = $snapshot_id DETACH DELETE n",
            {"snapshot_id": manifest.snapshot_id},
        )
        live_repository.execute_write(
            "MATCH (r:Repository {id: $repo_id}) DETACH DELETE r",
            {"repo_id": f"repo:{repo_name}"},
        )

    @skip_if_no_neo4j
    def test_live_failed_snapshot_hidden_and_retry_lifecycle(
        self,
        tmp_path: Path,
        live_repository,
        live_schema,
    ):
        """
        Verifies snapshot consistency:
        1. Completed snapshot v1 is fully readable.
        2. Snapshot v2 marked FAILED/STAGING exposes 0 nodes/relationships to GraphReader.
        3. Snapshot v1 remains intact and unmodified.
        4. Retrying snapshot v2 sets COMPLETED and clears error_message.
        5. Snapshot v2 becomes fully readable.
        """
        run_uuid = uuid.uuid4().hex[:8]
        repo_name = f"lifecycle_repo_{run_uuid}"
        repo_dir = tmp_path / repo_name
        repo_dir.mkdir()

        # Step 1: Ingest and persist Snapshot 1 (successful)
        file1 = repo_dir / "mod.py"
        file1.write_text("def base_fn():\n    return 1\n")

        ingestion = IngestionService()
        manifest_1 = ingestion.ingest_directory(repo_dir, repo_name)
        orchestrator = ParsingOrchestrator([PythonAstParser()])
        extraction_1 = orchestrator.parse_snapshot(manifest_1, repo_dir)
        builder = RelationshipBuilder()
        graph_1 = builder.build_snapshot_graph(extraction_1)

        writer = GraphWriter(live_repository)
        res_1 = writer.persist_snapshot(graph_1, manifest_1)
        assert res_1.status == SnapshotStatus.COMPLETED

        reader = GraphReader(live_repository)
        v1_nodes = reader.get_classes_and_functions(manifest_1.snapshot_id)
        assert len(v1_nodes) == 1

        # Step 2: Create Snapshot 2 and simulate failure
        file1.write_text("def base_fn():\n    return 1\n\ndef new_fn():\n    return 2\n")
        manifest_2 = ingestion.ingest_directory(repo_dir, repo_name)
        extraction_2 = orchestrator.parse_snapshot(manifest_2, repo_dir)
        graph_2 = builder.build_snapshot_graph(extraction_2)

        # Stage it and mark as failed
        writer._stage_snapshot(
            repository_id=f"repo:{repo_name}",
            repository_name=repo_name,
            snapshot_id=manifest_2.snapshot_id,
            content_hash=manifest_2.content_hash,
            created_at=manifest_2.created_at.isoformat(),
        )
        writer._fail_snapshot(
            snapshot_id=manifest_2.snapshot_id,
            error_message="Simulated parsing pipeline timeout error",
            updated_at="2026-11-09T12:00:00Z",
        )

        # Step 3: Verify that GraphReader returns ZERO entities for failed snapshot
        v2_nodes = reader.get_classes_and_functions(manifest_2.snapshot_id)
        assert len(v2_nodes) == 0
        v2_metrics = reader.count_nodes_and_relationships(manifest_2.snapshot_id)
        assert v2_metrics.total_nodes == 0
        assert v2_metrics.total_relationships == 0

        # Verify snapshot metadata still records failure
        snap_rec = reader.get_snapshot(manifest_2.snapshot_id)
        assert snap_rec is not None
        assert snap_rec.status == SnapshotStatus.FAILED
        assert snap_rec.error_message == "Simulated parsing pipeline timeout error"

        # Step 4: Verify snapshot 1 is still intact and completely unaffected
        v1_nodes_still = reader.get_classes_and_functions(manifest_1.snapshot_id)
        assert len(v1_nodes_still) == 1

        # Step 5: Retry snapshot 2 successfully
        res_2_retry = writer.persist_snapshot(graph_2, manifest_2)
        assert res_2_retry.status == SnapshotStatus.COMPLETED

        # Verify error_message is cleared and status is completed
        snap_rec_retried = reader.get_snapshot(manifest_2.snapshot_id)
        assert snap_rec_retried.status == SnapshotStatus.COMPLETED
        assert snap_rec_retried.error_message is None

        # Verify entities for snapshot 2 are now accessible
        v2_nodes_retried = reader.get_classes_and_functions(manifest_2.snapshot_id)
        assert len(v2_nodes_retried) == 2

        # Scoped Cleanup
        for s_id in (manifest_1.snapshot_id, manifest_2.snapshot_id):
            live_repository.execute_write(
                "MATCH (n) WHERE n.snapshot_id = $snapshot_id DETACH DELETE n",
                {"snapshot_id": s_id},
            )
        live_repository.execute_write(
            "MATCH (r:Repository {id: $repo_id}) DETACH DELETE r",
            {"repo_id": f"repo:{repo_name}"},
        )

    @skip_if_no_neo4j
    def test_live_relationship_uniqueness_constraint_rejects_duplicates(
        self,
        live_repository,
        live_schema,
    ):
        """
        Verifies that relationship property uniqueness constraints are actively
        enforced by Neo4j Community Edition, rejecting duplicate relationship IDs.
        """
        result = live_repository.execute_read("SHOW CONSTRAINTS")
        constraint_names = {rec.get("name") for rec in result}
        assert "constraint_rel_calls_id" in constraint_names
        assert "constraint_rel_imports_id" in constraint_names
        assert "constraint_rel_extends_id" in constraint_names

        run_uuid = uuid.uuid4().hex[:8]
        fn1_id = f"func:test_{run_uuid}_a"
        fn2_id = f"func:test_{run_uuid}_b"
        rel_id = f"rel:test_{run_uuid}_calls"

        live_repository.execute_write(
            "CREATE (a:Function {id: $id1}), (b:Function {id: $id2})",
            {"id1": fn1_id, "id2": fn2_id},
        )

        try:
            # First relationship creation succeeds
            live_repository.execute_write(
                "MATCH (a:Function {id: $id1}), (b:Function {id: $id2}) "
                "CREATE (a)-[:CALLS {id: $rel_id, line: 10}]->(b)",
                {"id1": fn1_id, "id2": fn2_id, "rel_id": rel_id},
            )

            # Second relationship creation with identical ID must be rejected by the DB engine
            with pytest.raises(GraphConstraintError, match="Schema constraint violation"):
                live_repository.execute_write(
                    "MATCH (a:Function {id: $id1}), (b:Function {id: $id2}) "
                    "CREATE (a)-[:CALLS {id: $rel_id, line: 20}]->(b)",
                    {"id1": fn1_id, "id2": fn2_id, "rel_id": rel_id},
                )
        finally:
            # Scoped cleanup
            live_repository.execute_write(
                "MATCH (n) WHERE n.id IN [$id1, $id2] DETACH DELETE n",
                {"id1": fn1_id, "id2": fn2_id},
            )

    @skip_if_no_neo4j
    def test_live_repeated_and_concurrent_persistence_idempotency(
        self,
        tmp_path: Path,
        live_repository,
        live_schema,
    ):
        """
        Verifies that repeated and concurrent snapshot persistence operations
        are completely idempotent and maintain atomic consistency without duplicate nodes/edges.
        """
        import concurrent.futures

        run_uuid = uuid.uuid4().hex[:8]
        repo_name = f"concurrency_repo_{run_uuid}"
        repo_dir = tmp_path / repo_name
        repo_dir.mkdir()

        code_file = repo_dir / "worker.py"
        code_file.write_text(
            "def task_a():\n"
            "    return 1\n"
            "\n"
            "def task_b():\n"
            "    return task_a()\n"
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, repo_name)
        orchestrator = ParsingOrchestrator([PythonAstParser()])
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)
        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        writer = GraphWriter(live_repository)

        # 1. Repeated sequential persistence test
        res1 = writer.persist_snapshot(graph, manifest)
        assert res1.status == SnapshotStatus.COMPLETED
        res2 = writer.persist_snapshot(graph, manifest)
        assert res2.status == SnapshotStatus.COMPLETED

        reader = GraphReader(live_repository)
        metrics1 = reader.count_nodes_and_relationships(manifest.snapshot_id)
        assert metrics1.total_nodes == 3  # SourceFile + 2 Functions
        assert metrics1.total_relationships == 3  # CONTAINS, DEFINES, CALLS

        # 2. Concurrent persistence test (3 concurrent threads writing the exact same snapshot)
        def run_persist():
            w = GraphWriter(live_repository)
            return w.persist_snapshot(graph, manifest)

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(run_persist) for _ in range(3)]
            results = [f.result() for f in futures]

        for r in results:
            assert r.status == SnapshotStatus.COMPLETED

        metrics2 = reader.count_nodes_and_relationships(manifest.snapshot_id)
        assert metrics2.total_nodes == 3
        assert metrics2.total_relationships == 3

        # Scoped Cleanup
        live_repository.execute_write(
            "MATCH (n) WHERE n.snapshot_id = $snapshot_id DETACH DELETE n",
            {"snapshot_id": manifest.snapshot_id},
        )
        live_repository.execute_write(
            "MATCH (r:Repository {id: $repo_id}) DETACH DELETE r",
            {"repo_id": f"repo:{repo_name}"},
        )
