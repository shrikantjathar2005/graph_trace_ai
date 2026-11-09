"""
Cypher query templates and builders for the Graph Traversal Engine.

Provides secure, parameterized Cypher statements enforcing bounded variable-length
path expansion, snapshot isolation, relationship type allowlists, and deterministic filtering.
Never interpolates unvalidated user strings into query text.
"""

from typing import Iterable, List
from src.graph.schema import validate_relationship_type


def validate_and_format_rel_types(rel_types: Iterable[str]) -> List[str]:
    """
    Validate an iterable of relationship types against the strict schema allowlist.

    Raises:
        ValueError: If any relationship type is disallowed.
    """
    validated = []
    for r in rel_types:
        validated.append(validate_relationship_type(r))
    if not validated:
        raise ValueError("At least one valid relationship type must be specified.")
    return validated


def clamp_depth(depth: int, min_val: int = 1, max_val: int = 10) -> int:
    """Clamp traversal depth within safe upper and lower bounds."""
    return max(min_val, min(depth, max_val))


def clamp_limit(limit: int, min_val: int = 1, max_val: int = 1000) -> int:
    """Clamp result limit within safe bounds."""
    return max(min_val, min(limit, max_val))


# ------------------------------------------------------------------------------
# 1. Direct 1-Hop Traversal Queries
# ------------------------------------------------------------------------------

DIRECT_OUTGOING_QUERY = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (src {id: $entity_id, snapshot_id: $snapshot_id})
MATCH (src)-[r]->(tgt)
WHERE r.snapshot_id = $snapshot_id
  AND type(r) IN $allowed_types
  AND (NOT $deterministic_only OR r.relationship_nature = 'deterministic')
RETURN tgt.id AS target_id,
       tgt.name AS target_name,
       labels(tgt)[0] AS target_type,
       tgt.file_path AS target_file,
       tgt.start_line AS target_start_line,
       tgt.end_line AS target_end_line,
       tgt.symbol_key AS target_symbol_key,
       type(r) AS relationship_type,
       r.id AS relationship_id,
       r.source_file AS source_file,
       r.start_line AS start_line,
       r.end_line AS end_line,
       r.start_column AS start_column,
       r.end_column AS end_column,
       r.extraction_method AS extraction_method,
       r.resolution_status AS resolution_status,
       r.relationship_nature AS relationship_nature,
       r.confidence AS confidence,
       r.snapshot_id AS snapshot_id
LIMIT $limit
"""

DIRECT_INCOMING_QUERY = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (tgt {id: $entity_id, snapshot_id: $snapshot_id})
MATCH (src)-[r]->(tgt)
WHERE r.snapshot_id = $snapshot_id
  AND type(r) IN $allowed_types
  AND (NOT $deterministic_only OR r.relationship_nature = 'deterministic')
RETURN src.id AS source_id,
       src.name AS source_name,
       labels(src)[0] AS source_type,
       src.file_path AS source_file,
       src.start_line AS source_start_line,
       src.end_line AS source_end_line,
       src.symbol_key AS source_symbol_key,
       type(r) AS relationship_type,
       r.id AS relationship_id,
       r.source_file AS source_file_edge,
       r.start_line AS start_line,
       r.end_line AS end_line,
       r.start_column AS start_column,
       r.end_column AS end_column,
       r.extraction_method AS extraction_method,
       r.resolution_status AS resolution_status,
       r.relationship_nature AS relationship_nature,
       r.confidence AS confidence,
       r.snapshot_id AS snapshot_id
LIMIT $limit
"""


# ------------------------------------------------------------------------------
# 2. Multi-Hop Traversal Query Builder
# ------------------------------------------------------------------------------

def build_multihop_outgoing_query(max_depth: int) -> str:
    """
    Construct Cypher for bounded variable-length outgoing path traversal.
    """
    safe_depth = clamp_depth(max_depth)
    return f"""
    MATCH (s:Snapshot {{id: $snapshot_id, status: 'completed'}})
    MATCH (src {{id: $entity_id, snapshot_id: $snapshot_id}})
    MATCH path = (src)-[rels*1..{safe_depth}]->(tgt)
    WHERE all(r IN rels WHERE r.snapshot_id = $snapshot_id
              AND type(r) IN $allowed_types
              AND (NOT $deterministic_only OR r.relationship_nature = 'deterministic'))
    RETURN [n IN nodes(path) | {{
        id: n.id,
        name: n.name,
        type: labels(n)[0],
        file_path: n.file_path,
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
    LIMIT $limit
    """


def build_multihop_incoming_query(max_depth: int) -> str:
    """
    Construct Cypher for bounded variable-length incoming path traversal.
    """
    safe_depth = clamp_depth(max_depth)
    return f"""
    MATCH (s:Snapshot {{id: $snapshot_id, status: 'completed'}})
    MATCH (tgt {{id: $entity_id, snapshot_id: $snapshot_id}})
    MATCH path = (src)-[rels*1..{safe_depth}]->(tgt)
    WHERE all(r IN rels WHERE r.snapshot_id = $snapshot_id
              AND type(r) IN $allowed_types
              AND (NOT $deterministic_only OR r.relationship_nature = 'deterministic'))
    RETURN [n IN nodes(path) | {{
        id: n.id,
        name: n.name,
        type: labels(n)[0],
        file_path: n.file_path,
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
    LIMIT $limit
    """


# ------------------------------------------------------------------------------
# 3. Path Finding Query Builder
# ------------------------------------------------------------------------------

def build_path_finding_query(max_depth: int) -> str:
    """
    Construct Cypher to find paths between start_entity_id and target_entity_id.
    """
    safe_depth = clamp_depth(max_depth)
    return f"""
    MATCH (s:Snapshot {{id: $snapshot_id, status: 'completed'}})
    MATCH (src {{id: $start_entity_id, snapshot_id: $snapshot_id}})
    MATCH (tgt {{id: $target_entity_id, snapshot_id: $snapshot_id}})
    MATCH path = (src)-[rels*1..{safe_depth}]->(tgt)
    WHERE all(r IN rels WHERE r.snapshot_id = $snapshot_id
              AND type(r) IN $allowed_types
              AND (NOT $deterministic_only OR r.relationship_nature = 'deterministic'))
    RETURN [n IN nodes(path) | {{
        id: n.id,
        name: n.name,
        type: labels(n)[0],
        file_path: n.file_path,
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
    length(path) AS path_length
    ORDER BY path_length ASC
    LIMIT $limit
    """


# ------------------------------------------------------------------------------
# 4. Cycle Detection Query Builder
# ------------------------------------------------------------------------------

def build_cycle_detection_query(rel_type: str, max_depth: int) -> str:
    """
    Construct Cypher to detect closed dependency cycles for a specific relationship type.
    """
    validated_type = validate_relationship_type(rel_type)
    safe_depth = clamp_depth(max_depth)
    return f"""
    MATCH (s:Snapshot {{id: $snapshot_id, status: 'completed'}})
    MATCH path = (start)-[rels:{validated_type}*1..{safe_depth}]->(start)
    WHERE all(r IN rels WHERE r.snapshot_id = $snapshot_id
              AND (NOT $deterministic_only OR r.relationship_nature = 'deterministic'))
    RETURN [n IN nodes(path) | {{
        id: n.id,
        name: n.name,
        type: labels(n)[0],
        file_path: n.file_path,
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
    length(path) AS cycle_length
    ORDER BY cycle_length ASC
    LIMIT $limit
    """


# ------------------------------------------------------------------------------
# 5. Class Inheritance Hierarchy Queries
# ------------------------------------------------------------------------------

def build_ancestor_hierarchy_query(max_depth: int) -> str:
    """
    Construct Cypher to traverse upward through superclasses via EXTENDS edges.
    """
    safe_depth = clamp_depth(max_depth)
    return f"""
    MATCH (s:Snapshot {{id: $snapshot_id, status: 'completed'}})
    MATCH (target_cls:Class {{id: $class_id, snapshot_id: $snapshot_id}})
    MATCH path = (target_cls)-[rels:EXTENDS*1..{safe_depth}]->(anc:Class)
    WHERE all(r IN rels WHERE r.snapshot_id = $snapshot_id
              AND (NOT $deterministic_only OR r.relationship_nature = 'deterministic'))
    RETURN anc.id AS class_id,
           anc.name AS class_name,
           anc.file_path AS file_path,
           anc.start_line AS start_line,
           length(path) AS distance,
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
           }}] AS edges
    ORDER BY distance ASC
    LIMIT $limit
    """


def build_descendant_hierarchy_query(max_depth: int) -> str:
    """
    Construct Cypher to traverse downward through subclasses via incoming EXTENDS edges.
    """
    safe_depth = clamp_depth(max_depth)
    return f"""
    MATCH (s:Snapshot {{id: $snapshot_id, status: 'completed'}})
    MATCH (target_cls:Class {{id: $class_id, snapshot_id: $snapshot_id}})
    MATCH path = (desc:Class)-[rels:EXTENDS*1..{safe_depth}]->(target_cls)
    WHERE all(r IN rels WHERE r.snapshot_id = $snapshot_id
              AND (NOT $deterministic_only OR r.relationship_nature = 'deterministic'))
    RETURN desc.id AS class_id,
           desc.name AS class_name,
           desc.file_path AS file_path,
           desc.start_line AS start_line,
           length(path) AS distance,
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
           }}] AS edges
    ORDER BY distance ASC
    LIMIT $limit
    """


# ------------------------------------------------------------------------------
# 6. Entity Metadata & Existence Query
# ------------------------------------------------------------------------------

GET_ENTITY_METADATA_QUERY = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (n {id: $entity_id, snapshot_id: $snapshot_id})
RETURN n.id AS id,
       n.name AS name,
       labels(n)[0] AS type,
       n.file_path AS file_path,
       n.start_line AS start_line,
       n.end_line AS end_line,
       n.symbol_key AS symbol_key
LIMIT 1
"""
