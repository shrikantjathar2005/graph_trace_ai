"""
Dependency exploration service for incoming, outgoing, and multi-hop software relationships.

Traverses code graphs stored in Neo4j to identify direct callers, downstream callee
dependencies, and transitive dependency chains with strict depth bounding and evidence preservation.
"""

from typing import Dict, List, Optional, Set
import logging

from src.integrations.neo4j.repository import Neo4jRepository
from src.traversal.models import (
    DependencyGraphResult,
    TraversalDirection,
    TraversalFilter,
    TraversedEdge,
    TraversedEntity,
)
from src.traversal import queries
from src.traversal.mappers import (
    map_dict_to_evidence,
    map_dict_to_traversed_edge,
    map_dict_to_traversed_entity,
)

logger = logging.getLogger(__name__)


class DependencyService:
    """
    Service responsible for exploring incoming and outgoing dependency networks.
    """

    def __init__(self, repository: Neo4jRepository):
        """
        Initialize the DependencyService with a Neo4j repository.

        Purpose:
            Establish connection to the graph persistence repository for read-only traversal.
        Arguments:
            repository: Connected Neo4jRepository abstraction.
        Return Value:
            None.
        Exceptions Raised:
            None.
        Preconditions:
            repository must be initialized and backed by a running Neo4j instance.
        Postconditions:
            Instance configured for read-only dependency exploration.
        """
        self.repository = repository

    def get_outgoing_dependencies(
        self,
        entity_id: str,
        filter_opts: TraversalFilter,
    ) -> DependencyGraphResult:
        """
        Find outgoing dependencies originating from a specific entity in a snapshot.

        Purpose:
            Retrieve all downstream software entities that the target entity directly
            or transitively depends on (e.g., function calls, class instantiations, imports).
        Arguments:
            entity_id: The snapshot-qualified identifier of the source entity.
            filter_opts: Search constraints (snapshot_id, max_depth, limit, rel_types, heuristic toggle).
        Return Value:
            DependencyGraphResult containing visited entities and evidentiary edges.
        Exceptions Raised:
            ValueError: If relationship types fail allowlist validation.
            GraphQueryError: If the Cypher query fails execution.
        Preconditions:
            Target snapshot must be completed. entity_id must be non-empty.
        Postconditions:
            Returns matching downstream entities and edges without modifying graph state.
        """
        allowed_types = queries.validate_and_format_rel_types(filter_opts.relationship_types)
        deterministic_only = not filter_opts.include_heuristic

        if filter_opts.max_depth == 1:
            records = self.repository.execute_read(
                queries.DIRECT_OUTGOING_QUERY,
                {
                    "snapshot_id": filter_opts.snapshot_id,
                    "entity_id": entity_id,
                    "allowed_types": allowed_types,
                    "deterministic_only": deterministic_only,
                    "limit": filter_opts.limit,
                },
            )
            entities_map: Dict[str, TraversedEntity] = {}
            edges: List[TraversedEdge] = []

            for rec in records:
                target_id = rec["target_id"]
                if target_id not in entities_map:
                    entities_map[target_id] = TraversedEntity(
                        id=target_id,
                        name=rec["target_name"] or target_id.split(":")[-1],
                        label=rec["target_type"] or "Unknown",
                        file_path=rec.get("target_file"),
                        start_line=rec.get("target_start_line"),
                        end_line=rec.get("target_end_line"),
                        symbol_key=rec.get("target_symbol_key"),
                        depth=1,
                    )
                edge_evidence = map_dict_to_evidence({
                    "relationship_id": rec["relationship_id"],
                    "source_entity_id": entity_id,
                    "target_entity_id": target_id,
                    "relationship_type": rec["relationship_type"],
                    "source_file": rec["source_file"],
                    "start_line": rec["start_line"],
                    "end_line": rec["end_line"],
                    "start_column": rec.get("start_column"),
                    "end_column": rec.get("end_column"),
                    "extraction_method": rec.get("extraction_method"),
                    "resolution_status": rec.get("resolution_status"),
                    "relationship_nature": rec.get("relationship_nature"),
                    "confidence": rec.get("confidence", 1.0),
                    "snapshot_id": rec["snapshot_id"],
                })
                edges.append(
                    TraversedEdge(
                        relationship_id=rec["relationship_id"],
                        source_id=entity_id,
                        target_id=target_id,
                        relationship_type=rec["relationship_type"],
                        depth=1,
                        evidence=edge_evidence,
                    )
                )

            return DependencyGraphResult(
                root_entity_id=entity_id,
                snapshot_id=filter_opts.snapshot_id,
                direction=TraversalDirection.OUTGOING,
                max_depth_reached=1 if edges else 0,
                entities=tuple(entities_map.values()),
                edges=tuple(edges),
                total_entities=len(entities_map),
                total_edges=len(edges),
            )

        # Multi-Hop Outgoing Traversal
        cypher = queries.build_multihop_outgoing_query(filter_opts.max_depth)
        records = self.repository.execute_read(
            cypher,
            {
                "snapshot_id": filter_opts.snapshot_id,
                "entity_id": entity_id,
                "allowed_types": allowed_types,
                "deterministic_only": deterministic_only,
                "limit": filter_opts.limit,
            },
        )

        entities_map: Dict[str, TraversedEntity] = {}
        edges_map: Dict[str, TraversedEdge] = {}
        max_depth_found = 0

        for rec in records:
            path_nodes = rec["nodes"]
            path_edges = rec["edges"]
            path_depth = rec["depth"]
            if path_depth > max_depth_found:
                max_depth_found = path_depth

            # Collect nodes along the path (skip root node index 0 for visited targets)
            for idx, node_dict in enumerate(path_nodes):
                n_id = node_dict["id"]
                if n_id == entity_id:
                    continue
                node_depth = idx  # 1-indexed hop distance
                if n_id not in entities_map or entities_map[n_id].depth > node_depth:
                    entities_map[n_id] = map_dict_to_traversed_entity(node_dict, depth=node_depth)

            # Collect edges along the path
            for edge_idx, edge_dict in enumerate(path_edges):
                r_id = edge_dict["relationship_id"]
                if r_id not in edges_map:
                    edge_depth = edge_idx + 1
                    edges_map[r_id] = map_dict_to_traversed_edge(edge_dict, depth=edge_depth)

        return DependencyGraphResult(
            root_entity_id=entity_id,
            snapshot_id=filter_opts.snapshot_id,
            direction=TraversalDirection.OUTGOING,
            max_depth_reached=max_depth_found,
            entities=tuple(entities_map.values()),
            edges=tuple(edges_map.values()),
            total_entities=len(entities_map),
            total_edges=len(edges_map),
        )

    def get_incoming_dependencies(
        self,
        entity_id: str,
        filter_opts: TraversalFilter,
    ) -> DependencyGraphResult:
        """
        Find incoming dependencies pointing to a specific entity in a snapshot.

        Purpose:
            Retrieve all upstream software entities that depend on, call, or import the target entity.
        Arguments:
            entity_id: The snapshot-qualified identifier of the destination entity.
            filter_opts: Search constraints (snapshot_id, max_depth, limit, rel_types, heuristic toggle).
        Return Value:
            DependencyGraphResult containing visited callers/dependents and evidentiary edges.
        Exceptions Raised:
            ValueError: If relationship types fail allowlist validation.
            GraphQueryError: If the Cypher query fails execution.
        Preconditions:
            Target snapshot must be completed. entity_id must be non-empty.
        Postconditions:
            Returns matching upstream entities and edges without modifying graph state.
        """
        allowed_types = queries.validate_and_format_rel_types(filter_opts.relationship_types)
        deterministic_only = not filter_opts.include_heuristic

        if filter_opts.max_depth == 1:
            records = self.repository.execute_read(
                queries.DIRECT_INCOMING_QUERY,
                {
                    "snapshot_id": filter_opts.snapshot_id,
                    "entity_id": entity_id,
                    "allowed_types": allowed_types,
                    "deterministic_only": deterministic_only,
                    "limit": filter_opts.limit,
                },
            )
            entities_map: Dict[str, TraversedEntity] = {}
            edges: List[TraversedEdge] = []

            for rec in records:
                source_id = rec["source_id"]
                if source_id not in entities_map:
                    entities_map[source_id] = TraversedEntity(
                        id=source_id,
                        name=rec["source_name"] or source_id.split(":")[-1],
                        label=rec["source_type"] or "Unknown",
                        file_path=rec.get("source_file"),
                        start_line=rec.get("source_start_line"),
                        end_line=rec.get("source_end_line"),
                        symbol_key=rec.get("source_symbol_key"),
                        depth=1,
                    )
                edge_evidence = map_dict_to_evidence({
                    "relationship_id": rec["relationship_id"],
                    "source_entity_id": source_id,
                    "target_entity_id": entity_id,
                    "relationship_type": rec["relationship_type"],
                    "source_file": rec["source_file_edge"],
                    "start_line": rec["start_line"],
                    "end_line": rec["end_line"],
                    "start_column": rec.get("start_column"),
                    "end_column": rec.get("end_column"),
                    "extraction_method": rec.get("extraction_method"),
                    "resolution_status": rec.get("resolution_status"),
                    "relationship_nature": rec.get("relationship_nature"),
                    "confidence": rec.get("confidence", 1.0),
                    "snapshot_id": rec["snapshot_id"],
                })
                edges.append(
                    TraversedEdge(
                        relationship_id=rec["relationship_id"],
                        source_id=source_id,
                        target_id=entity_id,
                        relationship_type=rec["relationship_type"],
                        depth=1,
                        evidence=edge_evidence,
                    )
                )

            return DependencyGraphResult(
                root_entity_id=entity_id,
                snapshot_id=filter_opts.snapshot_id,
                direction=TraversalDirection.INCOMING,
                max_depth_reached=1 if edges else 0,
                entities=tuple(entities_map.values()),
                edges=tuple(edges),
                total_entities=len(entities_map),
                total_edges=len(edges),
            )

        # Multi-Hop Incoming Traversal
        cypher = queries.build_multihop_incoming_query(filter_opts.max_depth)
        records = self.repository.execute_read(
            cypher,
            {
                "snapshot_id": filter_opts.snapshot_id,
                "entity_id": entity_id,
                "allowed_types": allowed_types,
                "deterministic_only": deterministic_only,
                "limit": filter_opts.limit,
            },
        )

        entities_map: Dict[str, TraversedEntity] = {}
        edges_map: Dict[str, TraversedEdge] = {}
        max_depth_found = 0

        for rec in records:
            path_nodes = rec["nodes"]
            path_edges = rec["edges"]
            path_depth = rec["depth"]
            if path_depth > max_depth_found:
                max_depth_found = path_depth

            # Collect nodes along incoming path (skip target node at index -1)
            for idx, node_dict in enumerate(reversed(path_nodes)):
                n_id = node_dict["id"]
                if n_id == entity_id:
                    continue
                node_depth = idx  # distance from target
                if n_id not in entities_map or entities_map[n_id].depth > node_depth:
                    entities_map[n_id] = map_dict_to_traversed_entity(node_dict, depth=node_depth)

            # Collect edges along incoming path
            for edge_idx, edge_dict in enumerate(reversed(path_edges)):
                r_id = edge_dict["relationship_id"]
                if r_id not in edges_map:
                    edge_depth = edge_idx + 1
                    edges_map[r_id] = map_dict_to_traversed_edge(edge_dict, depth=edge_depth)

        return DependencyGraphResult(
            root_entity_id=entity_id,
            snapshot_id=filter_opts.snapshot_id,
            direction=TraversalDirection.INCOMING,
            max_depth_reached=max_depth_found,
            entities=tuple(entities_map.values()),
            edges=tuple(edges_map.values()),
            total_entities=len(entities_map),
            total_edges=len(edges_map),
        )

    def get_multihop_dependencies(
        self,
        entity_id: str,
        filter_opts: TraversalFilter,
    ) -> DependencyGraphResult:
        """
        Execute multi-hop dependency exploration according to the configured direction.

        Purpose:
            Provide a unified dispatch entry point for outgoing, incoming, or bidirectional traversal.
        Arguments:
            entity_id: The snapshot-qualified root entity ID.
            filter_opts: Traversal constraints and options.
        Return Value:
            DependencyGraphResult.
        Exceptions Raised:
            ValueError: If direction or filters are invalid.
        Preconditions:
            Completed snapshot must exist.
        Postconditions:
            Returns combined unique entities and relationships.
        """
        if filter_opts.direction == TraversalDirection.OUTGOING:
            return self.get_outgoing_dependencies(entity_id, filter_opts)
        elif filter_opts.direction == TraversalDirection.INCOMING:
            return self.get_incoming_dependencies(entity_id, filter_opts)
        elif filter_opts.direction == TraversalDirection.BOTH:
            out_res = self.get_outgoing_dependencies(entity_id, filter_opts)
            in_res = self.get_incoming_dependencies(entity_id, filter_opts)

            # Merge unique entities
            merged_entities: Dict[str, TraversedEntity] = {}
            for e in list(out_res.entities) + list(in_res.entities):
                if e.id not in merged_entities or merged_entities[e.id].depth > e.depth:
                    merged_entities[e.id] = e

            # Merge unique edges
            merged_edges: Dict[str, TraversedEdge] = {}
            for ed in list(out_res.edges) + list(in_res.edges):
                merged_edges[ed.relationship_id] = ed

            max_depth = max(out_res.max_depth_reached, in_res.max_depth_reached)
            return DependencyGraphResult(
                root_entity_id=entity_id,
                snapshot_id=filter_opts.snapshot_id,
                direction=TraversalDirection.BOTH,
                max_depth_reached=max_depth,
                entities=tuple(merged_entities.values()),
                edges=tuple(merged_edges.values()),
                total_entities=len(merged_entities),
                total_edges=len(merged_edges),
            )
        else:
            raise ValueError(f"Unsupported traversal direction: {filter_opts.direction}")
