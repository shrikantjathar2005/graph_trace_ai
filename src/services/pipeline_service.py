"""
End-to-end ingestion pipeline orchestration service for GraphTrace AI.

Coordinates the complete transformation pipeline:
Archive Upload -> Ingestion -> Manifest -> Tree-sitter AST Parsing -> Entity Resolution ->
Relationship Building -> Neo4j Batch Persistence -> Snapshot Completion.
"""

from pathlib import Path
import tempfile
import time
import uuid
import logging
import shutil
from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, ConfigDict

from src.services.ingestion import IngestionService
from src.parsers.base import ParsingOrchestrator
from src.parsers.python.parser import PythonAstParser
from src.resolution.relationship_builder import RelationshipBuilder
from src.graph.graph_writer import GraphWriter
from src.graph.models import SnapshotStatus, PersistenceResult
from src.integrations.neo4j.repository import Neo4jRepository
from src.services.source_store import SourceStore
from src.services.zip_extractor import PathSecurityError, ZipExtractionError

logger = logging.getLogger(__name__)


class PipelineExecutionResult(BaseModel):
    """
    Detailed result of executing the end-to-end ingestion and persistence pipeline.

    Attributes:
        status: Final status ('completed' or 'failed').
        repository_id: Normalized repository identifier (e.g. 'repo:my_service').
        snapshot_id: Unique snapshot identifier.
        repository_name: Human-readable repository label.
        content_hash: SHA-256 reproducible content digest of repository files.
        total_files_scanned: Total files processed during extraction.
        total_nodes_created: Total nodes persisted into Neo4j.
        total_relationships_created: Total relationships persisted into Neo4j.
        duration_ms: Total elapsed execution time in milliseconds.
        error_message: Optional diagnostic error message if execution failed.
    """
    model_config = ConfigDict(frozen=True)

    status: str
    repository_id: str
    snapshot_id: str
    repository_name: str
    content_hash: str
    total_files_scanned: int
    total_nodes_created: int
    total_relationships_created: int
    duration_ms: float
    error_message: Optional[str] = None


class PipelineService:
    """
    Application service orchestrating repository ingestion, AST parsing,
    snapshot-wide entity resolution, and Neo4j graph persistence.
    """

    def __init__(
        self,
        repository: Neo4jRepository,
        storage_base_dir: Optional[Path] = None,
        source_store: Optional[SourceStore] = None,
        ingestion_service: Optional[IngestionService] = None,
    ):
        """
        Initialize PipelineService with database access and persistent source storage.

        Purpose:
            Set up the pipeline coordinator with required infrastructure dependencies.
        Arguments:
            repository: Neo4jRepository instance for transactional graph persistence.
            storage_base_dir: Base directory on local disk for temporary extraction staging.
            source_store: Optional SourceStore instance for persistent source-code storage.
            ingestion_service: Optional IngestionService instance with custom limits or configuration.
        Return Value:
            None.
        Exceptions Raised:
            None.
        Preconditions:
            repository must be initialized.
        Postconditions:
            PipelineService instance ready to process repository archives.
        """
        self.repository = repository
        self.storage_base_dir = storage_base_dir or (Path("data/snapshots")).resolve()
        self.storage_base_dir.mkdir(parents=True, exist_ok=True)
        self.source_store = source_store or SourceStore(self.storage_base_dir)
        self.ingestion_service = ingestion_service or IngestionService()
        self.orchestrator = ParsingOrchestrator([PythonAstParser()])
        self.relationship_builder = RelationshipBuilder()
        self.graph_writer = GraphWriter(repository)

    def process_zip_archive(
        self,
        zip_path: Path,
        repository_name: Optional[str] = None,
    ) -> PipelineExecutionResult:
        """
        Execute the complete ingestion and persistence pipeline for a repository ZIP archive.

        Purpose:
            Safely ingest, parse, resolve, and persist code graph artifacts from an uploaded ZIP.
        Arguments:
            zip_path: Path to the local ZIP archive.
            repository_name: Optional label for repository; defaults to zip file stem.
        Return Value:
            PipelineExecutionResult summarizing the outcome and created graph entities.
        Exceptions Raised:
            Exception: Re-raises critical unexpected failures after recording failed status.
        Preconditions:
            zip_path must exist and be readable. Target Neo4j instance must be accessible.
        Postconditions:
            On success, creates a completed snapshot in Neo4j. On failure, records failed status
            on the snapshot node, preserving previous completed snapshots without corruption.
        """
        start_time = time.perf_counter()
        repo_name = repository_name or zip_path.stem
        repo_id = f"repo:{repo_name}"
        snapshot_id = f"snap_{uuid.uuid4().hex[:12]}"

        logger.info(
            "Starting pipeline for repository '%s' (snapshot: %s) from '%s'",
            repo_name,
            snapshot_id,
            zip_path,
        )

        temp_extract_root = Path(tempfile.mkdtemp(prefix="gt_extract_"))

        try:
            # 1. Ingestion: Secure Extraction, Filtering, and Manifest Generation into temp root
            manifest, extract_target = self.ingestion_service.ingest_zip(
                zip_path=zip_path,
                repository_name=repo_name,
                storage_base_dir=temp_extract_root,
                snapshot_id=snapshot_id,
            )
            logger.info(
                "Ingestion complete: %d indexed files, content_hash: %s",
                manifest.indexed_files_count,
                manifest.content_hash,
            )

            # 2. Source Storage: Stage verified safe source files
            self.source_store.stage_snapshot(
                snapshot_id=snapshot_id,
                extract_target=extract_target,
                manifest=manifest,
            )

            # 3. Parsing: Tree-sitter AST Extraction
            extraction_result = self.orchestrator.parse_snapshot(
                manifest=manifest,
                repo_root=extract_target,
            )
            logger.info(
                "AST parsing complete: %d classes, %d functions, %d methods, %d calls",
                extraction_result.total_classes,
                extraction_result.total_functions,
                extraction_result.total_methods,
                extraction_result.total_calls,
            )

            # 4. Entity Resolution & Relationship Building
            snapshot_graph = self.relationship_builder.build_snapshot_graph(extraction_result)
            logger.info(
                "Relationship building complete: %d total relationships (%d deterministic, %d unresolved)",
                snapshot_graph.total_relationships,
                snapshot_graph.deterministic_relationships_count,
                snapshot_graph.unresolved_relationships_count,
            )

            # 5. Neo4j Knowledge Graph Batch Persistence (staged persistence, not yet marked completed)
            persist_res = self.graph_writer.persist_snapshot(
                snapshot_graph=snapshot_graph,
                manifest=manifest,
                mark_completed=False,
            )

            if persist_res.status == SnapshotStatus.FAILED:
                # Compensating cleanup on graph persistence failure
                self.source_store.discard_snapshot(snapshot_id)
                shutil.rmtree(temp_extract_root, ignore_errors=True)
                duration_ms = (time.perf_counter() - start_time) * 1000
                logger.error(
                    "Persistence failed for snapshot '%s': %s",
                    snapshot_id,
                    persist_res.error_message,
                )
                return PipelineExecutionResult(
                    status="failed",
                    repository_id=repo_id,
                    snapshot_id=snapshot_id,
                    repository_name=repo_name,
                    content_hash=manifest.content_hash,
                    total_files_scanned=manifest.total_files_scanned,
                    total_nodes_created=0,
                    total_relationships_created=0,
                    duration_ms=duration_ms,
                    error_message=persist_res.error_message,
                )

            # 6. Source Storage: Promote staged source storage to permanent
            self.source_store.commit_snapshot(snapshot_id)

            # 7. Verification Invariant: Ensure persistent source artifacts exist on disk before completing in Neo4j
            if not self.source_store.has_snapshot(snapshot_id):
                raise SourceStoreError(
                    f"Source store verification failed: artifacts missing for snapshot '{snapshot_id}'."
                )

            # 8. Mark Snapshot as COMPLETED in Neo4j (now both stores are verified and consistent!)
            self.graph_writer.complete_snapshot(
                snapshot_id=snapshot_id,
                node_count=persist_res.nodes_created,
                rel_count=persist_res.relationships_created,
                unresolved_count=persist_res.unresolved_relationships_recorded,
                updated_at=datetime.now(timezone.utc).isoformat(),
            )

            # 9. Static Test Intelligence Discovery (M2.6)
            try:
                from src.testing.test_intelligence_service import TestIntelligenceService
                test_service = TestIntelligenceService(
                    repository=self.repository,
                    source_store=self.source_store,
                )
                test_service.discover_and_persist_tests(
                    snapshot_id=snapshot_id,
                    parsed_files=list(extraction_result.files),
                    relationships=list(snapshot_graph.relationships),
                )
            except Exception as test_err:
                logger.warning("Test discovery encountered non-fatal notice for snapshot '%s': %s", snapshot_id, test_err)

            # 10. Clean up temporary extraction directory
            shutil.rmtree(temp_extract_root, ignore_errors=True)

            duration_ms = (time.perf_counter() - start_time) * 1000
            logger.info(
                "Pipeline completed successfully for snapshot '%s' in %.2f ms (source & graph verified)",
                snapshot_id,
                duration_ms,
            )
            return PipelineExecutionResult(
                status="completed",
                repository_id=repo_id,
                snapshot_id=snapshot_id,
                repository_name=repo_name,
                content_hash=manifest.content_hash,
                total_files_scanned=manifest.total_files_scanned,
                total_nodes_created=persist_res.nodes_created,
                total_relationships_created=persist_res.relationships_created,
                duration_ms=duration_ms,
                error_message=None,
            )

        except (ZipExtractionError, PathSecurityError) as e:
            duration_ms = (time.perf_counter() - start_time) * 1000
            err_msg = str(e)
            logger.warning("Ingestion security/extraction failure for snapshot '%s': %s", snapshot_id, err_msg)

            # Compensating rollback: mark snapshot as FAILED in Neo4j
            try:
                self.graph_writer.fail_snapshot(
                    snapshot_id=snapshot_id,
                    error_message=err_msg,
                    updated_at=datetime.now(timezone.utc).isoformat(),
                )
            except Exception as fail_err:
                logger.error("Could not record failure status in Neo4j for snapshot '%s': %s", snapshot_id, fail_err)

            # Compensating rollback: discard staged or partial source files
            try:
                self.source_store.discard_snapshot(snapshot_id)
            except Exception as discard_err:
                logger.error("Could not discard source store for snapshot '%s': %s", snapshot_id, discard_err)

            if "temp_extract_root" in locals() and temp_extract_root.exists():
                shutil.rmtree(temp_extract_root, ignore_errors=True)

            raise e

        except Exception as e:
            duration_ms = (time.perf_counter() - start_time) * 1000
            err_msg = str(e)
            logger.exception("Ingestion pipeline failed for snapshot '%s': %s", snapshot_id, err_msg)

            # Compensating rollback: mark snapshot as FAILED in Neo4j
            try:
                self.graph_writer.fail_snapshot(
                    snapshot_id=snapshot_id,
                    error_message=err_msg,
                    updated_at=datetime.now(timezone.utc).isoformat(),
                )
            except Exception as fail_err:
                logger.error("Could not record failure status in Neo4j for snapshot '%s': %s", snapshot_id, fail_err)

            # Compensating rollback: discard staged or partial source files
            try:
                self.source_store.discard_snapshot(snapshot_id)
            except Exception as discard_err:
                logger.error("Could not discard source store for snapshot '%s': %s", snapshot_id, discard_err)

            if "temp_extract_root" in locals() and temp_extract_root.exists():
                shutil.rmtree(temp_extract_root, ignore_errors=True)

            return PipelineExecutionResult(
                status="failed",
                repository_id=repo_id,
                snapshot_id=snapshot_id,
                repository_name=repo_name,
                content_hash="",
                total_files_scanned=0,
                total_nodes_created=0,
                total_relationships_created=0,
                duration_ms=duration_ms,
                error_message=err_msg,
            )
