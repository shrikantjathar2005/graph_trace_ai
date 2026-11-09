"""
Requirement-to-Code Traceability Service (Milestone 2.5).

Coordinates requirement ingestion, implementation mapping creation, verification
lifecycle (PROPOSED, VERIFIED, REJECTED), forward traceability (Requirement -> Code),
reverse traceability (Code -> Requirements), impact integration, and auditable coverage metrics.
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from src.integrations.neo4j.repository import Neo4jRepository
from src.integrations.neo4j.driver import GraphError
from src.requirements.models import (
    EntityTraceabilityItem,
    MappingMethod,
    MappingStatus,
    RequirementArtifact,
    RequirementMapping,
    RequirementPriority,
    RequirementTraceabilityItem,
    RequirementType,
    TraceabilityCoverage,
)
from src.requirements.parser import RequirementParser, RequirementParseError
from src.requirements import queries

logger = logging.getLogger(__name__)


class RequirementNotFoundError(ValueError):
    """Raised when a requested requirement is not found."""
    pass


class TargetEntityNotFoundError(ValueError):
    """Raised when an entity to be mapped does not exist in the requested snapshot."""
    pass


class MappingNotFoundError(ValueError):
    """Raised when an implementation mapping is not found."""
    pass


class DuplicateMappingError(ValueError):
    """Raised when attempting to create an identical mapping that already exists."""
    pass


class TraceabilityService:
    """
    Core engine managing requirements and requirement-to-code traceability relationships.
    """

    def __init__(self, repository: Neo4jRepository, impact_analyzer: Optional[Any] = None):
        self.repository = repository
        self.impact_analyzer = impact_analyzer

    def import_requirements(
        self,
        repository_id: str,
        content: Any = "",
        filename: str = "imported_document",
        requirement_set_id: Optional[str] = None,
        format_hint: Optional[str] = None,
        requirements: Optional[List[RequirementArtifact]] = None,
    ) -> Tuple[str, List[RequirementArtifact]]:
        """
        Parse and persist requirements for a repository from JSON, CSV, Markdown, text,
        or persist pre-parsed RequirementArtifact list.

        Returns:
            Tuple of (assigned_requirement_set_id, list_of_imported_artifacts).
        """
        if isinstance(content, list):
            artifacts = content
            req_set_id = requirement_set_id or (artifacts[0].requirement_set_id if artifacts else "default")
        elif requirements is not None:
            artifacts = requirements
            req_set_id = requirement_set_id or (artifacts[0].requirement_set_id if artifacts else "default")
        else:
            req_set_id, artifacts = RequirementParser.parse_document(
                text_content=str(content),
                filename=filename,
                repository_id=repository_id,
                requirement_set_id=requirement_set_id,
                format_hint=format_hint,
            )

        # Ensure Repository node exists
        self.repository.execute_write(
            """
            MERGE (repo:Repository {id: $repo_id})
            ON CREATE SET repo.name = $repo_id, repo.created_at = $now
            """,
            {"repo_id": repository_id, "now": datetime.now(timezone.utc).isoformat()},
        )

        # 3. Persist requirement nodes in Neo4j
        for art in artifacts:
            self.repository.execute_write(
                queries.UPSERT_REQUIREMENT,
                {
                    "id": art.id,
                    "requirement_id": art.requirement_id,
                    "repository_id": art.repository_id,
                    "requirement_set_id": art.requirement_set_id,
                    "title": art.title,
                    "description": art.description,
                    "type": art.requirement_type.value,
                    "priority": art.priority.value,
                    "document_name": art.document_name,
                    "location": art.location,
                    "content_hash": art.content_hash,
                    "created_at": art.created_at,
                },
            )

        logger.info(
            "Imported %d requirements for repository '%s' (set: '%s') from '%s'",
            len(artifacts),
            repository_id,
            req_set_id,
            filename,
        )
        return req_set_id, artifacts

    def list_requirements(
        self,
        repository_id: str,
        requirement_set_id: Optional[str] = None,
        req_type: Optional[str] = None,
        priority: Optional[str] = None,
        query: Optional[str] = None,
    ) -> List[RequirementArtifact]:
        """List requirements for a repository matching search and filter options."""
        records = self.repository.execute_read(
            queries.LIST_REQUIREMENTS_FOR_REPO,
            {
                "repository_id": repository_id,
                "requirement_set_id": requirement_set_id,
                "type": req_type,
                "priority": priority,
                "query": query,
            },
        )
        return [
            RequirementArtifact(
                id=rec["id"],
                requirement_id=rec["requirement_id"],
                repository_id=rec["repository_id"],
                requirement_set_id=rec["requirement_set_id"],
                title=rec["title"],
                description=rec["description"],
                requirement_type=RequirementType(rec["type"]),
                priority=RequirementPriority(rec["priority"]),
                document_name=rec["document_name"],
                location=rec.get("location"),
                content_hash=rec["content_hash"],
                created_at=rec["created_at"],
            )
            for rec in records
        ]

    def get_requirement(self, requirement_id: str) -> RequirementArtifact:
        """Fetch requirement by unique ID or business requirement key."""
        records = self.repository.execute_read(
            queries.GET_REQUIREMENT_BY_ID,
            {"req_id": requirement_id},
        )
        if not records:
            raise RequirementNotFoundError(f"Requirement '{requirement_id}' not found.")

        rec = records[0]
        return RequirementArtifact(
            id=rec["id"],
            requirement_id=rec["requirement_id"],
            repository_id=rec["repository_id"],
            requirement_set_id=rec["requirement_set_id"],
            title=rec["title"],
            description=rec["description"],
            requirement_type=RequirementType(rec["type"]),
            priority=RequirementPriority(rec["priority"]),
            document_name=rec["document_name"],
            location=rec.get("location"),
            content_hash=rec["content_hash"],
            created_at=rec["created_at"],
        )

    def create_mapping(
        self,
        requirement_id: str,
        entity_id: str = "",
        snapshot_id: str = "",
        status: MappingStatus = MappingStatus.PROPOSED,
        mapping_method: MappingMethod = MappingMethod.MANUAL,
        evidence: Optional[str] = None,
        verified_by: Optional[str] = None,
        code_entity_id: Optional[str] = None,
        confidence: float = 1.0,
    ) -> RequirementMapping:
        """
        Create a requirement-to-code implementation mapping: (Requirement)-[:IMPLEMENTS]->(CodeEntity).

        Enforces:
            1. Requirement exists.
            2. Target code entity exists in completed snapshot.
            3. Duplicate mapping prevention.
            4. Heuristic mappings cannot be created directly with VERIFIED status.
        """
        target_entity_id = entity_id or code_entity_id or ""
        if not target_entity_id:
            raise ValueError("Target code entity ID must be provided.")

        if mapping_method == MappingMethod.HEURISTIC and status == MappingStatus.VERIFIED:
            raise ValueError(
                "Heuristic mappings cannot be created directly with VERIFIED status. Human verification required."
            )

        # Verify requirement exists
        req = self.get_requirement(requirement_id)
        if not req:
            raise RequirementNotFoundError(f"Requirement '{requirement_id}' not found.")

        # Verify entity exists in completed snapshot
        entity_records = self.repository.execute_read(
            """
            MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})
            MATCH (n {id: $entity_id, snapshot_id: $snapshot_id})
            RETURN n.id AS id, coalesce(n.name, n.path, n.id) AS name, labels(n)[0] AS type
            """,
            {"snapshot_id": snapshot_id, "entity_id": target_entity_id},
        )
        if not entity_records:
            raise TargetEntityNotFoundError(
                f"Code entity '{target_entity_id}' not found in completed snapshot '{snapshot_id}'."
            )

        # Generate deterministic mapping ID
        # Format: map:<req_id>:<clean_entity_id>:<snapshot_id>
        clean_ent_part = target_entity_id.replace(":", "_").replace("/", "_")
        mapping_id = f"map:{req.requirement_id}:{clean_ent_part}:{snapshot_id}"

        # Check for existing mapping
        existing = self.repository.execute_read(
            queries.GET_MAPPING_BY_ID,
            {"mapping_id": mapping_id},
        )
        if existing:
            raise DuplicateMappingError(
                f"Implementation mapping already exists for requirement '{req.requirement_id}' "
                f"and entity '{target_entity_id}' in snapshot '{snapshot_id}'."
            )

        now_iso = datetime.now(timezone.utc).isoformat()
        verified_at = now_iso if status == MappingStatus.VERIFIED else None

        self.repository.execute_write(
            queries.CREATE_IMPLEMENTATION_MAPPING,
            {
                "req_id": req.id,
                "entity_id": target_entity_id,
                "snapshot_id": snapshot_id,
                "mapping_id": mapping_id,
                "status": status.value,
                "mapping_method": mapping_method.value,
                "evidence": evidence or f"Manual mapping established by {verified_by or 'developer'}",
                "created_at": now_iso,
                "verified_at": verified_at,
                "verified_by": verified_by if status == MappingStatus.VERIFIED else None,
                "confidence": confidence,
            },
        )

        return RequirementMapping(
            id=mapping_id,
            requirement_id=req.requirement_id,
            code_entity_id=entity_id,
            repository_id=req.repository_id,
            snapshot_id=snapshot_id,
            status=status,
            mapping_method=mapping_method,
            evidence=evidence,
            created_at=now_iso,
            verified_at=verified_at,
            verified_by=verified_by,
            confidence=1.0 if status == MappingStatus.VERIFIED else 0.8,
        )

    def get_mapping(self, mapping_id: str) -> RequirementMapping:
        """Fetch implementation mapping by ID."""
        records = self.repository.execute_read(
            queries.GET_MAPPING_BY_ID,
            {"mapping_id": mapping_id},
        )
        if not records:
            raise MappingNotFoundError(f"Mapping '{mapping_id}' not found.")

        rec = records[0]
        return RequirementMapping(
            id=rec["id"],
            requirement_id=rec["requirement_id"],
            code_entity_id=rec["code_entity_id"],
            repository_id=rec["repository_id"],
            snapshot_id=rec["snapshot_id"],
            status=MappingStatus(rec["status"]),
            mapping_method=MappingMethod(rec["mapping_method"]),
            evidence=rec.get("evidence"),
            created_at=rec["created_at"],
            verified_at=rec.get("verified_at"),
            verified_by=rec.get("verified_by"),
            confidence=float(rec.get("confidence", 1.0)),
        )

    def update_mapping(
        self,
        mapping_id: str,
        status: Optional[MappingStatus] = None,
        evidence: Optional[str] = None,
        verified_by: Optional[str] = None,
    ) -> RequirementMapping:
        """Update mapping status (e.g. to VERIFIED or REJECTED) and evidence."""
        # Ensure mapping exists
        mapping = self.get_mapping(mapping_id)

        target_status = status or mapping.status
        now_iso = datetime.now(timezone.utc).isoformat()
        verified_at = now_iso if target_status in (MappingStatus.VERIFIED, MappingStatus.REJECTED) else None
        v_by = verified_by if target_status in (MappingStatus.VERIFIED, MappingStatus.REJECTED) else mapping.verified_by

        self.repository.execute_write(
            queries.UPDATE_MAPPING_STATUS,
            {
                "mapping_id": mapping_id,
                "status": target_status.value,
                "evidence": evidence,
                "verified_at": verified_at,
                "verified_by": v_by,
            },
        )

        return self.get_mapping(mapping_id)

    def delete_mapping(self, mapping_id: str) -> bool:
        """Delete an implementation mapping."""
        # Check mapping exists
        self.get_mapping(mapping_id)

        summary = self.repository.execute_write(
            queries.DELETE_MAPPING,
            {"mapping_id": mapping_id},
        )
        if isinstance(summary, dict):
            deleted = summary.get("relationships_deleted", 0) or summary.get("nodes_deleted", 0) or 1
        elif isinstance(summary, list):
            deleted = summary[0].get("deleted_count", 0) if summary else 0
        else:
            deleted = 1
        return deleted > 0

    def get_forward_traceability(
        self,
        requirement_id: str,
        snapshot_id: str,
    ) -> List[RequirementTraceabilityItem]:
        """
        Forward traceability: retrieve code entities implementing this requirement in a snapshot.
        """
        # Verify requirement exists
        req = self.get_requirement(requirement_id)

        records = self.repository.execute_read(
            queries.FORWARD_TRACEABILITY,
            {
                "req_id": req.id,
                "snapshot_id": snapshot_id,
            },
        )

        items: List[RequirementTraceabilityItem] = []
        for rec in records:
            mapping = RequirementMapping(
                id=rec["mapping_id"],
                requirement_id=rec["requirement_id"],
                code_entity_id=rec["code_entity_id"],
                repository_id=rec["repository_id"],
                snapshot_id=rec["snapshot_id"],
                status=MappingStatus(rec["status"]),
                mapping_method=MappingMethod(rec["mapping_method"]),
                evidence=rec.get("evidence"),
                created_at=rec["created_at"],
                verified_at=rec.get("verified_at"),
                verified_by=rec.get("verified_by"),
                confidence=float(rec.get("confidence", 1.0)),
            )
            items.append(
                RequirementTraceabilityItem(
                    mapping=mapping,
                    entity_id=rec["entity_id"],
                    entity_name=rec["entity_name"],
                    entity_type=rec["entity_type"],
                    file_path=rec.get("file_path"),
                    start_line=rec.get("start_line"),
                    end_line=rec.get("end_line"),
                )
            )
        return items

    def get_reverse_traceability(
        self,
        entity_id: str = "",
        snapshot_id: str = "",
        include_transitive: bool = False,
        max_transitive_depth: int = 3,
        code_entity_id: Optional[str] = None,
    ) -> List[EntityTraceabilityItem]:
        """
        Reverse traceability: retrieve requirements implemented directly by this entity.

        If include_transitive=True, traverses downstream callees and dependencies to identify
        requirements that may be affected if this entity changes.
        """
        target_id = entity_id or code_entity_id or ""

        # 1. Fetch direct requirements
        direct_records = self.repository.execute_read(
            queries.REVERSE_TRACEABILITY_DIRECT,
            {"entity_id": target_id, "snapshot_id": snapshot_id},
        )

        items: List[EntityTraceabilityItem] = []
        seen_req_ids: Set[str] = set()

        for rec in direct_records:
            art = RequirementArtifact(
                id=rec["id"],
                requirement_id=rec["requirement_id"],
                repository_id=rec["repository_id"],
                requirement_set_id=rec["requirement_set_id"],
                title=rec["title"],
                description=rec["description"],
                requirement_type=RequirementType(rec["type"]),
                priority=RequirementPriority(rec["priority"]),
                document_name=rec["document_name"],
                location=rec.get("location"),
                content_hash=rec["content_hash"],
                created_at=rec["created_at"],
            )
            items.append(
                EntityTraceabilityItem(
                    requirement=art,
                    mapping_status=MappingStatus(rec["mapping_status"]),
                    mapping_method=MappingMethod(rec["mapping_method"]),
                    evidence=rec.get("evidence"),
                    is_direct=True,
                    transitive_distance=0,
                    path_via=(),
                )
            )
            seen_req_ids.add(art.id)

        # 2. If transitive analysis requested, explore outgoing dependencies that implement requirements
        if include_transitive:
            transitive_records = self.repository.execute_read(
                """
                MATCH (target {id: $entity_id, snapshot_id: $snapshot_id})
                MATCH path = (target)-[:CALLS|EXTENDS*1..3]->(dep {snapshot_id: $snapshot_id})
                MATCH (r:Requirement)-[m:IMPLEMENTS {snapshot_id: $snapshot_id}]->(dep)
                WHERE dep.id <> $entity_id
                WITH r, m, dep, length(path) AS dist, [n IN nodes(path) | n.id] AS path_ids
                ORDER BY dist ASC, r.requirement_id ASC
                RETURN DISTINCT r.id AS id,
                       r.requirement_id AS requirement_id,
                       r.repository_id AS repository_id,
                       r.requirement_set_id AS requirement_set_id,
                       r.title AS title,
                       r.description AS description,
                       r.type AS type,
                       r.priority AS priority,
                       r.document_name AS document_name,
                       r.location AS location,
                       r.content_hash AS content_hash,
                       r.created_at AS created_at,
                       m.status AS mapping_status,
                       m.mapping_method AS mapping_method,
                       m.evidence AS evidence,
                       dist AS transitive_distance,
                       path_ids AS path_via
                LIMIT 50
                """,
                {"entity_id": target_id, "snapshot_id": snapshot_id},
            )
            for rec in transitive_records:
                if rec["id"] in seen_req_ids:
                    continue
                seen_req_ids.add(rec["id"])

                art = RequirementArtifact(
                    id=rec["id"],
                    requirement_id=rec["requirement_id"],
                    repository_id=rec["repository_id"],
                    requirement_set_id=rec["requirement_set_id"],
                    title=rec["title"],
                    description=rec["description"],
                    requirement_type=RequirementType(rec["type"]),
                    priority=RequirementPriority(rec["priority"]),
                    document_name=rec["document_name"],
                    location=rec.get("location"),
                    content_hash=rec["content_hash"],
                    created_at=rec["created_at"],
                )
                items.append(
                    EntityTraceabilityItem(
                        requirement=art,
                        mapping_status=MappingStatus(rec["mapping_status"]),
                        mapping_method=MappingMethod(rec["mapping_method"]),
                        evidence=f"Transitive dependency via: {' -> '.join(rec.get('path_via', []))}",
                        is_direct=False,
                        transitive_distance=rec["transitive_distance"],
                        path_via=tuple(rec.get("path_via", ())),
                    )
                )

        return items

    def get_coverage(
        self,
        snapshot_id: str,
        requirement_set_id: Optional[str] = None,
    ) -> TraceabilityCoverage:
        """
        Compute auditable requirement-to-code traceability coverage metrics for a snapshot.
        """
        # Fetch repository ID for this snapshot
        snap_res = self.repository.execute_read(
            "MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'}) RETURN s.repository_id AS repository_id",
            {"snapshot_id": snapshot_id},
        )
        if not snap_res:
            raise ValueError(f"Snapshot '{snapshot_id}' does not exist or is not in completed status.")
        repo_id = snap_res[0]["repository_id"]

        # Run requirement coverage calculation
        cov_records = self.repository.execute_read(
            queries.TRACEABILITY_COVERAGE_QUERY,
            {"snapshot_id": snapshot_id, "requirement_set_id": requirement_set_id},
        )
        cov_rec = cov_records[0] if cov_records else {}

        total_reqs = cov_rec.get("total_requirements", 0)
        verified_reqs = cov_rec.get("verified_mapped_requirements", 0)
        proposed_reqs = cov_rec.get("proposed_mapped_requirements", 0)
        unmapped_reqs = cov_rec.get("unmapped_requirements", 0)

        # Run total mappings breakdown
        mapping_records = self.repository.execute_read(
            queries.TOTAL_MAPPINGS_BREAKDOWN,
            {"snapshot_id": snapshot_id},
        )
        map_rec = mapping_records[0] if mapping_records else {}

        total_maps = map_rec.get("total_mappings", 0)
        verified_maps = map_rec.get("verified_mappings", 0)
        proposed_maps = map_rec.get("proposed_mappings", 0)
        rejected_maps = map_rec.get("rejected_mappings", 0)

        pct = round((verified_reqs / total_reqs * 100.0), 2) if total_reqs > 0 else 0.0

        return TraceabilityCoverage(
            snapshot_id=snapshot_id,
            repository_id=repo_id,
            total_requirements=total_reqs,
            verified_mapped_requirements=verified_reqs,
            proposed_mapped_requirements=proposed_reqs,
            unmapped_requirements=unmapped_reqs,
            total_mappings=total_maps,
            verified_mappings=verified_maps,
            proposed_mappings=proposed_maps,
            rejected_mappings=rejected_maps,
            verified_coverage_percentage=pct,
        )
