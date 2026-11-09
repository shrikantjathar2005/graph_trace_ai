"""
Cycle detection engine for identifying cyclic dependencies in software knowledge graphs.

Detects self-referencing loops, two-node recursive calls, and multi-node cyclic dependency chains
(e.g., A -> B -> C -> A) with canonical deduplication and full relationship provenance.
"""

from typing import Dict, List, Set, Tuple
import logging

from src.integrations.neo4j.repository import Neo4jRepository
from src.traversal.models import (
    CycleDetectionResult,
    DependencyCycle,
    TraversedEdge,
)
from src.traversal import queries
from src.traversal.mappers import map_dict_to_traversed_edge

logger = logging.getLogger(__name__)


class CycleDetector:
    """
    Service responsible for detecting cyclic dependencies in Neo4j.
    """

    def __init__(self, repository: Neo4jRepository):
        """
        Initialize CycleDetector with a Neo4j repository.

        Purpose:
            Establish connection to the graph persistence repository for cycle detection.
        Arguments:
            repository: Connected Neo4jRepository abstraction.
        Return Value:
            None.
        Exceptions Raised:
            None.
        Preconditions:
            repository must be initialized.
        Postconditions:
            Instance configured for cycle analysis.
        """
        self.repository = repository

    def detect_cycles(
        self,
        snapshot_id: str,
        relationship_type: str = "CALLS",
        max_depth: int = 5,
        limit: int = 100,
        include_heuristic: bool = False,
    ) -> CycleDetectionResult:
        """
        Detect closed cyclic dependency loops for a given relationship type in a snapshot.

        Purpose:
            Identify direct recursion (A -> A), mutual dependency (A <-> B), and
            complex multi-node dependency cycles (A -> B -> C -> A) within bounded depth.
        Arguments:
            snapshot_id: Target completed repository snapshot ID.
            relationship_type: Relationship type to check (default 'CALLS').
            max_depth: Maximum cycle length to traverse (bounded 1 to 10).
            limit: Maximum number of raw cycles to inspect.
            include_heuristic: Whether to consider heuristic edges (default False).
        Return Value:
            CycleDetectionResult containing uniquely canonicalized cycles.
        Exceptions Raised:
            ValueError: If relationship_type is not in the strict schema allowlist.
            GraphQueryError: If the Cypher query fails execution.
        Preconditions:
            Target snapshot must be completed.
        Postconditions:
            Returns all unique cyclic paths without modifying graph data.
        """
        validated_type = queries.validate_relationship_type(relationship_type)
        deterministic_only = not include_heuristic

        cypher = queries.build_cycle_detection_query(validated_type, max_depth)
        records = self.repository.execute_read(
            cypher,
            {
                "snapshot_id": snapshot_id,
                "deterministic_only": deterministic_only,
                "limit": limit,
            },
        )

        seen_canonical_ids: Set[str] = set()
        detected_cycles: List[DependencyCycle] = []

        for rec in records:
            raw_nodes = rec["nodes"]
            raw_edges = rec["edges"]
            cycle_len = rec["cycle_length"]

            if not raw_nodes or not raw_edges:
                continue

            # Node sequence for cycle of length K has K + 1 nodes where nodes[0] == nodes[-1]
            node_ids = [n["id"] for n in raw_nodes[:-1]]  # Exclude closing repeated node

            if cycle_len == 1:
                # Direct self-loop (e.g., recursive function calling itself)
                canonical_id = f"cycle:{validated_type}:{node_ids[0]}"
                if canonical_id in seen_canonical_ids:
                    continue
                seen_canonical_ids.add(canonical_id)

                edge = map_dict_to_traversed_edge(raw_edges[0], depth=1)
                detected_cycles.append(
                    DependencyCycle(
                        cycle_id=canonical_id,
                        length=1,
                        relationship_type=validated_type,
                        entity_ids=(node_ids[0], node_ids[0]),
                        edges=(edge,),
                    )
                )
            else:
                # Multi-node cycle (length >= 2): Canonicalize rotation
                min_elem = min(node_ids)
                min_idx = node_ids.index(min_elem)

                # Rotate nodes so smallest entity ID is at index 0
                canonical_nodes = tuple(node_ids[min_idx:] + node_ids[:min_idx])
                canonical_id = f"cycle:{validated_type}:" + "->".join(canonical_nodes)

                if canonical_id in seen_canonical_ids:
                    continue
                seen_canonical_ids.add(canonical_id)

                # Rotate edges correspondingly to preserve causal traversal order
                rotated_edges_raw = raw_edges[min_idx:] + raw_edges[:min_idx]
                edges = tuple(
                    map_dict_to_traversed_edge(e_dict, depth=idx + 1)
                    for idx, e_dict in enumerate(rotated_edges_raw)
                )

                detected_cycles.append(
                    DependencyCycle(
                        cycle_id=canonical_id,
                        length=cycle_len,
                        relationship_type=validated_type,
                        entity_ids=canonical_nodes + (canonical_nodes[0],),
                        edges=edges,
                    )
                )

        # Sort cycles by length ascending
        detected_cycles.sort(key=lambda c: c.length)

        return CycleDetectionResult(
            snapshot_id=snapshot_id,
            relationship_type=validated_type,
            cycles=tuple(detected_cycles),
            total_cycles=len(detected_cycles),
            has_cycles=len(detected_cycles) > 0,
        )
