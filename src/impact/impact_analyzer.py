"""
Deterministic Change Impact Analysis Engine.

Analyzes reverse dependency graphs in Neo4j to identify software entities potentially
affected by modifications to a target function, method, class, or module.
Distinguishes direct (depth 1) from transitive (depth >= 2) dependencies, preserves
complete relationship evidence, and strictly isolates deterministic from heuristic links.
"""

from typing import Dict, List, Optional, Set, Tuple
import logging

from src.integrations.neo4j.repository import Neo4jRepository
from src.impact.models import (
    ImpactAnalysisResult,
    ImpactCategory,
    ImpactEvidence,
    ImpactFilter,
    ImpactedEntity,
)
from src.impact import queries

logger = logging.getLogger(__name__)


class EntityNotFoundError(ValueError):
    """Raised when the target entity does not exist in the specified completed snapshot."""
    pass


class ImpactAnalyzer:
    """
    Service responsible for computing deterministic change impact analysis.
    """

    def __init__(self, repository: Neo4jRepository):
        """
        Initialize ImpactAnalyzer with a Neo4j repository abstraction.

        Args:
            repository: Connected Neo4jRepository instance.
        """
        self.repository = repository

    def analyze_impact(
        self,
        target_entity_id: str,
        filter_opts: ImpactFilter,
    ) -> ImpactAnalysisResult:
        """
        Analyze code entities potentially affected by modifications to target_entity_id.

        Purpose:
            Traverse incoming dependency relationships (CALLS, IMPORTS, EXTENDS)
            from dependent entities toward the target to compute direct and indirect impact.
        Arguments:
            target_entity_id: Snapshot-qualified unique identifier of the changed component.
            filter_opts: Boundaries controlling snapshot ID, depth, limits, and relationship types.
        Return Value:
            ImpactAnalysisResult with categorized impacted entities, minimum depths, and evidence.
        Exceptions Raised:
            EntityNotFoundError: If target_entity_id does not exist in the completed snapshot.
            ValueError: If relationship types or filter parameters are invalid.
            GraphQueryError: If the underlying Neo4j Cypher execution fails.
        Preconditions:
            Completed snapshot must exist in Neo4j.
        Postconditions:
            Returns structured impact results without modifying graph state.
        """
        # 1. Validate filter constraints and relationship types
        safe_depth = queries.clamp_depth(filter_opts.max_depth)
        safe_limit = queries.clamp_entities(filter_opts.max_entities)
        validated_types = queries.validate_impact_relationship_types(filter_opts.relationship_types)
        deterministic_only = not filter_opts.include_heuristic

        # 2. Verify target entity exists in completed snapshot
        target_meta_records = self.repository.execute_read(
            queries.GET_TARGET_ENTITY_METADATA_QUERY,
            {
                "snapshot_id": filter_opts.snapshot_id,
                "target_entity_id": target_entity_id,
            },
        )
        if not target_meta_records:
            raise EntityNotFoundError(
                f"Target entity '{target_entity_id}' not found in completed snapshot '{filter_opts.snapshot_id}'."
            )

        target_meta = target_meta_records[0]
        target_name = target_meta.get("name") or target_entity_id.split(":")[-1]
        target_type = target_meta.get("type") or "Entity"
        target_file = target_meta.get("file_path")
        target_start = target_meta.get("start_line")
        target_end = target_meta.get("end_line")

        # 3. Construct and execute reverse dependency Cypher traversal
        query = queries.build_impact_analysis_query(
            validated_types,
            safe_depth,
            target_label=target_type if target_type != "Entity" else None,
        )

        records = self.repository.execute_read(
            query,
            {
                "snapshot_id": filter_opts.snapshot_id,
                "target_entity_id": target_entity_id,
                "deterministic_only": deterministic_only,
                "max_entities": safe_limit,
            },
        )

        # 4. Process discovered paths, deduplicate entities, and assign minimum impact depth
        seen_entities: Dict[str, ImpactedEntity] = {}
        unique_edges: Dict[str, ImpactEvidence] = {}
        max_depth_reached = 0

        for rec in records:
            path_nodes = rec["nodes"]
            path_edges = rec["edges"]
            path_depth = rec["depth"]

            impacted_node = path_nodes[0]
            impacted_id = impacted_node["id"]

            # Exclude self-impact if cycles exist
            if impacted_id == target_entity_id:
                continue

            # Build evidentiary records for this path
            path_evidence: List[ImpactEvidence] = []
            has_heuristic = False

            for e_dict in path_edges:
                ev = ImpactEvidence(
                    relationship_id=e_dict["relationship_id"],
                    relationship_type=e_dict["relationship_type"],
                    source_entity_id=e_dict["source_entity_id"],
                    target_entity_id=e_dict["target_entity_id"],
                    source_file=e_dict.get("source_file") or "",
                    start_line=e_dict.get("start_line") or 1,
                    end_line=e_dict.get("end_line") or 1,
                    start_column=e_dict.get("start_column"),
                    end_column=e_dict.get("end_column"),
                    extraction_method=e_dict.get("extraction_method") or "static_symbol_resolution",
                    resolution_status=e_dict.get("resolution_status") or "deterministic",
                    relationship_nature=e_dict.get("relationship_nature") or "deterministic",
                    confidence=float(e_dict.get("confidence", 1.0)),
                    snapshot_id=e_dict.get("snapshot_id") or filter_opts.snapshot_id,
                )
                path_evidence.append(ev)
                if ev.relationship_nature != "deterministic" or ev.resolution_status != "deterministic":
                    has_heuristic = True

            # Since the Cypher query groups by impacted entity and collects the shortest
            # path ordered by depth ASC, each returned record is unique and represents
            # the minimum discovered depth and shortest representative path.
            if impacted_id not in seen_entities:
                if len(seen_entities) >= safe_limit:
                    break

                if path_depth > max_depth_reached:
                    max_depth_reached = path_depth

                if has_heuristic:
                    cat = ImpactCategory.HEURISTIC
                elif path_depth == 1:
                    cat = ImpactCategory.DIRECT
                else:
                    cat = ImpactCategory.TRANSITIVE

                rep_path = tuple(n["id"] for n in path_nodes)
                intermediate_ids = rep_path[1:-1]
                traversed_types = tuple(sorted(set(e.relationship_type for e in path_evidence)))

                entity = ImpactedEntity(
                    entity_id=impacted_id,
                    name=impacted_node.get("name") or impacted_id.split(":")[-1],
                    type=impacted_node.get("type") or "Entity",
                    qualified_name=impacted_node.get("qualified_name"),
                    file_path=impacted_node.get("file_path"),
                    start_line=impacted_node.get("start_line"),
                    end_line=impacted_node.get("end_line"),
                    depth=path_depth,
                    category=cat,
                    traversed_relationship_types=traversed_types,
                    has_heuristic_edge=has_heuristic,
                    relationship_nature="heuristic" if has_heuristic else "deterministic",
                    resolution_status="heuristic" if has_heuristic else "deterministic",
                    representative_path=rep_path,
                    intermediate_entities=intermediate_ids,
                    evidence=tuple(path_evidence),
                )
                seen_entities[impacted_id] = entity

                for ev in path_evidence:
                    unique_edges[ev.relationship_id] = ev

        # 5. Partition entities into direct, transitive, and heuristic sets
        direct_entities: List[ImpactedEntity] = []
        transitive_entities: List[ImpactedEntity] = []
        heuristic_entities: List[ImpactedEntity] = []

        all_sorted = tuple(
            sorted(seen_entities.values(), key=lambda e: (e.depth, e.name.lower(), e.entity_id))
        )

        for ent in all_sorted:
            if ent.category == ImpactCategory.HEURISTIC:
                heuristic_entities.append(ent)
            elif ent.category == ImpactCategory.DIRECT:
                direct_entities.append(ent)
            else:
                transitive_entities.append(ent)

        return ImpactAnalysisResult(
            target_entity_id=target_entity_id,
            target_name=target_name,
            target_type=target_type,
            target_file_path=target_file,
            target_start_line=target_start,
            target_end_line=target_end,
            snapshot_id=filter_opts.snapshot_id,
            max_depth_requested=safe_depth,
            max_depth_reached=max_depth_reached,
            total_impacted=len(all_sorted),
            direct_impact_count=len(direct_entities),
            transitive_impact_count=len(transitive_entities),
            heuristic_impact_count=len(heuristic_entities),
            direct_entities=tuple(direct_entities),
            transitive_entities=tuple(transitive_entities),
            heuristic_entities=tuple(heuristic_entities),
            all_entities=all_sorted,
            edges=tuple(unique_edges.values()),
        )
