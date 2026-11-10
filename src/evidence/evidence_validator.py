"""
Deterministic Evidence Validator for GraphTrace AI (Milestone 3.1).

Enforces structural integrity, snapshot isolation, verification semantics,
and provenance invariants across retrieved evidence items prior to bundle packaging.
"""

from typing import List, Set, Tuple
from src.evidence.models import (
    CodeEntityEvidence,
    DependencyRelationshipEvidence,
    EvidenceBundle,
    EvidenceItem,
    EvidenceType,
    EvidenceValidationIssue,
    EvidenceVerificationStatus,
    RequirementEvidence,
    SourceExcerptEvidence,
    TestEvidence,
)


class EvidenceValidator:
    """
    Validates evidence bundle invariants and identifies missing evidence dimensions.
    """

    def validate_bundle(
        self,
        snapshot_id: str,
        target_entity: Optional[CodeEntityEvidence],
        requirements: List[RequirementEvidence],
        code_entities: List[CodeEntityEvidence],
        relationships: List[DependencyRelationshipEvidence],
        tests: List[TestEvidence],
        source_excerpts: List[SourceExcerptEvidence],
        items: List[EvidenceItem],
    ) -> Tuple[List[str], List[str]]:
        """
        Validate evidence bundle items against snapshot isolation and semantic invariants.

        Returns:
            Tuple of (warnings, missing_evidence_dimensions).
        """
        warnings: List[str] = []
        missing_evidence: List[str] = []

        # 1. Target entity validation
        if not target_entity:
            warnings.append("Target entity is missing from the retrieved evidence bundle.")
        else:
            if target_entity.entity_id and f":{snapshot_id}:" not in target_entity.entity_id:
                warnings.append(
                    f"Target entity '{target_entity.entity_id}' ID prefix does not match snapshot '{snapshot_id}'."
                )

        # 2. Check all code entities belong to snapshot_id
        known_entity_ids: Set[str] = set()
        if target_entity:
            known_entity_ids.add(target_entity.entity_id)

        for ent in code_entities:
            known_entity_ids.add(ent.entity_id)
            if f":{snapshot_id}:" not in ent.entity_id:
                warnings.append(
                    f"Code entity '{ent.entity_id}' does not match expected snapshot '{snapshot_id}'."
                )

        # 3. Check relationships have valid endpoints
        for rel in relationships:
            if not rel.source_id or not rel.target_id:
                warnings.append(f"Relationship '{rel.id}' has missing or empty endpoints.")
            if f":{snapshot_id}:" not in rel.source_id or f":{snapshot_id}:" not in rel.target_id:
                warnings.append(
                    f"Relationship '{rel.id}' endpoints cross snapshot boundaries (expected '{snapshot_id}')."
                )
            if rel.source_id not in known_entity_ids:
                warnings.append(
                    f"Relationship '{rel.id}' source endpoint '{rel.source_id}' is not in bundle code entities."
                )
            if rel.target_id not in known_entity_ids:
                warnings.append(
                    f"Relationship '{rel.id}' target endpoint '{rel.target_id}' is not in bundle code entities."
                )

        # 4. Check requirements verification semantics
        has_verified_req = False
        for req in requirements:
            if req.mapping_status == "verified":
                has_verified_req = True
            elif req.mapping_status == "rejected":
                warnings.append(
                    f"Requirement '{req.external_id}' has status REJECTED but was present in active evidence collection."
                )
            # Ensure transitive links are not reported as direct
            if not req.is_direct and req.distance == 0:
                warnings.append(
                    f"Transitive requirement '{req.external_id}' has invalid distance=0."
                )

        # 5. Check tests verification semantics
        has_verified_test = False
        for t in tests:
            if t.mapping_status == "verified":
                has_verified_test = True
            elif t.mapping_status == "rejected":
                warnings.append(
                    f"Test '{t.test_name}' has status REJECTED but was present in active evidence collection."
                )

        # 6. Check source excerpts integrity and bounds
        has_target_source = False
        for src in source_excerpts:
            if target_entity and src.entity_id == target_entity.entity_id:
                has_target_source = True
            if (
                not src.source_hash
                or len(src.source_hash) != 64
                or not all(c in "0123456789abcdefABCDEF" for c in src.source_hash)
            ):
                warnings.append(
                    f"Source excerpt for '{src.file_path}' has invalid SHA-256 integrity digest: '{src.source_hash}'."
                )
            if src.start_line > src.end_line:
                warnings.append(
                    f"Source excerpt for '{src.file_path}' has invalid line coordinates: {src.start_line} > {src.end_line}."
                )

        # 7. Check items integrity and verification consistency
        for itm in items:
            if itm.verification_status == EvidenceVerificationStatus.REJECTED:
                warnings.append(
                    f"Evidence item '{itm.id}' has REJECTED verification status; rejected items must not be active evidence."
                )
            if itm.evidence_type in (EvidenceType.REQUIREMENT_VERIFIED, EvidenceType.TEST_DIRECT_VERIFIED):
                if itm.verification_status != EvidenceVerificationStatus.VERIFIED:
                    warnings.append(
                        f"Evidence item '{itm.id}' classified as VERIFIED type but carries status '{itm.verification_status}'."
                    )
            # Verify intermediate entities on paths exist in code entities
            for mid in itm.metadata.get("intermediate_entities", ()):
                if mid not in known_entity_ids:
                    warnings.append(
                        f"Evidence item '{itm.id}' intermediate entity '{mid}' is missing from code entities."
                    )
            # Verify code entity endpoints for code-level evidence types
            if itm.evidence_type in (
                EvidenceType.DIRECT_DEPENDENCY,
                EvidenceType.CALLER,
                EvidenceType.IMPACT_DIRECT,
                EvidenceType.IMPACT_TRANSITIVE,
            ):
                if itm.source_entity_id and itm.source_entity_id not in known_entity_ids:
                    warnings.append(
                        f"Evidence item '{itm.id}' source entity '{itm.source_entity_id}' is not in bundle code entities."
                    )
                if itm.target_entity_id and itm.target_entity_id not in known_entity_ids:
                    warnings.append(
                        f"Evidence item '{itm.id}' target entity '{itm.target_entity_id}' is not in bundle code entities."
                    )

        # 8. Explicit missing evidence identification
        if not requirements:
            missing_evidence.append("No software requirements (direct or transitive) are associated with this entity.")
        elif not has_verified_req:
            missing_evidence.append("Associated requirements exist, but none have verified implementation status.")

        if not tests:
            missing_evidence.append("No automated test cases (direct or transitive) were identified for this entity.")
        elif not has_verified_test:
            missing_evidence.append("Associated tests exist, but none have verified direct mapping status.")

        if not relationships:
            missing_evidence.append("No direct incoming callers or outgoing dependencies were discovered for this entity.")

        if target_entity and not has_target_source:
            missing_evidence.append(f"Persistent source code excerpt could not be retrieved for target entity '{target_entity.name}'.")

        return warnings, missing_evidence
