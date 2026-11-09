"""
Evidentiary mappers and DTO converters for the Graph Traversal Engine.

Converts raw Cypher dictionary records returned by Neo4j into immutable,
type-safe domain models (EvidenceRelationship, TraversedEdge, TraversedEntity).
"""

from typing import Any, Dict
from src.graph.models import EvidenceRelationship
from src.traversal.models import TraversedEdge, TraversedEntity


def map_dict_to_evidence(data: Dict[str, Any]) -> EvidenceRelationship:
    """
    Convert a dictionary of relationship properties into an EvidenceRelationship model.
    """
    conf_val = data.get("confidence")
    confidence = float(conf_val) if conf_val is not None else 1.0

    return EvidenceRelationship(
        relationship_id=data["relationship_id"],
        source_entity_id=data["source_entity_id"],
        target_entity_id=data["target_entity_id"],
        relationship_type=data["relationship_type"],
        source_file=data.get("source_file") or "",
        start_line=data.get("start_line") or 0,
        end_line=data.get("end_line") or 0,
        start_column=data.get("start_column"),
        end_column=data.get("end_column"),
        extraction_method=data.get("extraction_method") or "static_symbol_resolution",
        resolution_status=data.get("resolution_status") or "deterministic",
        relationship_nature=data.get("relationship_nature") or "deterministic",
        confidence=confidence,
        snapshot_id=data["snapshot_id"],
        metadata=data.get("metadata") or {},
    )


def map_dict_to_traversed_edge(data: Dict[str, Any], depth: int = 1) -> TraversedEdge:
    """
    Convert an edge dictionary into an immutable TraversedEdge with full provenance.
    """
    evidence = map_dict_to_evidence(data)
    return TraversedEdge(
        relationship_id=evidence.relationship_id,
        source_id=evidence.source_entity_id,
        target_id=evidence.target_entity_id,
        relationship_type=evidence.relationship_type,
        depth=depth,
        evidence=evidence,
    )


def map_dict_to_traversed_entity(data: Dict[str, Any], depth: int = 0) -> TraversedEntity:
    """
    Convert a node dictionary into an immutable TraversedEntity.
    """
    return TraversedEntity(
        id=data["id"],
        name=data.get("name") or data["id"].split(":")[-1],
        label=data.get("type") or "Unknown",
        file_path=data.get("file_path"),
        start_line=data.get("start_line"),
        end_line=data.get("end_line"),
        symbol_key=data.get("symbol_key"),
        depth=depth,
    )
