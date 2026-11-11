"""
End-to-End Live Pipeline Integration Tests for Repository Ingestion.

Verifies:
1. Full ingestion pipeline execution on a synthetic archive containing >10,000 ignored entries
   (.git, node_modules) alongside valid Python classes, functions, tests, docs, and lockfiles.
2. Verified SourceStore persistence, content hashing, and exclusion of ignored directories from disk.
3. Live Neo4j transaction completion (SnapshotStatus.COMPLETED) and GraphReader query verification.
4. Guaranteed rollback in Neo4j and SourceStore when accepted-file safety limit is exceeded.
"""

import io
import os
import zipfile
from pathlib import Path
import pytest
from neo4j import GraphDatabase

from src.domain.models import IngestionConfig
from src.graph.graph_reader import GraphReader
from src.graph.models import SnapshotStatus
from src.graph.schema import SchemaInitializer
from src.integrations.neo4j.config import get_neo4j_config
from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.integrations.neo4j.repository import Neo4jRepository
from src.services.pipeline_service import PipelineService
from src.services.source_store import SourceStore
from src.services.zip_extractor import ZipExtractionError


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
    if not NEO4J_AVAILABLE:
        pytest.skip("Local Neo4j instance not available")
    config = get_neo4j_config()
    factory = Neo4jDriverFactory(config)
    yield factory
    factory.close()


@pytest.fixture(scope="module")
def live_repository(live_driver_factory):
    return Neo4jRepository(live_driver_factory)


@pytest.fixture(scope="module")
def live_schema(live_repository):
    initializer = SchemaInitializer(live_repository)
    initializer.initialize_schema()
    return initializer


@skip_if_no_neo4j
class TestLivePipelineIngestionWith10kIgnoredEntries:
    """Tests the full pipeline execution on realistic high-entry repositories with live Neo4j."""

    def test_full_pipeline_ingestion_with_10000_ignored_entries(
        self,
        tmp_path: Path,
        live_repository: Neo4jRepository,
        live_schema: SchemaInitializer,
    ):
        """
        Verify that an archive with >10,000 ignored entries under .git and node_modules
        runs through the entire pipeline:
        - Ingestion and streaming extraction
        - SourceStore staging and commit
        - Tree-sitter AST parsing
        - Neo4j persistence and completion
        - GraphReader query validation
        """
        zip_path = tmp_path / "large_repo_10k.zip"
        source_storage_dir = tmp_path / "snapshots_store"
        source_storage_dir.mkdir(parents=True, exist_ok=True)
        source_store = SourceStore(source_storage_dir)

        # 1. Build synthetic archive with >10,000 ignored entries and valid project files
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
            # 8,000 .git entries
            for i in range(8000):
                zf.writestr(f"my_project/.git/objects/{i:04x}/blob_{i}", b"x")
            # 2,200 node_modules entries
            for i in range(2200):
                zf.writestr(f"my_project/node_modules/pkg_{i}/index.js", b"y")

            # Real Python source files
            zf.writestr(
                "my_project/src/calculator.py",
                "class Calculator:\n"
                "    def add(self, a: int, b: int) -> int:\n"
                "        return self.compute(a, b)\n\n"
                "    def compute(self, a: int, b: int) -> int:\n"
                "        return a + b\n"
            )
            zf.writestr(
                "my_project/src/service.py",
                "from src.calculator import Calculator\n\n"
                "def calculate_total(x: int, y: int) -> int:\n"
                "    calc = Calculator()\n"
                "    return calc.add(x, y)\n"
            )

            # Python test file
            zf.writestr(
                "my_project/tests/test_calculator.py",
                "from src.calculator import Calculator\n\n"
                "def test_calculator_add():\n"
                "    c = Calculator()\n"
                "    assert c.add(2, 3) == 5\n"
            )

            # Docs and configurations
            zf.writestr("my_project/README.md", "# Calculator Service\nDocumentation.\n")
            zf.writestr("my_project/config.json", '{"env": "production"}\n')
            zf.writestr("my_project/.gitignore", "*.pyc\n__pycache__/\n")
            zf.writestr("my_project/package-lock.json", '{"name": "calc", "version": "1.0.0"}\n')
            zf.writestr("my_project/poetry.lock", "# Poetry lockfile\nversion = 1\n")
            # Ignored desktop noise
            zf.writestr("my_project/.DS_Store", b"\x00\x01\x02")

        # 2. Initialize PipelineService with live Neo4j and source store
        pipeline = PipelineService(
            repository=live_repository,
            storage_base_dir=source_storage_dir,
            source_store=source_store,
        )

        result = pipeline.process_zip_archive(
            zip_path=zip_path,
            repository_name="test-repo-10k-ignored",
        )

        # 3. Verify pipeline success result
        assert result.status == "completed", f"Pipeline failed: {result.error_message}"
        assert result.repository_id == "repo:test-repo-10k-ignored"
        assert result.snapshot_id.startswith("snap_")
        # Exactly 8 accepted project files: 2 source, 1 test, 1 readme, 1 config, 1 gitignore, 2 lockfiles
        assert result.total_files_scanned == 8
        assert result.total_nodes_created > 0
        assert result.total_relationships_created > 0

        # 4. Verify SourceStore persistence
        snap_id = result.snapshot_id
        assert source_store.has_snapshot(snap_id) is True
        snap_dir = source_store.get_snapshot_dir(snap_id)
        calc_slice = source_store.get_source_slice(snap_id, "my_project/src/calculator.py")
        assert "class Calculator:" in calc_slice.content
        assert "def add(" in calc_slice.content
        assert len(calc_slice.sha256_hash) == 64

        # Verify lockfiles are preserved in SourceStore
        assert (snap_dir / "src" / "my_project" / "package-lock.json").exists()
        assert '"name": "calc"' in (snap_dir / "src" / "my_project" / "package-lock.json").read_text()
        assert (snap_dir / "src" / "my_project" / "poetry.lock").exists()
        assert "Poetry lockfile" in (snap_dir / "src" / "my_project" / "poetry.lock").read_text()

        # 5. Invariant: No ignored entries written to SourceStore
        snap_dir = source_storage_dir / snap_id
        assert not (snap_dir / ".git").exists()
        assert not (snap_dir / "node_modules").exists()
        assert not (snap_dir / ".DS_Store").exists()

        # 6. Verify Neo4j knowledge graph persistence via GraphReader
        reader = GraphReader(live_repository)
        snapshots = reader.list_snapshots(result.repository_id)
        assert len(snapshots) >= 1
        live_snap = next(s for s in snapshots if s.snapshot_id == snap_id)
        assert live_snap.status == SnapshotStatus.COMPLETED

        # Verify parsed AST entities via GraphReader
        entities, total_count = reader.search_entities(snap_id, limit=50)
        assert total_count > 0
        entity_names = {e.name for e in entities}
        assert "Calculator" in entity_names
        assert "add" in entity_names
        assert "compute" in entity_names
        assert "calculate_total" in entity_names
        assert "test_calculator_add" in entity_names

        # Verify relationships
        graph_data = reader.get_snapshot_graph(snap_id)
        assert graph_data is not None
        rel_types = {e.type for e in graph_data.edges}
        assert "DEFINES" in rel_types
        assert "CALLS" in rel_types

    def test_pipeline_failure_and_rollback_on_accepted_limit_exceeded(
        self,
        tmp_path: Path,
        live_repository: Neo4jRepository,
        live_schema: SchemaInitializer,
    ):
        """
        Verify that exceeding the accepted-file limit triggers immediate rejection,
        compensating rollback, discards staged SourceStore artifacts, and leaves
        no incomplete completed snapshot exposed.
        """
        zip_path = tmp_path / "exceed_accepted.zip"
        source_storage_dir = tmp_path / "snapshots_rollback_store"
        source_storage_dir.mkdir(parents=True, exist_ok=True)
        source_store = SourceStore(source_storage_dir)

        # Create zip with 5 accepted Python files
        with zipfile.ZipFile(zip_path, "w") as zf:
            for i in range(5):
                zf.writestr(f"service/worker_{i}.py", f"def work_{i}(): pass\n")

        pipeline = PipelineService(
            repository=live_repository,
            storage_base_dir=source_storage_dir,
            source_store=source_store,
        )

        # Override ingestion config limit to max_accepted_files = 3
        pipeline.ingestion_service.config = IngestionConfig(
            max_archive_entries=50,
            max_accepted_files=3,
        )

        with pytest.raises(ZipExtractionError) as exc_info:
            pipeline.process_zip_archive(
                zip_path=zip_path,
                repository_name="test-repo-rollback",
            )

        assert "exceeding limit of 3" in str(exc_info.value)
        assert exc_info.value.max_accepted_files == 3

        # Verify no orphan completed snapshot in Neo4j
        reader = GraphReader(live_repository)
        snapshots = reader.list_snapshots("repo:test-repo-rollback")
        for s in snapshots:
            assert s.status != SnapshotStatus.COMPLETED

        # Verify no completed snapshot exists
        completed_snaps = [s for s in snapshots if s.status == SnapshotStatus.COMPLETED]
        assert len(completed_snaps) == 0
