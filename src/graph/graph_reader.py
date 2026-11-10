"""
Knowledge Graph retrieval and inspection engine for GraphTrace AI.

Provides high-level query methods for exploring snapshot hierarchies, callers,
dependencies, and provenance evidence stored in Neo4j.
"""

from typing import Any, Dict, List, Optional
import json
import logging

from src.graph.models import (
    GraphSnapshotInfo,
    RepositoryInfo,
    EntityGraphNode,
    EvidenceRelationship,
    CallerNode,
    DependencyEdge,
    GraphMetrics,
    GraphEdgeItem,
    SnapshotGraphData,
    SnapshotStatus,
)
from src.graph import queries
from src.integrations.neo4j.repository import Neo4jRepository

logger = logging.getLogger(__name__)


class GraphReader:
    """
    Read-only retrieval and traversal services over the Neo4j Knowledge Graph.
    """

    def __init__(self, repository: Neo4jRepository):
        self.repository = repository

    def list_snapshots(self, repository_id: str) -> List[GraphSnapshotInfo]:
        """
        List all ingested snapshots for a given repository.
        """
        records = self.repository.execute_read(
            queries.LIST_SNAPSHOTS_BY_REPO,
            {"repository_id": repository_id},
        )
        return [
            GraphSnapshotInfo(
                snapshot_id=rec["snapshot_id"],
                repository_id=rec["repository_id"],
                repository_name=rec["repository_name"],
                content_hash=rec["content_hash"],
                status=SnapshotStatus(rec["status"]),
                created_at=rec["created_at"],
                node_count=rec.get("node_count") or 0,
                relationship_count=rec.get("relationship_count") or 0,
                error_message=rec.get("error_message"),
            )
            for rec in records
        ]

    def get_snapshot(self, snapshot_id: str) -> Optional[GraphSnapshotInfo]:
        """
        Retrieve metadata for a specific snapshot.
        """
        records = self.repository.execute_read(
            queries.GET_SNAPSHOT_BY_ID,
            {"snapshot_id": snapshot_id},
        )
        if not records:
            return None
        rec = records[0]
        return GraphSnapshotInfo(
            snapshot_id=rec["snapshot_id"],
            repository_id=rec["repository_id"],
            repository_name=rec["repository_name"],
            content_hash=rec["content_hash"],
            status=SnapshotStatus(rec["status"]),
            created_at=rec["created_at"],
            node_count=rec.get("node_count") or 0,
            relationship_count=rec.get("relationship_count") or 0,
            error_message=rec.get("error_message"),
        )

    def get_classes_and_functions(self, snapshot_id: str) -> List[EntityGraphNode]:
        """
        Retrieve all Class, Function, and Method nodes in a snapshot.
        """
        records = self.repository.execute_read(
            queries.GET_CLASSES_AND_FUNCTIONS_BY_SNAPSHOT,
            {"snapshot_id": snapshot_id},
        )
        return [
            EntityGraphNode(
                id=rec["id"],
                label=rec["label"],
                name=rec["name"],
                qualified_name=rec.get("qualified_name"),
                file_path=rec.get("file_path"),
                start_line=rec.get("start_line"),
                end_line=rec.get("end_line"),
                symbol_key=rec.get("symbol_key"),
                docstring=rec.get("docstring"),
            )
            for rec in records
        ]

    def find_outgoing_dependencies(
        self, entity_id: str, snapshot_id: str, limit: Optional[int] = None
    ) -> List[DependencyEdge]:
        """
        Find outgoing dependency relationships originating from an entity in a snapshot.
        """
        params: Dict[str, Any] = {"entity_id": entity_id, "snapshot_id": snapshot_id}
        query = queries.FIND_OUTGOING_DEPENDENCIES
        if limit is not None:
            query = f"{query.strip()}\nLIMIT $limit\n"
            params["limit"] = int(limit)
        records = self.repository.execute_read(query, params)
        return [
            DependencyEdge(
                target_id=rec["target_id"],
                target_name=rec["target_name"],
                target_type=rec["target_type"],
                relationship_type=rec["relationship_type"],
                target_file=rec.get("target_file"),
                target_start_line=rec.get("target_start_line"),
                relationship_id=rec["relationship_id"],
                relationship_nature=rec.get("relationship_nature", "deterministic"),
                resolution_status=rec.get("resolution_status", "deterministic"),
            )
            for rec in records
        ]

    def find_incoming_callers(
        self, entity_id: str, snapshot_id: str, limit: Optional[int] = None
    ) -> List[CallerNode]:
        """
        Find incoming callers for a function or method in a snapshot.
        """
        params: Dict[str, Any] = {"entity_id": entity_id, "snapshot_id": snapshot_id}
        query = queries.FIND_INCOMING_CALLERS
        if limit is not None:
            query = f"{query.strip()}\nLIMIT $limit\n"
            params["limit"] = int(limit)
        records = self.repository.execute_read(query, params)
        return [
            CallerNode(
                caller_id=rec["caller_id"],
                caller_name=rec["caller_name"],
                caller_type=rec["caller_type"],
                caller_file=rec["caller_file"],
                caller_start_line=rec["caller_start_line"],
                call_site_line=rec["call_site_line"],
                call_site_column=rec.get("call_site_column"),
                relationship_id=rec["relationship_id"],
                confidence=float(rec.get("confidence", 1.0)),
                relationship_nature=rec.get("relationship_nature", "deterministic"),
                resolution_status=rec.get("resolution_status", "deterministic"),
            )
            for rec in records
        ]

    def get_relationship_evidence(self, relationship_id: str) -> Optional[EvidenceRelationship]:
        """
        Retrieve full provenance evidence for a specific relationship ID.
        """
        records = self.repository.execute_read(
            queries.GET_RELATIONSHIP_EVIDENCE,
            {"relationship_id": relationship_id},
        )
        if not records:
            return None
        rec = records[0]
        return EvidenceRelationship(
            relationship_id=rec["relationship_id"],
            source_entity_id=rec["source_entity_id"],
            target_entity_id=rec["target_entity_id"],
            relationship_type=rec["relationship_type"],
            source_file=rec["source_file"],
            start_line=rec["start_line"],
            end_line=rec["end_line"],
            start_column=rec.get("start_column"),
            end_column=rec.get("end_column"),
            extraction_method=rec["extraction_method"],
            resolution_status=rec["resolution_status"],
            relationship_nature=rec["relationship_nature"],
            confidence=float(rec.get("confidence", 1.0)),
            snapshot_id=rec["snapshot_id"],
        )

    def count_nodes_and_relationships(self, snapshot_id: str) -> GraphMetrics:
        """
        Count nodes and relationships grouped by type for a snapshot.
        """
        node_records = self.repository.execute_read(
            queries.COUNT_NODES_AND_RELATIONSHIPS_BY_SNAPSHOT,
            {"snapshot_id": snapshot_id},
        )
        rel_records = self.repository.execute_read(
            queries.COUNT_RELATIONSHIPS_BY_SNAPSHOT,
            {"snapshot_id": snapshot_id},
        )

        node_counts = {}
        if node_records and node_records[0].get("nodes"):
            for item in node_records[0]["nodes"]:
                node_counts[item["type"]] = item["count"]

        rel_counts = {}
        if rel_records and rel_records[0].get("relationships"):
            for item in rel_records[0]["relationships"]:
                rel_counts[item["type"]] = item["count"]

        return GraphMetrics(
            snapshot_id=snapshot_id,
            node_counts=node_counts,
            relationship_counts=rel_counts,
            total_nodes=sum(node_counts.values()),
            total_relationships=sum(rel_counts.values()),
        )

    def list_repositories(self) -> List[RepositoryInfo]:
        """
        List all indexed repositories stored in Neo4j.
        """
        records = self.repository.execute_read(queries.LIST_ALL_REPOSITORIES)
        return [
            RepositoryInfo(
                repository_id=rec["repository_id"],
                name=rec["name"],
                created_at=rec.get("created_at"),
                snapshot_count=rec.get("snapshot_count") or 0,
            )
            for rec in records
        ]

    def get_entity(self, entity_id: str) -> Optional[EntityGraphNode]:
        """
        Retrieve details of an entity by its snapshot-qualified ID.
        """
        records = self.repository.execute_read(
            queries.GET_ENTITY_BY_ID,
            {"entity_id": entity_id},
        )
        if not records:
            return None
        rec = records[0]
        return EntityGraphNode(
            id=rec["id"],
            label=rec["type"],
            name=rec["name"],
            qualified_name=rec.get("qualified_name"),
            file_path=rec.get("file_path"),
            start_line=rec.get("start_line"),
            end_line=rec.get("end_line"),
            symbol_key=rec.get("symbol_key"),
            snapshot_id=rec.get("snapshot_id"),
            docstring=rec.get("docstring"),
        )

    def search_entities(
        self,
        snapshot_id: str,
        entity_type: Optional[str] = None,
        query: Optional[str] = None,
        file_path: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[List[EntityGraphNode], int]:
        """
        Search and paginate entities within a completed snapshot.

        Returns:
            Tuple of (entities_list, total_matching_count).
        """
        params = {
            "snapshot_id": snapshot_id,
            "entity_type": entity_type,
            "query": query,
            "file_path": file_path,
            "skip": max(0, skip),
            "limit": max(1, min(limit, 200)),
        }
        records = self.repository.execute_read(queries.SEARCH_ENTITIES_BY_SNAPSHOT, params)
        count_records = self.repository.execute_read(queries.COUNT_ENTITIES_BY_SNAPSHOT, params)
        total = count_records[0]["total"] if count_records else len(records)

        entities = [
            EntityGraphNode(
                id=rec["id"],
                label=rec["type"],
                name=rec["name"],
                qualified_name=rec.get("qualified_name"),
                file_path=rec.get("file_path"),
                start_line=rec.get("start_line"),
                end_line=rec.get("end_line"),
                symbol_key=rec.get("symbol_key"),
                snapshot_id=rec.get("snapshot_id"),
                docstring=rec.get("docstring"),
            )
            for rec in records
        ]
        return entities, total

    def get_snapshot_graph(
        self,
        snapshot_id: str,
        node_limit: int = 500,
        edge_limit: int = 1000,
    ) -> Optional[SnapshotGraphData]:
        """
        Retrieve a bounded connected graph (nodes and relationships) for a completed snapshot.

        Purpose:
            Provide complete graph payload for visualization canvases without unbounded traversals.
        Arguments:
            snapshot_id: Completed snapshot identifier.
            node_limit: Maximum entity nodes to return (default 500, max 1000).
            edge_limit: Maximum relationships to return (default 1000, max 2000).
        Return Value:
            SnapshotGraphData containing nodes, edges, and counts, or None if snapshot does not exist.
        Exceptions Raised:
            GraphQueryError: If query execution fails.
        Preconditions:
            Database instance must be reachable.
        Postconditions:
            Returns strictly bounded entities without mutating graph state.
        """
        clamped_node_limit = max(1, min(node_limit, 1000))
        clamped_edge_limit = max(1, min(edge_limit, 2000))

        records = self.repository.execute_read(
            queries.GET_SNAPSHOT_GRAPH,
            {
                "snapshot_id": snapshot_id,
                "node_limit": clamped_node_limit,
                "edge_limit": clamped_edge_limit,
            },
        )
        if not records:
            return None

        rec = records[0]
        raw_nodes = rec.get("nodes") or []
        raw_edges = rec.get("relationships") or []

        nodes = [
            EntityGraphNode(
                id=n["id"],
                label=n["type"],
                name=n["name"],
                qualified_name=n.get("qualified_name"),
                file_path=n.get("file_path"),
                start_line=n.get("start_line"),
                end_line=n.get("end_line"),
                symbol_key=n.get("symbol_key"),
                snapshot_id=n.get("snapshot_id") or snapshot_id,
                docstring=n.get("docstring"),
            )
            for n in raw_nodes
        ]

        edges = [
            GraphEdgeItem(
                id=e["id"],
                source_id=e["source_id"],
                target_id=e["target_id"],
                type=e["type"],
                source_file=e.get("source_file"),
                start_line=e.get("start_line"),
                end_line=e.get("end_line"),
                start_column=e.get("start_column"),
                end_column=e.get("end_column"),
                relationship_nature=e.get("relationship_nature", "deterministic"),
                confidence=float(e.get("confidence", 1.0)),
            )
            for e in raw_edges
        ]

        return SnapshotGraphData(
            snapshot_id=snapshot_id,
            nodes=nodes,
            edges=edges,
            total_nodes=len(nodes),
            total_edges=len(edges),
        )
