"""
Path finding service between software entities in the Knowledge Graph.

Discovers directed dependency paths connecting two selected symbols, ordering paths
by length (shortest first) and retaining full evidentiary provenance for each traversed hop.
"""

from typing import List, Optional
import logging

from src.integrations.neo4j.repository import Neo4jRepository
from src.traversal.models import (
    EntityPath,
    PathResult,
    TraversalFilter,
    TraversedEdge,
    TraversedEntity,
)
from src.traversal import queries
from src.traversal.mappers import (
    map_dict_to_traversed_edge,
    map_dict_to_traversed_entity,
)

logger = logging.getLogger(__name__)


class PathFinder:
    """
    Service responsible for discovering paths connecting software entities.
    """

    def __init__(self, repository: Neo4jRepository):
        """
        Initialize the PathFinder with a Neo4j repository.

        Purpose:
            Establish connection to the graph persistence repository for read-only path finding.
        Arguments:
            repository: Connected Neo4jRepository abstraction.
        Return Value:
            None.
        Exceptions Raised:
            None.
        Preconditions:
            repository must be initialized.
        Postconditions:
            Instance configured for path queries.
        """
        self.repository = repository

    def find_paths(
        self,
        start_entity_id: str,
        target_entity_id: str,
        filter_opts: TraversalFilter,
    ) -> PathResult:
        """
        Discover all directed dependency paths connecting a start entity to a target entity.

        Purpose:
            Identify how two software entities are structurally or causally connected
            through calls, inheritance, or imports up to the maximum depth limit.
        Arguments:
            start_entity_id: Starting entity ID.
            target_entity_id: Target entity ID.
            filter_opts: Traversal constraints (snapshot_id, max_depth, limit, rel_types, heuristic toggle).
        Return Value:
            PathResult containing ordered paths with node sequences and relationship evidence.
        Exceptions Raised:
            ValueError: If relationship types fail allowlist validation.
            GraphQueryError: If the Cypher query fails execution.
        Preconditions:
            Completed snapshot must exist in Neo4j.
        Postconditions:
            Returns matching paths ordered by hop length ascending without modifying graph data.
        """
        allowed_types = queries.validate_and_format_rel_types(filter_opts.relationship_types)
        deterministic_only = not filter_opts.include_heuristic

        cypher = queries.build_path_finding_query(filter_opts.max_depth)
        records = self.repository.execute_read(
            cypher,
            {
                "snapshot_id": filter_opts.snapshot_id,
                "start_entity_id": start_entity_id,
                "target_entity_id": target_entity_id,
                "allowed_types": allowed_types,
                "deterministic_only": deterministic_only,
                "limit": filter_opts.limit,
            },
        )

        paths: List[EntityPath] = []
        for rec in records:
            path_length = rec["path_length"]
            raw_nodes = rec["nodes"]
            raw_edges = rec["edges"]

            nodes = tuple(
                map_dict_to_traversed_entity(n, depth=idx)
                for idx, n in enumerate(raw_nodes)
            )
            edges = tuple(
                map_dict_to_traversed_edge(e, depth=idx + 1)
                for idx, e in enumerate(raw_edges)
            )

            paths.append(
                EntityPath(
                    start_entity_id=start_entity_id,
                    target_entity_id=target_entity_id,
                    length=path_length,
                    nodes=nodes,
                    edges=edges,
                )
            )

        shortest_len = paths[0].length if paths else None

        return PathResult(
            start_entity_id=start_entity_id,
            target_entity_id=target_entity_id,
            snapshot_id=filter_opts.snapshot_id,
            paths=tuple(paths),
            total_paths_found=len(paths),
            shortest_path_length=shortest_len,
        )
