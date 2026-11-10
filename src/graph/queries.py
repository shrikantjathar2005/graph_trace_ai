"""
Parameterized Cypher query templates and builders for GraphTrace AI.

Separates all query construction from business logic, ensuring safe parameterization,
strict allowlist validation of node labels and relationship types, and enforcing that
only completed snapshots expose graph structures to downstream queries.
"""

from src.graph.schema import validate_node_label, validate_relationship_type

# --- Snapshot Lifecycle Queries ---

MERGE_REPOSITORY = """
MERGE (r:Repository {id: $repository_id})
ON CREATE SET r.name = $name, r.created_at = $created_at
ON MATCH SET r.name = $name
RETURN r.id AS id
"""

MERGE_SNAPSHOT = """
MERGE (s:Snapshot {id: $snapshot_id})
ON CREATE SET s.repository_id = $repository_id,
              s.repository_name = $repository_name,
              s.content_hash = $content_hash,
              s.status = $status,
              s.created_at = $created_at,
              s.node_count = 0,
              s.relationship_count = 0,
              s.error_message = null
ON MATCH SET s.status = $status,
             s.updated_at = $updated_at,
             s.error_message = null
RETURN s.id AS id
"""

UPDATE_SNAPSHOT_COMPLETION = """
MATCH (s:Snapshot {id: $snapshot_id})
SET s.status = $status,
    s.updated_at = $updated_at,
    s.node_count = $node_count,
    s.relationship_count = $relationship_count,
    s.unresolved_count = $unresolved_count,
    s.error_message = $error_message
RETURN s.id AS id
"""

LINK_SNAPSHOT_REPOSITORY = """
MATCH (r:Repository {id: $repository_id})
MATCH (s:Snapshot {id: $snapshot_id})
MERGE (r)-[rel:CONTAINS {id: $rel_id}]->(s)
ON CREATE SET rel.created_at = $created_at
RETURN rel.id AS id
"""

RECORD_UNRESOLVED_REFERENCES = """
MATCH (s:Snapshot {id: $snapshot_id})
SET s.unresolved_references_json = $unresolved_json
RETURN s.id AS id
"""

# --- Batch Node Persistence Builders ---

def build_unwind_nodes_query(label: str) -> str:
    """
    Construct an UNWIND batch query for merging nodes with a validated label.
    """
    validated_label = validate_node_label(label)
    return f"""
    UNWIND $batch AS item
    MERGE (n:{validated_label} {{id: item.id}})
    ON CREATE SET n += item.properties
    ON MATCH SET n += item.properties
    RETURN count(n) AS persisted_count
    """


# --- Batch Relationship Persistence Builders ---

def build_unwind_relationships_query(rel_type: str) -> str:
    """
    Construct an UNWIND batch query for merging relationships of a specific type.
    Ensures that relationship identity is based on relationship_id so that multiple
    call sites between the same caller and callee are each preserved.
    """
    validated_type = validate_relationship_type(rel_type)
    return f"""
    UNWIND $batch AS item
    MATCH (src {{id: item.source_id}})
    MATCH (tgt {{id: item.target_id}})
    MERGE (src)-[r:{validated_type} {{id: item.id}}]->(tgt)
    ON CREATE SET r += item.properties
    ON MATCH SET r += item.properties
    RETURN count(r) AS persisted_count
    """


# --- Graph Retrieval and Verification Queries ---
# Crucial Invariant: Detailed graph structure queries MUST guard on s.status = 'completed'
# so that failed or in-progress staging snapshots never expose partial data.

LIST_SNAPSHOTS_BY_REPO = """
MATCH (s:Snapshot {repository_id: $repository_id})
RETURN s.id AS snapshot_id,
       s.repository_id AS repository_id,
       s.repository_name AS repository_name,
       s.content_hash AS content_hash,
       s.status AS status,
       s.created_at AS created_at,
       s.node_count AS node_count,
       s.relationship_count AS relationship_count,
       s.error_message AS error_message
ORDER BY s.created_at DESC
"""

GET_SNAPSHOT_BY_ID = """
MATCH (s:Snapshot {id: $snapshot_id})
RETURN s.id AS snapshot_id,
       s.repository_id AS repository_id,
       s.repository_name AS repository_name,
       s.content_hash AS content_hash,
       s.status AS status,
       s.created_at AS created_at,
       s.node_count AS node_count,
       s.relationship_count AS relationship_count,
       s.error_message AS error_message
"""

GET_CLASSES_AND_FUNCTIONS_BY_SNAPSHOT = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (n)
WHERE (n:Class OR n:Function OR n:Method) AND n.snapshot_id = s.id
RETURN n.id AS id,
       coalesce(head([lbl IN labels(n) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(n)[0]) AS label,
       n.name AS name,
       n.qualified_name AS qualified_name,
       n.file_path AS file_path,
       n.start_line AS start_line,
       n.end_line AS end_line,
       n.symbol_key AS symbol_key,
       n.docstring AS docstring
ORDER BY n.file_path ASC, n.start_line ASC
"""

FIND_OUTGOING_DEPENDENCIES = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (src {id: $entity_id})-[r]->(tgt)
WHERE r.snapshot_id = s.id
RETURN tgt.id AS target_id,
       tgt.name AS target_name,
       labels(tgt)[0] AS target_type,
       type(r) AS relationship_type,
       tgt.file_path AS target_file,
       tgt.start_line AS target_start_line,
       r.id AS relationship_id,
       coalesce(r.relationship_nature, 'deterministic') AS relationship_nature,
       coalesce(r.resolution_status, 'deterministic') AS resolution_status
ORDER BY r.start_line ASC, coalesce(r.start_column, 0) ASC
"""

FIND_INCOMING_CALLERS = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (caller)-[r:CALLS]->(callee {id: $entity_id})
WHERE r.snapshot_id = s.id
RETURN caller.id AS caller_id,
       caller.name AS caller_name,
       labels(caller)[0] AS caller_type,
       r.source_file AS caller_file,
       caller.start_line AS caller_start_line,
       r.start_line AS call_site_line,
       r.start_column AS call_site_column,
       r.id AS relationship_id,
       r.confidence AS confidence,
       coalesce(r.relationship_nature, 'deterministic') AS relationship_nature,
       coalesce(r.resolution_status, 'deterministic') AS resolution_status
ORDER BY r.source_file ASC, r.start_line ASC, coalesce(r.start_column, 0) ASC
"""

GET_RELATIONSHIP_EVIDENCE = """
MATCH (src)-[r {id: $relationship_id}]->(tgt)
RETURN r.id AS relationship_id,
       src.id AS source_entity_id,
       tgt.id AS target_entity_id,
       type(r) AS relationship_type,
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
"""

COUNT_NODES_AND_RELATIONSHIPS_BY_SNAPSHOT = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
CALL (s) {
    MATCH (n)
    WHERE n.snapshot_id = s.id
    RETURN coalesce(head([lbl IN labels(n) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(n)[0]) AS node_type, count(n) AS node_count
}
RETURN collect({type: node_type, count: node_count}) AS nodes
"""

COUNT_RELATIONSHIPS_BY_SNAPSHOT = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
CALL (s) {
    MATCH ()-[r]->()
    WHERE r.snapshot_id = s.id
    RETURN type(r) AS rel_type, count(r) AS rel_count
}
RETURN collect({type: rel_type, count: rel_count}) AS relationships
"""

LIST_ALL_REPOSITORIES = """
MATCH (r:Repository)
OPTIONAL MATCH (r)-[:HAS_SNAPSHOT]->(s:Snapshot)
RETURN r.id AS repository_id,
       r.name AS name,
       r.created_at AS created_at,
       count(s) AS snapshot_count
ORDER BY r.name ASC
"""

GET_ENTITY_BY_ID = """
MATCH (n {id: $entity_id})
WHERE (n:SourceFile OR n:Module OR n:Class OR n:Function OR n:Method)
RETURN n.id AS id,
       coalesce(n.name, n.path, n.id) AS name,
       n.qualified_name AS qualified_name,
       labels(n)[0] AS type,
       coalesce(n.file_path, n.path) AS file_path,
       n.start_line AS start_line,
       n.end_line AS end_line,
       n.symbol_key AS symbol_key,
       n.snapshot_id AS snapshot_id,
       n.docstring AS docstring
LIMIT 1
"""

SEARCH_ENTITIES_BY_SNAPSHOT = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (n)
WHERE (n:SourceFile OR n:Module OR n:Class OR n:Function OR n:Method)
  AND n.snapshot_id = s.id
  AND ($entity_type IS NULL OR $entity_type IN labels(n))
  AND ($file_path IS NULL OR coalesce(n.file_path, n.path) CONTAINS $file_path)
  AND ($query IS NULL OR toLower(coalesce(n.name, n.path, '')) CONTAINS toLower($query) OR toLower(coalesce(n.qualified_name, '')) CONTAINS toLower($query))
RETURN n.id AS id,
       coalesce(n.name, n.path, n.id) AS name,
       n.qualified_name AS qualified_name,
       coalesce(head([lbl IN labels(n) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(n)[0]) AS type,
       coalesce(n.file_path, n.path) AS file_path,
       n.start_line AS start_line,
       n.end_line AS end_line,
       n.symbol_key AS symbol_key,
       n.snapshot_id AS snapshot_id,
       n.docstring AS docstring
ORDER BY name ASC
SKIP $skip
LIMIT $limit
"""

COUNT_ENTITIES_BY_SNAPSHOT = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (n)
WHERE (n:SourceFile OR n:Module OR n:Class OR n:Function OR n:Method)
  AND n.snapshot_id = s.id
  AND ($entity_type IS NULL OR $entity_type IN labels(n))
  AND ($file_path IS NULL OR coalesce(n.file_path, n.path) CONTAINS $file_path)
  AND ($query IS NULL OR toLower(coalesce(n.name, n.path, '')) CONTAINS toLower($query) OR toLower(coalesce(n.qualified_name, '')) CONTAINS toLower($query))
RETURN count(n) AS total
"""

GET_SNAPSHOT_GRAPH = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
WITH s
MATCH (n)
WHERE n.snapshot_id = s.id AND (n:SourceFile OR n:Module OR n:Class OR n:Function OR n:Method)
WITH s, n LIMIT $node_limit
WITH s, collect(n) AS nodes
OPTIONAL MATCH (src)-[r]->(tgt)
WHERE r.snapshot_id = s.id AND src IN nodes AND tgt IN nodes
WITH nodes, collect(CASE WHEN r IS NOT NULL THEN {
    id: r.id,
    source_id: src.id,
    target_id: tgt.id,
    type: type(r),
    source_file: r.source_file,
    start_line: r.start_line,
    end_line: r.end_line,
    start_column: r.start_column,
    end_column: r.end_column,
    relationship_nature: coalesce(r.relationship_nature, 'deterministic'),
    confidence: coalesce(r.confidence, 1.0)
} END) AS raw_rels
RETURN size(nodes) AS node_count,
       [node IN nodes | {
           id: node.id,
           name: coalesce(node.name, node.path, node.id),
           qualified_name: node.qualified_name,
           type: coalesce(head([lbl IN labels(node) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(node)[0]),
           file_path: coalesce(node.file_path, node.path),
           start_line: node.start_line,
           end_line: node.end_line,
           symbol_key: node.symbol_key,
           snapshot_id: node.snapshot_id,
           docstring: node.docstring
       }] AS nodes,
       [rel IN raw_rels WHERE rel IS NOT NULL][0..$edge_limit] AS relationships
"""
