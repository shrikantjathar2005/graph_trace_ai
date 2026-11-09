"""
Cypher query templates and builders for the Deterministic Change Impact Analysis Engine.

Enforces strict security validation for dynamic Cypher identifiers, parameterization,
snapshot isolation, and bounded reverse variable-length path expansion.

Distinction between Parameterization and Validated Query Construction:
    Neo4j Cypher grammar requires variable-length relationship range bounds to be literal
    integers in the query pattern (e.g. `*1..3`). Range limits cannot be passed as Cypher
    parameters (`$param`). Therefore, traversal depth is strictly validated and clamped
    to [1, 10] via `clamp_depth()` prior to safe template construction. Similarly, relationship
    types are verified against a strict schema allowlist via `validate_impact_relationship_types()`.
    All user arguments, snapshot IDs, target IDs, result limits, and boolean flags remain
    strictly parameterized.
"""

from typing import Iterable, List, Optional, Set
from src.graph.schema import validate_node_label, validate_relationship_type, ALLOWLIST_NODE_LABELS

# Supported relationship types for change impact analysis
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


def build_impact_analysis_query(
    rel_types: Iterable[str],
    max_depth: int,
    target_label: Optional[str] = None,
) -> str:
    """
    Construct Cypher for bounded variable-length reverse dependency traversal.

    Why:
        If entity B calls, imports, or extends entity A, modifying A may affect B.
        Therefore, impact analysis traverses incoming dependency relationships
        (from impacted dependents toward the changed target component).

    Execution Characteristics:
        - Structural Range Bounds: Safe literal bounds `1..{safe_depth}` (clamped 1-10)
          because Cypher syntax does not allow range parameters in pattern expressions.
        - Index-Backed Target Seeking: Anchors the target entity with `:TargetLabel` when
          known, utilizing `NodeUniqueIndexSeek` (O(log N) tree index lookup) to avoid
          sequential `AllNodesScan` (O(N) table scan).
        - Candidate Path Exploration: Traverses incoming edges with worst-case candidate
          path enumeration scaling with branching factor b up to O(b^D).
        - Stable Representative Path Selection: Groups by `impacted` and sorts candidate
          paths by `depth ASC, node_ids ASC, rel_ids ASC`. Minimum depth is always preferred;
          equal-depth paths break ties deterministically using entity and relationship IDs.
        - Cypher-Side Distinct Limiting: Eagerly aggregates paths per impacted entity
          (`collect(path)`) before the `Top` operator applies `LIMIT $max_entities` to distinct
          entities. Note: Peak DBMS memory scales with candidate paths collected prior to
          aggregation, while final returned payload size is strictly O(K).
        - Snapshot Isolation: Enforces snapshot matching across target, impacted node,
          intermediate nodes, and all traversed relationships.

    Args:
        rel_types: Iterable of validated relationship types (CALLS, IMPORTS, EXTENDS).
        max_depth: Maximum reverse path length (clamped 1 to 10).
        target_label: Optional validated label for target node (e.g. Function, Class).

    Returns:
        Parameterized Cypher query string returning ordered paths, nodes, edges, and depth.
    """
    validated = validate_impact_relationship_types(rel_types)
    pattern = "|".join(validated)
    safe_depth = clamp_depth(max_depth)

    target_label_clause = ""
    if target_label and target_label in ALLOWLIST_NODE_LABELS:
        target_label_clause = f":{validate_node_label(target_label)}"

    return f"""
    MATCH (s:Snapshot {{id: $snapshot_id, status: 'completed'}})
    MATCH (target{target_label_clause} {{id: $target_entity_id, snapshot_id: $snapshot_id}})
    MATCH path = (impacted)-[rels:{pattern}*1..{safe_depth}]->(target)
    WHERE impacted.id <> $target_entity_id
      AND impacted.snapshot_id = $snapshot_id
      AND all(n IN nodes(path) WHERE n.snapshot_id = $snapshot_id)
      AND all(r IN rels WHERE r.snapshot_id = $snapshot_id
                AND (NOT $deterministic_only OR (r.relationship_nature = 'deterministic' AND r.resolution_status = 'deterministic')))
    WITH impacted, path, length(path) AS depth,
         [n IN nodes(path) | n.id] AS node_ids,
         [r IN relationships(path) | r.id] AS rel_ids
    ORDER BY depth ASC, node_ids ASC, rel_ids ASC
    WITH impacted, head(collect(path)) AS shortest_path, min(depth) AS min_depth
    ORDER BY min_depth ASC, coalesce(impacted.name, impacted.id) ASC, impacted.id ASC
    LIMIT $max_entities
    RETURN [n IN nodes(shortest_path) | {{
        id: n.id,
        name: coalesce(n.name, n.path, n.id),
        type: labels(n)[0],
        qualified_name: n.qualified_name,
        file_path: coalesce(n.file_path, n.path),
        start_line: n.start_line,
        end_line: n.end_line,
        symbol_key: n.symbol_key
    }}] AS nodes,
    [r IN relationships(shortest_path) | {{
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
    min_depth AS depth
    """
