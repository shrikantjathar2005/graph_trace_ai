"""
Cypher queries and parameter binders for Test Intelligence (Milestone 2.6).

Handles batch tagging of discovered test nodes, transactional persistence of
TESTS relationships, forward/reverse test traceability, unmapped code detection,
and snapshot-isolated coverage metrics calculation.
"""

from typing import Any, Dict, List, Optional, Tuple


BATCH_TAG_TEST_NODES = """
UNWIND $batch AS item
MATCH (n {id: item.id, snapshot_id: item.snapshot_id})
SET n:TestCase,
    n.is_test = true,
    n.test_framework = item.framework,
    n.discovery_method = item.discovery_method,
    n.test_name = item.test_name
"""

BATCH_PERSIST_TEST_MAPPINGS = """
UNWIND $batch AS m
MATCH (test {id: m.test_entity_id, snapshot_id: m.snapshot_id})
MATCH (code {id: m.code_entity_id, snapshot_id: m.snapshot_id})
MERGE (test)-[r:TESTS {id: m.id}]->(code)
ON CREATE SET
    r.snapshot_id = m.snapshot_id,
    r.repository_id = m.repository_id,
    r.status = m.status,
    r.mapping_method = m.mapping_method,
    r.evidence = m.evidence,
    r.call_site_line = m.call_site_line,
    r.call_site_column = m.call_site_column,
    r.confidence = m.confidence,
    r.created_at = m.created_at
"""

GET_CALLS_FROM_TEST_ENTITIES = """
MATCH (t {snapshot_id: $snapshot_id})-[r:CALLS {snapshot_id: $snapshot_id}]->(c {snapshot_id: $snapshot_id})
WHERE (t:TestCase OR t.is_test = true)
  AND NOT (c:TestCase OR c.is_test = true)
  AND NOT (coalesce(c.file_path, c.path) =~ '(?i).*(tests?/|test_|_test\\.py).*')
RETURN t.id AS test_id,
       coalesce(t.test_name, t.name) AS test_name,
       coalesce(t.file_path, t.path) AS test_file,
       c.id AS code_id,
       c.name AS code_name,
       r.start_line AS call_line,
       r.start_column AS call_col
"""

COUNT_DISCOVERED_TESTS = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (t {snapshot_id: s.id})
WHERE (t:TestCase OR t.is_test = true)
  AND ($framework IS NULL OR t.test_framework = $framework)
RETURN count(t) AS total
"""

GET_DISCOVERED_TESTS = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (t {snapshot_id: s.id})
WHERE (t:TestCase OR t.is_test = true)
  AND ($framework IS NULL OR t.test_framework = $framework)
RETURN t.id AS id,
       coalesce(t.test_name, t.name) AS test_name,
       coalesce(t.test_framework, 'unknown') AS framework,
       coalesce(t.file_path, t.path) AS file_path,
       t.start_line AS start_line,
       t.end_line AS end_line,
       t.snapshot_id AS snapshot_id,
       coalesce(t.discovery_method, 'convention') AS discovery_method,
       t.class_name AS class_name,
       coalesce(t.is_nested, false) AS is_nested,
       t.docstring AS docstring
ORDER BY file_path ASC, start_line ASC
SKIP $offset LIMIT $limit
"""

GET_TEST_BY_ID = """
MATCH (t {id: $test_id, snapshot_id: $snapshot_id})
WHERE t:TestCase OR t.is_test = true
RETURN t.id AS id,
       coalesce(t.test_name, t.name) AS test_name,
       coalesce(t.test_framework, 'unknown') AS framework,
       coalesce(t.file_path, t.path) AS file_path,
       t.start_line AS start_line,
       t.end_line AS end_line,
       t.snapshot_id AS snapshot_id,
       coalesce(t.discovery_method, 'convention') AS discovery_method,
       t.class_name AS class_name,
       coalesce(t.is_nested, false) AS is_nested,
       t.docstring AS docstring
"""

GET_MAPPINGS_FOR_TEST = """
MATCH (t {id: $test_id, snapshot_id: $snapshot_id})-[r:TESTS]->(c)
RETURN r.id AS mapping_id,
       r.status AS status,
       r.mapping_method AS mapping_method,
       r.evidence AS evidence,
       r.call_site_line AS call_site_line,
       r.call_site_column AS call_site_column,
       r.confidence AS confidence,
       r.verification_notes AS verification_notes,
       r.created_at AS created_at,
       r.updated_at AS updated_at,
       r.verified_at AS verified_at,
       r.verified_by AS verified_by,
       c.id AS code_entity_id,
       c.name AS code_entity_name,
       coalesce(head([lbl IN labels(c) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(c)[0]) AS code_entity_type,
       coalesce(c.file_path, c.path) AS code_entity_file,
       c.start_line AS code_entity_start_line,
       c.end_line AS code_entity_end_line
ORDER BY c.name ASC
"""

GET_DIRECT_TESTS_FOR_ENTITY = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (t)-[r:TESTS {snapshot_id: s.id}]->(c {id: $entity_id, snapshot_id: s.id})
RETURN t.id AS test_id,
       coalesce(t.test_name, t.name) AS test_name,
       coalesce(t.test_framework, 'unknown') AS framework,
       coalesce(t.file_path, t.path) AS file_path,
       t.start_line AS start_line,
       t.end_line AS end_line,
       t.snapshot_id AS snapshot_id,
       coalesce(t.discovery_method, 'convention') AS discovery_method,
       t.class_name AS class_name,
       coalesce(t.is_nested, false) AS is_nested,
       t.docstring AS docstring,
       r.id AS mapping_id,
       r.status AS status,
       r.mapping_method AS mapping_method,
       r.evidence AS evidence,
       r.confidence AS confidence,
       r.verification_notes AS verification_notes,
       r.created_at AS created_at,
       r.updated_at AS updated_at,
       r.verified_at AS verified_at,
       r.verified_by AS verified_by,
       true AS is_direct
ORDER BY test_name ASC
"""

GET_INDIRECT_TESTS_FOR_ENTITY = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (t)-[r:TESTS {snapshot_id: s.id}]->(dep {snapshot_id: s.id})-[:CALLS*1..3 {snapshot_id: s.id}]->(c {id: $entity_id, snapshot_id: s.id})
WHERE NOT (t)-[:TESTS {snapshot_id: s.id}]->(c)
  AND r.status <> 'rejected'
RETURN DISTINCT t.id AS test_id,
       coalesce(t.test_name, t.name) AS test_name,
       coalesce(t.test_framework, 'unknown') AS framework,
       coalesce(t.file_path, t.path) AS file_path,
       t.start_line AS start_line,
       t.end_line AS end_line,
       t.snapshot_id AS snapshot_id,
       coalesce(t.discovery_method, 'convention') AS discovery_method,
       t.class_name AS class_name,
       coalesce(t.is_nested, false) AS is_nested,
       t.docstring AS docstring,
       r.id AS mapping_id,
       r.status AS status,
       r.mapping_method AS mapping_method,
       r.evidence AS evidence,
       r.confidence AS confidence,
       r.verification_notes AS verification_notes,
       r.created_at AS created_at,
       r.updated_at AS updated_at,
       r.verified_at AS verified_at,
       r.verified_by AS verified_by,
       false AS is_direct
ORDER BY test_name ASC
LIMIT 100
"""

CREATE_MANUAL_TEST_MAPPING = """
MATCH (test {id: $test_entity_id, snapshot_id: $snapshot_id})
MATCH (code {id: $code_entity_id, snapshot_id: $snapshot_id})
CREATE (test)-[r:TESTS {
    id: $mapping_id,
    snapshot_id: $snapshot_id,
    repository_id: $repository_id,
    status: $status,
    mapping_method: $mapping_method,
    evidence: $evidence,
    call_site_line: $call_site_line,
    call_site_column: $call_site_column,
    confidence: $confidence,
    verification_notes: $verification_notes,
    created_at: $created_at,
    verified_at: $verified_at,
    verified_by: $verified_by
}]->(code)
RETURN r.id AS id, r.status AS status
"""

GET_TEST_MAPPING_BY_ID = """
MATCH (test)-[r:TESTS {id: $mapping_id}]->(code)
RETURN r.id AS id,
       test.id AS test_entity_id,
       code.id AS code_entity_id,
       r.snapshot_id AS snapshot_id,
       r.repository_id AS repository_id,
       r.status AS status,
       r.mapping_method AS mapping_method,
       r.evidence AS evidence,
       r.call_site_line AS call_site_line,
       r.call_site_column AS call_site_column,
       r.confidence AS confidence,
       r.verification_notes AS verification_notes,
       r.created_at AS created_at,
       r.updated_at AS updated_at,
       r.verified_at AS verified_at,
       r.verified_by AS verified_by
"""

UPDATE_TEST_MAPPING_STATUS = """
MATCH ()-[r:TESTS {id: $mapping_id}]->()
SET r.status = $status,
    r.verification_notes = coalesce($verification_notes, r.verification_notes),
    r.verified_by = coalesce($verified_by, r.verified_by),
    r.verified_at = coalesce($verified_at, r.verified_at),
    r.updated_at = $updated_at
RETURN r.id AS id,
       r.status AS status,
       r.snapshot_id AS snapshot_id,
       r.verification_notes AS verification_notes,
       r.verified_by AS verified_by,
       r.verified_at AS verified_at,
       r.updated_at AS updated_at
"""

DELETE_TEST_MAPPING = """
MATCH ()-[r:TESTS {id: $mapping_id}]->()
DELETE r
RETURN count(r) AS deleted_count
"""

GET_ELIGIBLE_CODE_ENTITIES_COUNT = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (n {snapshot_id: s.id})
WHERE (n:Function OR n:Method OR n:Class)
  AND NOT n:TestCase
  AND NOT (coalesce(n.file_path, n.path) =~ '(?i).*(tests?/|test_|_test\\.py|conftest\\.py).*')
RETURN count(n) AS total
"""

GET_VERIFIED_CODE_ENTITIES_COUNT = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (t)-[r:TESTS {snapshot_id: s.id, status: 'verified'}]->(c {snapshot_id: s.id})
WHERE (c:Function OR c:Method OR c:Class)
  AND NOT c:TestCase
  AND NOT (coalesce(c.file_path, c.path) =~ '(?i).*(tests?/|test_|_test\\.py|conftest\\.py).*')
RETURN count(DISTINCT c) AS total
"""

GET_PROPOSED_CODE_ENTITIES_COUNT = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (t)-[r:TESTS {snapshot_id: s.id, status: 'proposed'}]->(c {snapshot_id: s.id})
WHERE (c:Function OR c:Method OR c:Class)
  AND NOT c:TestCase
  AND NOT (coalesce(c.file_path, c.path) =~ '(?i).*(tests?/|test_|_test\\.py|conftest\\.py).*')
  AND NOT (()-[:TESTS {snapshot_id: s.id, status: 'verified'}]->(c))
RETURN count(DISTINCT c) AS total
"""

GET_MAPPING_COUNTS_BY_STATUS = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH ()-[r:TESTS {snapshot_id: s.id}]->()
RETURN r.status AS status, count(r) AS count
"""

COUNT_UNMAPPED_CODE_ENTITIES = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (c {snapshot_id: s.id})
WHERE (c:Function OR c:Method OR c:Class)
  AND NOT c:TestCase
  AND NOT (coalesce(c.file_path, c.path) =~ '(?i).*(tests?/|test_|_test\\.py|conftest\\.py).*')
  AND NOT (()-[:TESTS {snapshot_id: s.id, status: 'verified'}]->(c))
RETURN count(c) AS total
"""

GET_UNMAPPED_CODE_ENTITIES = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (c {snapshot_id: s.id})
WHERE (c:Function OR c:Method OR c:Class)
  AND NOT c:TestCase
  AND NOT (coalesce(c.file_path, c.path) =~ '(?i).*(tests?/|test_|_test\\.py|conftest\\.py).*')
  AND NOT (()-[:TESTS {snapshot_id: s.id, status: 'verified'}]->(c))
OPTIONAL MATCH (t)-[r_prop:TESTS {snapshot_id: s.id, status: 'proposed'}]->(c)
WITH c, count(r_prop) AS proposed_count
RETURN c.id AS id,
       c.name AS name,
       coalesce(head([lbl IN labels(c) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(c)[0]) AS type,
       coalesce(c.file_path, c.path) AS file_path,
       c.start_line AS start_line,
       c.end_line AS end_line,
       proposed_count > 0 AS has_proposed_mapping,
       proposed_count AS proposed_test_count
ORDER BY file_path ASC, start_line ASC
SKIP $offset LIMIT $limit
"""

COUNT_REQUIREMENT_TEST_TRACEABILITY = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (req:Requirement {repository_id: s.repository_id})-[imp:IMPLEMENTS {snapshot_id: $snapshot_id}]->(c {snapshot_id: $snapshot_id})
RETURN count(DISTINCT req) AS total
"""

GET_REQUIREMENT_TEST_TRACEABILITY = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (req:Requirement {repository_id: s.repository_id})-[imp:IMPLEMENTS {snapshot_id: $snapshot_id}]->(c {snapshot_id: $snapshot_id})
OPTIONAL MATCH (t)-[test_rel:TESTS {snapshot_id: $snapshot_id}]->(c)
WHERE test_rel IS NULL OR test_rel.status <> 'rejected'
RETURN req.id AS requirement_id,
       req.title AS requirement_title,
       coalesce(req.external_id, req.requirement_id) AS requirement_external_id,
       c.id AS implementing_entity_id,
       c.name AS implementing_entity_name,
       coalesce(head([lbl IN labels(c) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(c)[0]) AS implementing_entity_type,
       coalesce(c.file_path, c.path) AS implementing_file_path,
       t.id AS test_entity_id,
       coalesce(t.test_name, t.name) AS test_name,
       coalesce(t.file_path, t.path) AS test_file,
       test_rel.status AS test_mapping_status,
       (imp.status = 'verified' AND test_rel.status = 'verified') AS has_verified_test
ORDER BY requirement_external_id ASC, implementing_entity_name ASC
SKIP $offset LIMIT $limit
"""

GET_TESTS_FOR_IMPACTED_ENTITIES = """
UNWIND $entity_ids AS eid
MATCH (t)-[r:TESTS {snapshot_id: $snapshot_id}]->(c {id: eid, snapshot_id: $snapshot_id})
RETURN eid AS entity_id,
       t.id AS test_entity_id,
       coalesce(t.test_name, t.name) AS test_name,
       coalesce(t.file_path, t.path) AS test_file,
       coalesce(t.test_framework, 'unknown') AS framework,
       r.id AS mapping_id,
       r.status AS mapping_status,
       r.evidence AS evidence,
       true AS is_direct
"""
