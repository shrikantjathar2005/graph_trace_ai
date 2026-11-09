"""
Cypher queries and builders for Requirement-to-Code Traceability (Milestone 2.5).

Implements forward traceability (Requirement -> Code Entities),
reverse traceability (Code Entity -> Requirements), implementation mapping lifecycle,
and auditable traceability coverage calculation.
"""

# Upsert requirement node and link to Repository
UPSERT_REQUIREMENT = """
MATCH (repo:Repository {id: $repository_id})
MERGE (r:Requirement {id: $id})
ON CREATE SET r.requirement_id = $requirement_id,
              r.external_id = $requirement_id,
              r.repository_id = $repository_id,
              r.requirement_set_id = $requirement_set_id,
              r.title = $title,
              r.description = $description,
              r.type = $type,
              r.priority = $priority,
              r.document_name = $document_name,
              r.document_format = $document_format,
              r.location = $location,
              r.content_hash = $content_hash,
              r.created_at = $created_at
ON MATCH SET r.document_format = $document_format,
             r.location = $location
MERGE (repo)-[rel:CONTAINS {id: 'rel_repo_req_' + $id}]->(r)
RETURN r.id AS id
"""

CHECK_EXISTING_REQUIREMENT = """
MATCH (r:Requirement {id: $id})
RETURN r.id AS id,
       r.content_hash AS content_hash,
       r.requirement_id AS requirement_id,
       r.requirement_set_id AS requirement_set_id,
       r.title AS title
"""

LIST_REQUIREMENTS_FOR_REPO = """
MATCH (repo:Repository {id: $repository_id})-[:CONTAINS]->(r:Requirement)
WHERE ($requirement_set_id IS NULL OR r.requirement_set_id = $requirement_set_id)
  AND ($type IS NULL OR r.type = $type)
  AND ($priority IS NULL OR r.priority = $priority)
  AND ($query IS NULL OR toLower(r.title) CONTAINS toLower($query) OR toLower(r.requirement_id) CONTAINS toLower($query) OR toLower(r.description) CONTAINS toLower($query))
RETURN r.id AS id,
       r.requirement_id AS requirement_id,
       coalesce(r.external_id, r.requirement_id) AS external_id,
       r.repository_id AS repository_id,
       r.requirement_set_id AS requirement_set_id,
       r.title AS title,
       r.description AS description,
       r.type AS type,
       r.priority AS priority,
       r.document_name AS document_name,
       coalesce(r.document_format, 'json') AS document_format,
       r.location AS location,
       r.content_hash AS content_hash,
       r.created_at AS created_at
ORDER BY r.requirement_id ASC
"""

GET_REQUIREMENT_BY_ID = """
MATCH (r:Requirement)
WHERE r.id = $req_id OR r.requirement_id = $req_id OR r.external_id = $req_id
RETURN r.id AS id,
       r.requirement_id AS requirement_id,
       coalesce(r.external_id, r.requirement_id) AS external_id,
       r.repository_id AS repository_id,
       r.requirement_set_id AS requirement_set_id,
       r.title AS title,
       r.description AS description,
       r.type AS type,
       r.priority AS priority,
       r.document_name AS document_name,
       coalesce(r.document_format, 'json') AS document_format,
       r.location AS location,
       r.content_hash AS content_hash,
       r.created_at AS created_at
"""

CREATE_IMPLEMENTATION_MAPPING = """
MATCH (r:Requirement {id: $req_id})
MATCH (target {id: $entity_id, snapshot_id: $snapshot_id})
CREATE (r)-[m:IMPLEMENTS {
    id: $mapping_id,
    requirement_id: r.requirement_id,
    code_entity_id: target.id,
    repository_id: r.repository_id,
    snapshot_id: $snapshot_id,
    status: $status,
    mapping_method: $mapping_method,
    evidence: $evidence,
    verification_notes: $verification_notes,
    created_at: $created_at,
    updated_at: $created_at,
    verified_at: $verified_at,
    verified_by: $verified_by,
    confidence: $confidence
}]->(target)
RETURN m.id AS mapping_id
"""

GET_MAPPING_BY_ID = """
MATCH (r:Requirement)-[m:IMPLEMENTS {id: $mapping_id}]->(target)
RETURN m.id AS id,
       m.requirement_id AS requirement_id,
       m.code_entity_id AS code_entity_id,
       m.repository_id AS repository_id,
       m.snapshot_id AS snapshot_id,
       m.status AS status,
       m.mapping_method AS mapping_method,
       m.evidence AS evidence,
       m.verification_notes AS verification_notes,
       m.created_at AS created_at,
       coalesce(m.updated_at, m.created_at) AS updated_at,
       m.verified_at AS verified_at,
       m.verified_by AS verified_by,
       m.confidence AS confidence,
       r.id AS requirement_node_id,
       target.id AS target_entity_id,
       coalesce(target.name, target.path, target.id) AS target_name,
       labels(target)[0] AS target_type
"""

UPDATE_MAPPING_STATUS = """
MATCH ()-[m:IMPLEMENTS {id: $mapping_id}]->()
SET m.status = $status,
    m.verified_at = $verified_at,
    m.verified_by = $verified_by,
    m.evidence = coalesce($evidence, m.evidence),
    m.verification_notes = coalesce($verification_notes, m.verification_notes),
    m.updated_at = $updated_at
RETURN m.id AS id,
       m.status AS status,
       m.evidence AS evidence,
       m.verification_notes AS verification_notes,
       m.verified_at AS verified_at,
       m.verified_by AS verified_by,
       m.updated_at AS updated_at
"""

DELETE_MAPPING = """
MATCH ()-[m:IMPLEMENTS {id: $mapping_id}]->()
DELETE m
RETURN count(m) AS deleted_count
"""

FORWARD_TRACEABILITY = """
MATCH (r:Requirement)
WHERE (r.id = $req_id OR r.requirement_id = $req_id OR r.external_id = $req_id)
MATCH (r)-[m:IMPLEMENTS]->(target {snapshot_id: $snapshot_id})
WHERE m.snapshot_id = $snapshot_id
RETURN m.id AS mapping_id,
       m.requirement_id AS requirement_id,
       m.code_entity_id AS code_entity_id,
       m.repository_id AS repository_id,
       m.snapshot_id AS snapshot_id,
       m.status AS status,
       m.mapping_method AS mapping_method,
       m.evidence AS evidence,
       m.verification_notes AS verification_notes,
       m.created_at AS created_at,
       coalesce(m.updated_at, m.created_at) AS updated_at,
       m.verified_at AS verified_at,
       m.verified_by AS verified_by,
       m.confidence AS confidence,
       target.id AS entity_id,
       coalesce(target.name, target.path, target.id) AS entity_name,
       labels(target)[0] AS entity_type,
       coalesce(target.file_path, target.path) AS file_path,
       target.start_line AS start_line,
       target.end_line AS end_line
ORDER BY target.start_line ASC, target.name ASC
"""

REVERSE_TRACEABILITY_DIRECT = """
MATCH (target {id: $entity_id, snapshot_id: $snapshot_id})
MATCH (r:Requirement)-[m:IMPLEMENTS {snapshot_id: $snapshot_id}]->(target)
RETURN m.id AS mapping_id,
       m.status AS mapping_status,
       m.mapping_method AS mapping_method,
       m.evidence AS evidence,
       m.verification_notes AS verification_notes,
       m.created_at AS mapping_created_at,
       coalesce(m.updated_at, m.created_at) AS mapping_updated_at,
       m.verified_at AS verified_at,
       m.verified_by AS verified_by,
       m.confidence AS confidence,
       r.id AS id,
       r.requirement_id AS requirement_id,
       coalesce(r.external_id, r.requirement_id) AS external_id,
       r.repository_id AS repository_id,
       r.requirement_set_id AS requirement_set_id,
       r.title AS title,
       r.description AS description,
       r.type AS type,
       r.priority AS priority,
       r.document_name AS document_name,
       coalesce(r.document_format, 'json') AS document_format,
       r.location AS location,
       r.content_hash AS content_hash,
       r.created_at AS created_at
ORDER BY r.requirement_id ASC
"""

TRACEABILITY_COVERAGE_QUERY = """
MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
MATCH (repo:Repository {id: s.repository_id})-[:CONTAINS]->(r:Requirement)
WHERE ($requirement_set_id IS NULL OR r.requirement_set_id = $requirement_set_id)
OPTIONAL MATCH (r)-[m:IMPLEMENTS {snapshot_id: $snapshot_id}]->(target {snapshot_id: $snapshot_id})
WITH r, collect(m) AS mappings
WITH r,
     any(m IN mappings WHERE m.status = 'verified') AS has_verified,
     any(m IN mappings WHERE m.status = 'proposed') AS has_proposed,
     mappings
RETURN count(DISTINCT r) AS total_requirements,
       count(DISTINCT CASE WHEN has_verified THEN r END) AS verified_mapped_requirements,
       count(DISTINCT CASE WHEN NOT has_verified AND has_proposed THEN r END) AS proposed_mapped_requirements,
       count(DISTINCT CASE WHEN NOT has_verified AND NOT has_proposed THEN r END) AS unmapped_requirements
"""

TOTAL_MAPPINGS_BREAKDOWN = """
MATCH (s:Snapshot {id: $snapshot_id})
MATCH (r:Requirement)-[m:IMPLEMENTS {snapshot_id: $snapshot_id}]->()
WHERE ($requirement_set_id IS NULL OR r.requirement_set_id = $requirement_set_id)
RETURN count(m) AS total_mappings,
       count(CASE WHEN m.status = 'verified' THEN 1 END) AS verified_mappings,
       count(CASE WHEN m.status = 'proposed' THEN 1 END) AS proposed_mappings,
       count(CASE WHEN m.status = 'rejected' THEN 1 END) AS rejected_mappings
"""
