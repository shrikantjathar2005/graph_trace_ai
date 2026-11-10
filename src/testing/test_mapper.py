"""
Test-to-Code Relationship Mapping Engine (Milestone 2.6).

Analyzes static call sites and resolved relationships originating from test
entities to propose deterministic (TestEntity)-[:TESTS]->(CodeEntity) mappings.
Enforces strict snapshot isolation, avoids duplicate mappings, and preserves
complete call site provenance evidence.
"""

from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime, timezone

from src.resolution.models import ExtractedRelationship, RelationshipType
from src.testing.models import (
    TestArtifact,
    TestMappingMethod,
    TestMappingStatus,
    TestToCodeMapping,
)


def generate_test_mapping_id(test_id: str, code_id: str, snapshot_id: str) -> str:
    """
    Generate a deterministic, snapshot-isolated identifier for a test mapping.

    Format: map_test:<clean_test_id>:<clean_code_id>:<snapshot_id>
    """
    if not test_id or not code_id:
        raise ValueError("Both test_id and code_id are required to generate test mapping ID.")
    clean_test = test_id.replace(":", "_").replace("/", "_")
    clean_code = code_id.replace(":", "_").replace("/", "_")
    return f"map_test:{clean_test}:{clean_code}:{snapshot_id}"


class TestMapper:
    """
    Deterministic mapper establishing test-to-code associations from static evidence.
    """
    __test__ = False

    def map_direct_calls(
        self,
        tests: List[TestArtifact],
        relationships: List[ExtractedRelationship],
        snapshot_id: str,
        repository_id: Optional[str] = None,
    ) -> List[TestToCodeMapping]:
        """
        Derive proposed TESTS mappings from direct CALLS edges originating in test entities.

        Args:
            tests: Discovered test entities in the snapshot.
            relationships: Resolved relationships in the snapshot (from RelationshipBuilder).
            snapshot_id: Target repository snapshot ID.
            repository_id: Optional repository identifier.

        Returns:
            List of proposed, deduplicated TestToCodeMapping records.
        """
        test_ids: Set[str] = {t.id for t in tests}
        test_map: Dict[str, TestArtifact] = {t.id: t for t in tests}
        now_iso = datetime.now(timezone.utc).isoformat()

        mappings_by_key: Dict[str, TestToCodeMapping] = {}

        for rel in relationships:
            # We are interested in CALLS originating from a discovered test entity
            if rel.relationship_type != RelationshipType.CALLS:
                continue

            if rel.source_entity_id not in test_ids:
                continue

            target_id = rel.target_entity_id

            if not target_id:
                continue

            # Avoid self-testing or test calling another test
            if target_id in test_ids:
                continue

            # Ensure same snapshot
            if rel.snapshot_id != snapshot_id:
                continue

            mapping_key = (rel.source_entity_id, target_id)
            if mapping_key in mappings_by_key:
                # Already captured direct call mapping
                continue

            mapping_id = generate_test_mapping_id(
                test_id=rel.source_entity_id,
                code_id=target_id,
                snapshot_id=snapshot_id,
            )

            test_artifact = test_map.get(rel.source_entity_id)
            test_name = test_artifact.test_name if test_artifact else rel.source_entity_id
            test_file = test_artifact.file_path if test_artifact else rel.source_file

            evidence = (
                f"Direct call from test '{test_name}' to code entity at "
                f"{rel.source_file}:{rel.start_line}"
            )

            mappings_by_key[mapping_key] = TestToCodeMapping(
                id=mapping_id,
                test_entity_id=rel.source_entity_id,
                code_entity_id=target_id,
                snapshot_id=snapshot_id,
                repository_id=repository_id,
                status=TestMappingStatus.PROPOSED,
                mapping_method=TestMappingMethod.DIRECT_CALL,
                evidence=evidence,
                call_site_line=rel.start_line,
                call_site_column=rel.start_column,
                confidence=0.8,
                created_at=now_iso,
            )

        return list(mappings_by_key.values())
