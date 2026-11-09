"""
Knowledge Graph batch persistence engine for GraphTrace AI.

Coordinates the idempotent persistence of ResolvedSnapshotGraph models into
Neo4j Community Edition using UNWIND batching and strict transaction lifecycle management.
"""

import json
import logging
import time
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from src.domain.models import SnapshotManifest
from src.resolution.models import (
    ResolvedSnapshotGraph,
    ExtractedRelationship,
    RelationshipType,
    ResolutionStatus,
)
from src.parsers.models import (
    ExtractedClass,
    ExtractedFunction,
    ExtractedMethod,
    ParsedFileResult,
)
from src.graph.models import (
    NodeLabel,
    SnapshotStatus,
    PersistenceResult,
)
from src.graph.schema import validate_node_label, validate_relationship_type
from src.graph import queries
from src.integrations.neo4j.repository import Neo4jRepository
from src.integrations.neo4j.driver import GraphError

logger = logging.getLogger(__name__)


class GraphWriter:
    """
    Orchestrates batch persistence of snapshot graphs into Neo4j.
    """

    def __init__(self, repository: Neo4jRepository, batch_size: int = 1000):
        """
        Args:
            repository: Neo4j transactional repository instance.
            batch_size: Maximum records per UNWIND batch.
        """
        self.repository = repository
        self.batch_size = max(1, batch_size)

    def persist_snapshot(
        self,
        snapshot_graph: ResolvedSnapshotGraph,
        manifest: SnapshotManifest,
        mark_completed: bool = True,
    ) -> PersistenceResult:
        """
        Persists a complete ResolvedSnapshotGraph into Neo4j following the
        STAGING -> NODES -> RELATIONSHIPS -> VALIDATE -> COMPLETED lifecycle.

        Args:
            snapshot_graph: Resolved snapshot graph from Task 3.
            manifest: Snapshot manifest from Task 1.
            mark_completed: If True, marks snapshot COMPLETED immediately. If False,
                            leaves snapshot in STAGING status for coordinated
                            external persistence (e.g. source file promotion).

        Returns:
            PersistenceResult containing counts and status.
        """
        start_time = time.perf_counter()
        snapshot_id = snapshot_graph.snapshot_id
        repository_id = f"repo:{manifest.repository_name}"
        now_iso = datetime.now(timezone.utc).isoformat()

        logger.info("Beginning persistence for snapshot '%s' (repo '%s', mark_completed=%s).", snapshot_id, repository_id, mark_completed)

        try:
            # 1. Stage Repository and Snapshot nodes
            self._stage_snapshot(
                repository_id=repository_id,
                repository_name=manifest.repository_name,
                snapshot_id=snapshot_id,
                content_hash=manifest.content_hash,
                created_at=now_iso,
            )

            # 2. Persist Nodes in Batches
            total_nodes_created = self._persist_all_nodes(snapshot_graph, manifest)

            # 3. Persist Relationships and Unresolved References
            total_rels_created, unresolved_count = self._persist_all_relationships(snapshot_graph)

            # 4. Mark Snapshot as Completed (only if requested)
            duration_ms = (time.perf_counter() - start_time) * 1000
            if mark_completed:
                self.complete_snapshot(
                    snapshot_id=snapshot_id,
                    node_count=total_nodes_created,
                    rel_count=total_rels_created,
                    unresolved_count=unresolved_count,
                    updated_at=datetime.now(timezone.utc).isoformat(),
                )

            logger.info(
                "Successfully persisted snapshot '%s' in %.2fms (%d nodes, %d rels, %d unresolved, completed=%s).",
                snapshot_id,
                duration_ms,
                total_nodes_created,
                total_rels_created,
                unresolved_count,
                mark_completed,
            )

            return PersistenceResult(
                snapshot_id=snapshot_id,
                repository_id=repository_id,
                status=SnapshotStatus.COMPLETED if mark_completed else SnapshotStatus.STAGING,
                nodes_created=total_nodes_created,
                relationships_created=total_rels_created,
                unresolved_relationships_recorded=unresolved_count,
                duration_ms=duration_ms,
            )

        except Exception as e:
            duration_ms = (time.perf_counter() - start_time) * 1000
            error_msg = str(e)
            logger.error("Failed persisting snapshot '%s': %s", snapshot_id, error_msg, exc_info=True)

            # Record failure in snapshot node so partial data is not presented as completed
            try:
                self.fail_snapshot(
                    snapshot_id=snapshot_id,
                    error_message=error_msg,
                    updated_at=datetime.now(timezone.utc).isoformat(),
                )
            except Exception as fail_err:
                logger.error("Could not record failure status for snapshot '%s': %s", snapshot_id, fail_err)

            return PersistenceResult(
                snapshot_id=snapshot_id,
                repository_id=repository_id,
                status=SnapshotStatus.FAILED,
                nodes_created=0,
                relationships_created=0,
                unresolved_relationships_recorded=0,
                duration_ms=duration_ms,
                error_message=error_msg,
            )

    def complete_snapshot(
        self,
        snapshot_id: str,
        node_count: int,
        rel_count: int,
        unresolved_count: int,
        updated_at: Optional[str] = None,
    ) -> None:
        """Mark snapshot as COMPLETED with verified counts."""
        self.repository.execute_write(
            queries.UPDATE_SNAPSHOT_COMPLETION,
            {
                "snapshot_id": snapshot_id,
                "status": SnapshotStatus.COMPLETED.value,
                "node_count": node_count,
                "relationship_count": rel_count,
                "unresolved_count": unresolved_count,
                "updated_at": updated_at or datetime.now(timezone.utc).isoformat(),
                "error_message": None,
            },
        )

    def fail_snapshot(
        self,
        snapshot_id: str,
        error_message: str,
        updated_at: Optional[str] = None,
    ) -> None:
        """Mark snapshot as FAILED with error details."""
        self.repository.execute_write(
            queries.UPDATE_SNAPSHOT_COMPLETION,
            {
                "snapshot_id": snapshot_id,
                "status": SnapshotStatus.FAILED.value,
                "node_count": 0,
                "relationship_count": 0,
                "unresolved_count": 0,
                "updated_at": updated_at or datetime.now(timezone.utc).isoformat(),
                "error_message": error_message,
            },
        )

    # Aliases for backward compatibility
    _complete_snapshot = complete_snapshot
    _fail_snapshot = fail_snapshot

    def _stage_snapshot(
        self,
        repository_id: str,
        repository_name: str,
        snapshot_id: str,
        content_hash: str,
        created_at: str,
    ) -> None:
        """Create/merge Repository and Snapshot nodes in STAGING status."""
        self.repository.execute_write(
            queries.MERGE_REPOSITORY,
            {
                "repository_id": repository_id,
                "name": repository_name,
                "created_at": created_at,
            },
        )
        self.repository.execute_write(
            queries.MERGE_SNAPSHOT,
            {
                "snapshot_id": snapshot_id,
                "repository_id": repository_id,
                "repository_name": repository_name,
                "content_hash": content_hash,
                "status": SnapshotStatus.STAGING.value,
                "created_at": created_at,
                "updated_at": created_at,
            },
        )
        self.repository.execute_write(
            queries.LINK_SNAPSHOT_REPOSITORY,
            {
                "repository_id": repository_id,
                "snapshot_id": snapshot_id,
                "rel_id": f"rel:{snapshot_id}:repo_contains_snapshot",
                "created_at": created_at,
            },
        )

    def _complete_snapshot(
        self,
        snapshot_id: str,
        node_count: int,
        rel_count: int,
        unresolved_count: int,
        updated_at: str,
    ) -> None:
        """Mark snapshot as COMPLETED with verified counts."""
        self.repository.execute_write(
            queries.UPDATE_SNAPSHOT_COMPLETION,
            {
                "snapshot_id": snapshot_id,
                "status": SnapshotStatus.COMPLETED.value,
                "node_count": node_count,
                "relationship_count": rel_count,
                "unresolved_count": unresolved_count,
                "updated_at": updated_at,
                "error_message": None,
            },
        )

    def _fail_snapshot(self, snapshot_id: str, error_message: str, updated_at: str) -> None:
        """Mark snapshot as FAILED with error details."""
        self.repository.execute_write(
            queries.UPDATE_SNAPSHOT_COMPLETION,
            {
                "snapshot_id": snapshot_id,
                "status": SnapshotStatus.FAILED.value,
                "node_count": 0,
                "relationship_count": 0,
                "unresolved_count": 0,
                "updated_at": updated_at,
                "error_message": error_message,
            },
        )

    def _persist_all_nodes(
        self,
        snapshot_graph: ResolvedSnapshotGraph,
        manifest: SnapshotManifest,
    ) -> int:
        """
        Persists SourceFile, Class, Function, and Method nodes in UNWIND batches.
        """
        snapshot_id = snapshot_graph.snapshot_id
        extraction = snapshot_graph.extraction_result
        total_created = 0

        # 1. SourceFile nodes
        file_batches: List[Dict[str, Any]] = []
        for file_entry in manifest.files:
            file_node_id = f"file:{snapshot_id}:{file_entry.relative_path}"
            file_batches.append({
                "id": file_node_id,
                "properties": {
                    "id": file_node_id,
                    "snapshot_id": snapshot_id,
                    "path": file_entry.relative_path,
                    "language": file_entry.classification.value,
                    "size_bytes": file_entry.size_bytes,
                    "loc": file_entry.line_count,
                    "content_hash": file_entry.sha256_hash,
                },
            })

        total_created += self._batch_unwind_nodes(NodeLabel.SOURCE_FILE.value, file_batches)

        # 2. Class nodes
        class_batches: List[Dict[str, Any]] = []
        if extraction:
            for parsed_file in extraction.files:
                for cls in parsed_file.classes:
                    class_batches.append({
                        "id": cls.entity_id,
                        "properties": {
                            "id": cls.entity_id,
                            "snapshot_id": snapshot_id,
                            "name": cls.name,
                            "qualified_name": cls.qualified_name,
                            "symbol_key": cls.symbol_key,
                            "file_path": parsed_file.relative_path,
                            "start_line": cls.start_line,
                            "end_line": cls.end_line,
                            "docstring": cls.docstring or "",
                        },
                    })
        total_created += self._batch_unwind_nodes(NodeLabel.CLASS.value, class_batches)

        # 3. Function nodes
        func_batches: List[Dict[str, Any]] = []
        if extraction:
            for parsed_file in extraction.files:
                for fn in parsed_file.functions:
                    func_batches.append({
                        "id": fn.entity_id,
                        "properties": {
                            "id": fn.entity_id,
                            "snapshot_id": snapshot_id,
                            "name": fn.name,
                            "qualified_name": fn.qualified_name,
                            "symbol_key": fn.symbol_key,
                            "file_path": parsed_file.relative_path,
                            "start_line": fn.start_line,
                            "end_line": fn.end_line,
                            "docstring": fn.docstring or "",
                            "is_async": fn.is_async,
                            "is_nested": fn.is_nested,
                        },
                    })
        total_created += self._batch_unwind_nodes(NodeLabel.FUNCTION.value, func_batches)

        # 4. Method nodes
        method_batches: List[Dict[str, Any]] = []
        if extraction:
            for parsed_file in extraction.files:
                for method in parsed_file.methods:
                    method_batches.append({
                        "id": method.entity_id,
                        "properties": {
                            "id": method.entity_id,
                            "snapshot_id": snapshot_id,
                            "name": method.name,
                            "qualified_name": method.qualified_name,
                            "symbol_key": method.symbol_key,
                            "file_path": parsed_file.relative_path,
                            "start_line": method.start_line,
                            "end_line": method.end_line,
                            "docstring": method.docstring or "",
                            "is_async": method.is_async,
                            "method_type": method.method_type if isinstance(method.method_type, str) else str(method.method_type),
                        },
                    })
        total_created += self._batch_unwind_nodes(NodeLabel.METHOD.value, method_batches)

        return total_created

    def _persist_all_relationships(
        self,
        snapshot_graph: ResolvedSnapshotGraph,
    ) -> tuple[int, int]:
        """
        Persists resolved relationships into Neo4j in UNWIND batches grouped by type.
        Records unresolved references separately on the snapshot node without creating
        fake/phantom nodes.

        Returns:
            Tuple of (persisted_relationships_count, unresolved_references_count).
        """
        snapshot_id = snapshot_graph.snapshot_id
        resolved_by_type: Dict[str, List[Dict[str, Any]]] = {}
        unresolved_references: List[Dict[str, Any]] = []

        for rel in snapshot_graph.relationships:
            # Check if this relationship has a valid resolved target entity
            if rel.target_entity_id is None:
                # Unresolved reference (e.g. UNRESOLVED_DYNAMIC or UNRESOLVED_EXTERNAL)
                unresolved_references.append({
                    "relationship_id": rel.relationship_id,
                    "source_entity_id": rel.source_entity_id,
                    "source_file": rel.source_file,
                    "start_line": rel.start_line,
                    "end_line": rel.end_line,
                    "start_column": rel.start_column or 0,
                    "end_column": rel.end_column or 0,
                    "relationship_type": rel.relationship_type.value,
                    "resolution_status": rel.resolution_status.value,
                    "relationship_nature": rel.relationship_nature.value,
                    "target_symbol_key": rel.target_symbol_key,
                    "confidence": rel.confidence,
                    "metadata": rel.metadata,
                })
                continue

            rel_type = rel.relationship_type.value
            if rel_type not in resolved_by_type:
                resolved_by_type[rel_type] = []

            resolved_by_type[rel_type].append({
                "id": rel.relationship_id,
                "source_id": rel.source_entity_id,
                "target_id": rel.target_entity_id,
                "properties": {
                    "id": rel.relationship_id,
                    "snapshot_id": snapshot_id,
                    "source_file": rel.source_file,
                    "start_line": rel.start_line,
                    "end_line": rel.end_line,
                    "start_column": rel.start_column or 0,
                    "end_column": rel.end_column or 0,
                    "extraction_method": rel.extraction_method,
                    "resolution_status": rel.resolution_status.value,
                    "relationship_nature": rel.relationship_nature.value,
                    "confidence": rel.confidence,
                    "source_symbol_key": rel.source_symbol_key or "",
                    "target_symbol_key": rel.target_symbol_key or "",
                },
            })

        total_rels_created = 0
        for rel_type, batch_items in resolved_by_type.items():
            query = queries.build_unwind_relationships_query(rel_type)
            for i in range(0, len(batch_items), self.batch_size):
                chunk = batch_items[i : i + self.batch_size]
                summary = self.repository.execute_batch_write(query, chunk)
                total_rels_created += len(chunk)

        # Store unresolved references as an inspectable property on the Snapshot node
        if unresolved_references:
            self.repository.execute_write(
                queries.RECORD_UNRESOLVED_REFERENCES,
                {
                    "snapshot_id": snapshot_id,
                    "unresolved_json": json.dumps(unresolved_references),
                },
            )

        return total_rels_created, len(unresolved_references)

    def _batch_unwind_nodes(self, label: str, items: List[Dict[str, Any]]) -> int:
        """Helper executing UNWIND node queries in chunks."""
        if not items:
            return 0
        query = queries.build_unwind_nodes_query(label)
        count = 0
        for i in range(0, len(items), self.batch_size):
            chunk = items[i : i + self.batch_size]
            self.repository.execute_batch_write(query, chunk)
            count += len(chunk)
        return count
