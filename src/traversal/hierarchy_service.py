"""
Class inheritance and hierarchy traversal service for software knowledge graphs.

Explores superclass and subclass hierarchies connected via EXTENDS relationships,
identifying direct parents, direct children, transitive ancestors, and descendants.
"""

from typing import Dict, List, Optional, Set
import logging

from src.integrations.neo4j.repository import Neo4jRepository
from src.traversal.models import (
    ClassHierarchyNode,
    ClassHierarchyResult,
    TraversedEdge,
)
from src.traversal import queries
from src.traversal.mappers import map_dict_to_traversed_edge

logger = logging.getLogger(__name__)


class HierarchyService:
    """
    Service responsible for exploring object-oriented inheritance trees in Neo4j.
    """

    def __init__(self, repository: Neo4jRepository):
        """
        Initialize HierarchyService with a Neo4j repository.

        Purpose:
            Establish connection to the graph persistence repository for inheritance queries.
        Arguments:
            repository: Connected Neo4jRepository abstraction.
        Return Value:
            None.
        Exceptions Raised:
            None.
        Preconditions:
            repository must be initialized.
        Postconditions:
            Instance configured for hierarchy exploration.
        """
        self.repository = repository

    def get_class_hierarchy(
        self,
        class_id: str,
        snapshot_id: str,
        max_depth: int = 5,
        limit: int = 100,
        include_heuristic: bool = False,
    ) -> ClassHierarchyResult:
        """
        Explore the complete inheritance tree (ancestors and descendants) for a target class.

        Purpose:
            Identify immediate base classes, transitive superclasses, immediate subclasses,
            and transitive derived classes connected via EXTENDS relationships.
        Arguments:
            class_id: The snapshot-qualified entity ID of the target class.
            snapshot_id: Target completed repository snapshot ID.
            max_depth: Maximum inheritance levels to traverse (bounded 1 to 10).
            limit: Maximum hierarchy branches to inspect.
            include_heuristic: Whether to include heuristic edges (default False).
        Return Value:
            ClassHierarchyResult containing direct parents, ancestors, direct children, and descendants.
        Exceptions Raised:
            GraphQueryError: If the Cypher query fails execution.
        Preconditions:
            Completed snapshot must exist in Neo4j.
        Postconditions:
            Returns structured inheritance hierarchies without modifying graph data.
        """
        deterministic_only = not include_heuristic

        # 1. Fetch target class metadata
        target_meta = self.repository.execute_read(
            queries.GET_ENTITY_METADATA_QUERY,
            {"snapshot_id": snapshot_id, "entity_id": class_id},
        )
        class_name = target_meta[0]["name"] if target_meta else class_id.split(":")[-1]

        # 2. Traverse upward through superclasses (ancestors)
        anc_query = queries.build_ancestor_hierarchy_query(max_depth)
        anc_records = self.repository.execute_read(
            anc_query,
            {
                "snapshot_id": snapshot_id,
                "class_id": class_id,
                "deterministic_only": deterministic_only,
                "limit": limit,
            },
        )

        direct_parents: List[ClassHierarchyNode] = []
        ancestors: List[ClassHierarchyNode] = []
        edges_map: Dict[str, TraversedEdge] = {}

        seen_anc_ids: Set[str] = set()
        for rec in anc_records:
            anc_id = rec["class_id"]
            dist = rec["distance"]
            if anc_id in seen_anc_ids:
                continue
            seen_anc_ids.add(anc_id)

            node = ClassHierarchyNode(
                class_id=anc_id,
                class_name=rec["class_name"] or anc_id.split(":")[-1],
                file_path=rec.get("file_path"),
                start_line=rec.get("start_line"),
                distance=dist,
            )
            ancestors.append(node)
            if dist == 1:
                direct_parents.append(node)

            for e_dict in rec.get("edges", []):
                r_id = e_dict["relationship_id"]
                if r_id not in edges_map:
                    edges_map[r_id] = map_dict_to_traversed_edge(e_dict, depth=dist)

        # 3. Traverse downward through subclasses (descendants)
        desc_query = queries.build_descendant_hierarchy_query(max_depth)
        desc_records = self.repository.execute_read(
            desc_query,
            {
                "snapshot_id": snapshot_id,
                "class_id": class_id,
                "deterministic_only": deterministic_only,
                "limit": limit,
            },
        )

        direct_children: List[ClassHierarchyNode] = []
        descendants: List[ClassHierarchyNode] = []
        seen_desc_ids: Set[str] = set()

        for rec in desc_records:
            desc_id = rec["class_id"]
            dist = rec["distance"]
            if desc_id in seen_desc_ids:
                continue
            seen_desc_ids.add(desc_id)

            node = ClassHierarchyNode(
                class_id=desc_id,
                class_name=rec["class_name"] or desc_id.split(":")[-1],
                file_path=rec.get("file_path"),
                start_line=rec.get("start_line"),
                distance=dist,
            )
            descendants.append(node)
            if dist == 1:
                direct_children.append(node)

            for e_dict in rec.get("edges", []):
                r_id = e_dict["relationship_id"]
                if r_id not in edges_map:
                    edges_map[r_id] = map_dict_to_traversed_edge(e_dict, depth=dist)

        return ClassHierarchyResult(
            class_id=class_id,
            class_name=class_name,
            snapshot_id=snapshot_id,
            direct_parents=tuple(direct_parents),
            ancestors=tuple(ancestors),
            direct_children=tuple(direct_children),
            descendants=tuple(descendants),
            edges=tuple(edges_map.values()),
        )
