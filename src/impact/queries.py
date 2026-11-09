"""
Cypher query templates and builders for the Deterministic Change Impact Analysis Engine.

Enforces strict security validation for dynamic Cypher identifiers, parameterization,
snapshot isolation, and bounded reverse variable-length path expansion.
Never interpolates unvalidated user strings into query text.
"""

from typing import Iterable, List, Set
from src.graph.schema import validate_relationship_type

# The initial supported relationship types for change impact analysis
VALID_IMPACT_RELATIONSHIP_TYPES: Set[str] = {"CALLS", "IMPORTS", "EXTENDS"}


def validate_impact_relationship_types(rel_types: Iterable[str]) -> List[str]:
    """
    Validate that all requested relationship types are permitted for change impact analysis.

    Why:
        Restricts impact traversal to semantic dependency edges (CALLS, IMPORTS, EXTENDS)
        and prevents Cypher injection through dynamic identifier interpolation.

    Raises:
        ValueError: If any relationship type is unsupported or disallowed by schema.
    """
    validated: List[str] = []
    for r in rel_types:
        canonical_type = validate_relationship_type(r)
        if canonical_type not in VALID_IMPACT_RELATIONSHIP_TYPES:
            raise ValueError(
                f"Unsupported impact relationship type '{canonical_type}'. "
                f"Supported types: {sorted(VALID_IMPACT_RELATIONSHIP_TYPES)}"
            )
        validated.append(canonical_type)

    if not validated:
        raise ValueError("At least one valid impact relationship type must be specified.")

    return validated


def clamp_depth(depth: int, min_val: int = 1, max_val: int = 10) -> int:
    """Clamp traversal depth within safe upper and lower bounds."""
    return max(min_val, min(depth, max_val))


def clamp_entities(limit: int, min_val: int = 1, max_val: int = 1000) -> int:
    """Clamp entity count within safe upper and lower bounds."""
    return max(min_val, min(limit, max_val))


GET_TARGET_ENTITY_METADATA_QUERY = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (n {id: $target_entity_id, snapshot_id: $snapshot_id})
RETURN n.id AS id,
       coalesce(n.name, n.path, n.id) AS name,
       labels(n)[0] AS type,
       coalesce(n.file_path, n.path) AS file_path,
       n.start_line AS start_line,
       n.end_line AS end_line,
       n.qualified_name AS qualified_name,
       n.symbol_key AS symbol_key
"""


def build_impact_analysis_query(rel_types: Iterable[str], max_depth: int) -> str:
    """
    Construct Cypher for bounded variable-length reverse dependency traversal.

    Why:
        If entity B calls, imports, or extends entity A, modifying A may affect B.
        Therefore, impact analysis traverses incoming dependency relationships
        (from impacted dependents toward the changed target component).

    Args:
        rel_types: Iterable of validated relationship types (CALLS, IMPORTS, EXTENDS).
        max_depth: Maximum reverse path length (clamped 1 to 10).

    Returns:
        Parameterized Cypher query string returning ordered paths, nodes, edges, and depth.
    """
    validated = validate_impact_relationship_types(rel_types)
    pattern = "|".join(validated)
    safe_depth = clamp_depth(max_depth)

    return f"""
    MATCH (s:Snapshot {{id: $snapshot_id, status: 'completed'}})
    MATCH (target {{id: $target_entity_id, snapshot_id: $snapshot_id}})
    MATCH path = (impacted)-[rels:{pattern}*1..{safe_depth}]->(target)
    WHERE impacted.id <> $target_entity_id
      AND all(r IN rels WHERE r.snapshot_id = $snapshot_id
                AND (NOT $deterministic_only OR (r.relationship_nature = 'deterministic' AND r.resolution_status = 'deterministic')))
    RETURN [n IN nodes(path) | {{
        id: n.id,
        name: coalesce(n.name, n.path, n.id),
        type: labels(n)[0],
        qualified_name: n.qualified_name,
        file_path: coalesce(n.file_path, n.path),
        start_line: n.start_line,
        end_line: n.end_line,
        symbol_key: n.symbol_key
    }}] AS nodes,
    [r IN relationships(path) | {{
        relationship_id: r.id,
        source_entity_id: startNode(r).id,
        target_entity_id: endNode(r).id,
        relationship_type: type(r),
        source_file: r.source_file,
        start_line: r.start_line,
        end_line: r.end_line,
        start_column: r.start_column,
        end_column: r.end_column,
        extraction_method: r.extraction_method,
        resolution_status: r.resolution_status,
        relationship_nature: r.relationship_nature,
        confidence: r.confidence,
        snapshot_id: r.snapshot_id
    }}] AS edges,
    length(path) AS depth
    ORDER BY depth ASC
    LIMIT $query_limit
    """
