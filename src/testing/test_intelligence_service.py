"""
Test Intelligence and Traceability Service (Milestone 2.6).

Coordinates static test discovery, direct call-based mapping proposals,
test-to-code relationship verification lifecycle (PROPOSED, VERIFIED, REJECTED),
forward/reverse test traceability, unmapped code detection, impact test discovery,
and auditable test-mapping coverage metrics.
"""

from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from src.integrations.neo4j.repository import Neo4jRepository
from src.integrations.neo4j.driver import GraphError
from src.graph.graph_reader import GraphReader
from src.parsers.base import ParsingOrchestrator
from src.parsers.python.parser import PythonAstParser
from src.parsers.models import ParsedFileResult
from src.resolution.models import ExtractedRelationship
from src.services.source_store import SourceStore, SourceSliceResult
from src.testing.models import (
    CrossRepositoryMappingError,
    ForwardTestTraceabilityItem,
    HeuristicPromotionError,
    ImpactedTestItem,
    RequirementTestTraceabilityItem,
    TestArtifact,
    TestCoverageMetrics,
    TestDiscoveryMethod,
    TestFramework,
    TestMappingMethod,
    TestMappingStatus,
    TestToCodeMapping,
    TestTraceabilityItem,
    UnmappedCodeEntity,
    VerificationAttributionError,
)
from src.testing.test_detector import TestDetector, is_test_file
from src.testing.test_mapper import TestMapper, generate_test_mapping_id
from src.testing import queries

logger = logging.getLogger(__name__)


class TestNotFoundError(ValueError):
    """Raised when a requested test entity is not found in the snapshot."""
    __test__ = False


class CodeEntityNotFoundError(ValueError):
    """Raised when a target code entity is not found in the snapshot."""
    pass


class TestMappingNotFoundError(ValueError):
    """Raised when a test-to-code mapping relationship is not found."""
    __test__ = False


class DuplicateTestMappingError(ValueError):
    """Raised when attempting to create a duplicate test mapping."""
    pass


class CrossSnapshotMappingError(ValueError):
    """Raised when test entity and target code entity belong to different snapshots."""
    pass


class TestIntelligenceService:
    """
    Service orchestrating static test intelligence and test-to-code traceability.
    """
    __test__ = False

    def __init__(
        self,
        repository: Neo4jRepository,
        source_store: Optional[SourceStore] = None,
        graph_reader: Optional[GraphReader] = None,
    ):
        """
        Initialize TestIntelligenceService.

        Args:
            repository: Connected Neo4j transactional repository.
            source_store: Optional persistent source storage for test inspection.
            graph_reader: Optional GraphReader instance.
        """
        self.repository = repository
        self.source_store = source_store
        self.graph_reader = graph_reader or GraphReader(repository)
        self.detector = TestDetector()
        self.mapper = TestMapper()

    def discover_and_persist_tests(
        self,
        snapshot_id: str,
        parsed_files: Optional[List[ParsedFileResult]] = None,
        relationships: Optional[List[ExtractedRelationship]] = None,
    ) -> Tuple[int, int]:
        """
        Discover test cases and propose test-to-code mappings for a snapshot.

        If parsed_files and relationships are not supplied, parses test files
        from SourceStore (if available) or scans graph nodes.

        Returns:
            Tuple of (discovered_tests_count, proposed_mappings_count).
        """
        # 1. Obtain parsed files
        files_to_scan = parsed_files
        if files_to_scan is None and self.source_store and self.source_store.has_snapshot(snapshot_id):
            manifest = self.source_store.get_snapshot_manifest(snapshot_id)
            if manifest:
                orchestrator = ParsingOrchestrator([PythonAstParser()])
                snapshot_dir = self.source_store.storage_base_dir / snapshot_id
                parsed_res = orchestrator.parse_snapshot(manifest=manifest, repo_root=snapshot_dir)
                files_to_scan = list(parsed_res.files)

        discovered_tests: List[TestArtifact] = []
        if files_to_scan:
            for pf in files_to_scan:
                tests = self.detector.detect_tests_in_file(pf, snapshot_id=snapshot_id)
                discovered_tests.extend(tests)

        # Tag test nodes in Neo4j
        if discovered_tests:
            batch_data = [
                {
                    "id": t.id,
                    "snapshot_id": t.snapshot_id,
                    "framework": t.framework.value,
                    "discovery_method": t.discovery_method.value,
                    "test_name": t.test_name,
                }
                for t in discovered_tests
            ]
            self.repository.execute_write(queries.BATCH_TAG_TEST_NODES, {"batch": batch_data})

        # Collect all entity IDs defined in test files
        test_file_entity_ids: Set[str] = set()
        if files_to_scan:
            for pf in files_to_scan:
                if is_test_file(pf.relative_path):
                    for fn in pf.functions:
                        test_file_entity_ids.add(fn.entity_id)
                    for cl in pf.classes:
                        test_file_entity_ids.add(cl.entity_id)
                    for m in pf.methods:
                        test_file_entity_ids.add(m.entity_id)

        # 2. Derive proposed mappings
        proposed_mappings: List[TestToCodeMapping] = []
        if relationships and discovered_tests:
            proposed_mappings = self.mapper.map_direct_calls(
                tests=discovered_tests,
                relationships=relationships,
                snapshot_id=snapshot_id,
                test_file_entity_ids=test_file_entity_ids,
            )
        else:
            # Query CALLS edges from test entities already in Neo4j
            calls_records = self.repository.execute_read(
                queries.GET_CALLS_FROM_TEST_ENTITIES,
                {"snapshot_id": snapshot_id},
            )
            now_iso = datetime.now(timezone.utc).isoformat()
            seen_keys: Set[Tuple[str, str]] = set()

            for rec in calls_records:
                test_id = rec["test_id"]
                code_id = rec["code_id"]
                key = (test_id, code_id)
                if key in seen_keys:
                    continue
                seen_keys.add(key)

                mapping_id = generate_test_mapping_id(test_id, code_id, snapshot_id)
                evidence = (
                    f"Direct call from test '{rec['test_name']}' to code entity at "
                    f"{rec['test_file']}:{rec['call_line']}"
                )
                proposed_mappings.append(
                    TestToCodeMapping(
                        id=mapping_id,
                        test_entity_id=test_id,
                        code_entity_id=code_id,
                        snapshot_id=snapshot_id,
                        status=TestMappingStatus.PROPOSED,
                        mapping_method=TestMappingMethod.DIRECT_CALL,
                        evidence=evidence,
                        call_site_line=rec.get("call_line"),
                        call_site_column=rec.get("call_col"),
                        confidence=0.8,
                        created_at=now_iso,
                    )
                )

        # Batch persist proposed mappings
        if proposed_mappings:
            batch_mappings = [
                {
                    "id": m.id,
                    "test_entity_id": m.test_entity_id,
                    "code_entity_id": m.code_entity_id,
                    "snapshot_id": m.snapshot_id,
                    "repository_id": m.repository_id,
                    "status": m.status.value,
                    "mapping_method": m.mapping_method.value,
                    "evidence": m.evidence,
                    "call_site_line": m.call_site_line,
                    "call_site_column": m.call_site_column,
                    "confidence": m.confidence,
                    "created_at": m.created_at,
                }
                for m in proposed_mappings
            ]
            self.repository.execute_write(
                queries.BATCH_PERSIST_TEST_MAPPINGS,
                {"batch": batch_mappings},
            )

        logger.info(
            "Discovered %d tests and proposed %d test mappings for snapshot '%s'",
            len(discovered_tests),
            len(proposed_mappings),
            snapshot_id,
        )
        return len(discovered_tests), len(proposed_mappings)

    def list_snapshot_tests(
        self,
        snapshot_id: str,
        framework: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[TestArtifact], int]:
        """
        List discovered test cases in a repository snapshot.
        If tests are not yet discovered for this snapshot, runs discovery once.
        """
        norm_framework = framework.lower() if framework and framework.lower() != "all" else None

        # Check count
        count_res = self.repository.execute_read(
            queries.COUNT_DISCOVERED_TESTS,
            {"snapshot_id": snapshot_id, "framework": norm_framework},
        )
        total = count_res[0]["total"] if count_res else 0

        # If zero tests found, attempt automated on-demand discovery
        if total == 0 and norm_framework is None:
            self.discover_and_persist_tests(snapshot_id=snapshot_id)
            count_res = self.repository.execute_read(
                queries.COUNT_DISCOVERED_TESTS,
                {"snapshot_id": snapshot_id, "framework": norm_framework},
            )
            total = count_res[0]["total"] if count_res else 0

        records = self.repository.execute_read(
            queries.GET_DISCOVERED_TESTS,
            {
                "snapshot_id": snapshot_id,
                "framework": norm_framework,
                "limit": limit,
                "offset": offset,
            },
        )

        tests: List[TestArtifact] = []
        for r in records:
            fw_val = r["framework"]
            try:
                fw = TestFramework(fw_val)
            except ValueError:
                fw = TestFramework.UNKNOWN

            tests.append(
                TestArtifact(
                    id=r["id"],
                    test_name=r["test_name"],
                    framework=fw,
                    file_path=r["file_path"],
                    start_line=r["start_line"],
                    end_line=r["end_line"],
                    snapshot_id=r["snapshot_id"],
                    discovery_method=TestDiscoveryMethod(r["discovery_method"]),
                    class_name=r.get("class_name"),
                    is_nested=r.get("is_nested", False),
                    docstring=r.get("docstring"),
                )
            )

        return tests, total

    def get_test_detail(
        self,
        test_entity_id: str,
        snapshot_id: Optional[str] = None,
    ) -> Tuple[TestArtifact, List[TestTraceabilityItem]]:
        """
        Retrieve details and associated code entities for a test case.
        """
        resolved_snap = snapshot_id
        if not resolved_snap:
            entity = self.graph_reader.get_entity(test_entity_id)
            if not entity:
                raise TestNotFoundError(f"Test entity '{test_entity_id}' not found.")
            resolved_snap = entity.snapshot_id

        test_records = self.repository.execute_read(
            queries.GET_TEST_BY_ID,
            {"test_id": test_entity_id, "snapshot_id": resolved_snap},
        )
        if not test_records:
            # Check if entity exists in graph
            entity = self.graph_reader.get_entity(test_entity_id)
            if not entity:
                raise TestNotFoundError(f"Test entity '{test_entity_id}' not found in snapshot '{resolved_snap}'.")
            # Tag it and retry
            self.discover_and_persist_tests(snapshot_id=resolved_snap)
            test_records = self.repository.execute_read(
                queries.GET_TEST_BY_ID,
                {"test_id": test_entity_id, "snapshot_id": resolved_snap},
            )
            if not test_records:
                raise TestNotFoundError(f"Entity '{test_entity_id}' is not recognized as a test case.")

        r = test_records[0]
        try:
            fw = TestFramework(r["framework"])
        except ValueError:
            fw = TestFramework.UNKNOWN

        test_artifact = TestArtifact(
            id=r["id"],
            test_name=r["test_name"],
            framework=fw,
            file_path=r["file_path"],
            start_line=r["start_line"],
            end_line=r["end_line"],
            snapshot_id=r["snapshot_id"],
            discovery_method=TestDiscoveryMethod(r["discovery_method"]),
            class_name=r.get("class_name"),
            is_nested=r.get("is_nested", False),
            docstring=r.get("docstring"),
        )

        mapping_records = self.repository.execute_read(
            queries.GET_MAPPINGS_FOR_TEST,
            {"test_id": test_entity_id, "snapshot_id": resolved_snap},
        )

        mappings: List[TestTraceabilityItem] = []
        for m in mapping_records:
            mapping_obj = TestToCodeMapping(
                id=m["mapping_id"],
                test_entity_id=test_entity_id,
                code_entity_id=m["code_entity_id"],
                snapshot_id=resolved_snap,
                status=TestMappingStatus(m["status"]),
                mapping_method=TestMappingMethod(m["mapping_method"]),
                evidence=m.get("evidence"),
                call_site_line=m.get("call_site_line"),
                call_site_column=m.get("call_site_column"),
                confidence=m.get("confidence", 1.0),
                verification_notes=m.get("verification_notes"),
                created_at=m["created_at"],
                updated_at=m.get("updated_at"),
                verified_at=m.get("verified_at"),
                verified_by=m.get("verified_by"),
            )
            mappings.append(
                TestTraceabilityItem(
                    test_entity=test_artifact,
                    mapping=mapping_obj,
                    code_entity_id=m["code_entity_id"],
                    code_entity_name=m["code_entity_name"],
                    code_entity_type=m["code_entity_type"],
                    code_entity_file=m.get("code_entity_file"),
                    code_entity_start_line=m.get("code_entity_start_line"),
                    code_entity_end_line=m.get("code_entity_end_line"),
                    is_direct=True,
                )
            )

        return test_artifact, mappings

    def get_test_source(
        self,
        test_entity_id: str,
        snapshot_id: Optional[str] = None,
        context_lines: int = 5,
        max_lines: int = 300,
    ) -> SourceSliceResult:
        """
        Retrieve original source code slice for a test entity using SourceStore.
        """
        if not self.source_store:
            raise ValueError("SourceStore is not configured on TestIntelligenceService.")

        test_artifact, _ = self.get_test_detail(test_entity_id, snapshot_id)
        snap_id = test_artifact.snapshot_id

        return self.source_store.get_source_slice(
            snapshot_id=snap_id,
            relative_path=test_artifact.file_path,
            start_line=test_artifact.start_line,
            end_line=test_artifact.end_line,
            context_lines=context_lines,
            max_lines=max_lines,
        )

    def get_entity_tests(
        self,
        entity_id: str,
        snapshot_id: Optional[str] = None,
    ) -> List[ForwardTestTraceabilityItem]:
        """
        Retrieve tests directly and indirectly exercising a code entity.
        """
        resolved_snap = snapshot_id
        if not resolved_snap:
            entity = self.graph_reader.get_entity(entity_id)
            if not entity:
                raise CodeEntityNotFoundError(f"Entity '{entity_id}' not found.")
            resolved_snap = entity.snapshot_id

        direct_records = self.repository.execute_read(
            queries.GET_DIRECT_TESTS_FOR_ENTITY,
            {"entity_id": entity_id, "snapshot_id": resolved_snap},
        )
        indirect_records = self.repository.execute_read(
            queries.GET_INDIRECT_TESTS_FOR_ENTITY,
            {"entity_id": entity_id, "snapshot_id": resolved_snap},
        )

        results: List[ForwardTestTraceabilityItem] = []
        seen_test_ids: Set[str] = set()

        for r in direct_records:
            seen_test_ids.add(r["test_id"])
            test_artifact = TestArtifact(
                id=r["test_id"],
                test_name=r["test_name"],
                framework=TestFramework(r["framework"]),
                file_path=r["file_path"],
                start_line=r["start_line"],
                end_line=r["end_line"],
                snapshot_id=r["snapshot_id"],
                discovery_method=TestDiscoveryMethod(r["discovery_method"]),
                class_name=r.get("class_name"),
                is_nested=r.get("is_nested", False),
                docstring=r.get("docstring"),
            )
            mapping = TestToCodeMapping(
                id=r["mapping_id"],
                test_entity_id=r["test_id"],
                code_entity_id=entity_id,
                snapshot_id=resolved_snap,
                status=TestMappingStatus(r["status"]),
                mapping_method=TestMappingMethod(r["mapping_method"]),
                evidence=r.get("evidence"),
                confidence=r.get("confidence", 1.0),
                verification_notes=r.get("verification_notes"),
                created_at=r["created_at"],
                updated_at=r.get("updated_at"),
                verified_at=r.get("verified_at"),
                verified_by=r.get("verified_by"),
            )
            results.append(
                ForwardTestTraceabilityItem(
                    test_entity=test_artifact,
                    mapping=mapping,
                    is_direct=True,
                )
            )

        for r in indirect_records:
            if r["test_id"] in seen_test_ids:
                continue
            seen_test_ids.add(r["test_id"])
            test_artifact = TestArtifact(
                id=r["test_id"],
                test_name=r["test_name"],
                framework=TestFramework(r["framework"]),
                file_path=r["file_path"],
                start_line=r["start_line"],
                end_line=r["end_line"],
                snapshot_id=r["snapshot_id"],
                discovery_method=TestDiscoveryMethod(r["discovery_method"]),
                class_name=r.get("class_name"),
                is_nested=r.get("is_nested", False),
                docstring=r.get("docstring"),
            )
            mapping = TestToCodeMapping(
                id=r["mapping_id"],
                test_entity_id=r["test_id"],
                code_entity_id=entity_id,
                snapshot_id=resolved_snap,
                status=TestMappingStatus(r["status"]),
                mapping_method=TestMappingMethod.HEURISTIC,
                evidence=f"Indirect test coverage via dependency caller: {r.get('evidence', '')}",
                confidence=0.5,
                verification_notes=r.get("verification_notes"),
                created_at=r["created_at"],
                updated_at=r.get("updated_at"),
                verified_at=r.get("verified_at"),
                verified_by=r.get("verified_by"),
            )
            results.append(
                ForwardTestTraceabilityItem(
                    test_entity=test_artifact,
                    mapping=mapping,
                    is_direct=False,
                )
            )

        return results

    def create_test_mapping(
        self,
        test_entity_id: str,
        code_entity_id: str,
        snapshot_id: str,
        status: TestMappingStatus = TestMappingStatus.VERIFIED,
        mapping_method: TestMappingMethod = TestMappingMethod.MANUAL,
        evidence: Optional[str] = None,
        verification_notes: Optional[str] = None,
        verified_by: Optional[str] = None,
        confidence: float = 1.0,
    ) -> TestToCodeMapping:
        """
        Create a new test mapping between a test and a code entity.
        Validates snapshot isolation, cross-repository boundaries, reviewer attribution,
        and prevents duplicate mappings.
        """
        if mapping_method == TestMappingMethod.HEURISTIC and status == TestMappingStatus.VERIFIED:
            raise HeuristicPromotionError(
                "Heuristic test mappings cannot be automatically created as verified; explicit human review is required."
            )

        if status == TestMappingStatus.VERIFIED and (not verified_by or not verified_by.strip()):
            raise VerificationAttributionError(
                "Reviewer attribution ('verified_by') is mandatory when creating a verified test mapping."
            )

        # Validate test entity
        test_node = self.graph_reader.get_entity(test_entity_id)
        if not test_node:
            raise TestNotFoundError(f"Test entity '{test_entity_id}' not found.")
        if test_node.snapshot_id and test_node.snapshot_id != snapshot_id:
            raise CrossSnapshotMappingError(
                f"Test entity '{test_entity_id}' snapshot '{test_node.snapshot_id}' does not match '{snapshot_id}'."
            )

        # Validate code entity
        code_node = self.graph_reader.get_entity(code_entity_id)
        if not code_node:
            raise CodeEntityNotFoundError(f"Target code entity '{code_entity_id}' not found.")
        if code_node.snapshot_id and code_node.snapshot_id != snapshot_id:
            raise CrossSnapshotMappingError(
                f"Code entity '{code_entity_id}' snapshot '{code_node.snapshot_id}' does not match '{snapshot_id}'."
            )

        # Cross-repository check
        test_snap = self.graph_reader.get_snapshot(test_node.snapshot_id) if test_node.snapshot_id else None
        code_snap = self.graph_reader.get_snapshot(code_node.snapshot_id) if code_node.snapshot_id else None
        if test_snap and code_snap and test_snap.repository_id and code_snap.repository_id:
            if test_snap.repository_id != code_snap.repository_id:
                raise CrossRepositoryMappingError(
                    f"Test entity '{test_entity_id}' belongs to repository '{test_snap.repository_id}', "
                    f"while code entity '{code_entity_id}' belongs to repository '{code_snap.repository_id}'."
                )

        mapping_id = generate_test_mapping_id(test_entity_id, code_entity_id, snapshot_id)

        # Check existing mapping
        existing = self.repository.execute_read(
            queries.GET_TEST_MAPPING_BY_ID,
            {"mapping_id": mapping_id},
        )
        if existing:
            raise DuplicateTestMappingError(
                f"Test mapping already exists between '{test_entity_id}' and '{code_entity_id}'."
            )

        now_iso = datetime.now(timezone.utc).isoformat()
        verified_at = now_iso if status == TestMappingStatus.VERIFIED else None
        snapshot = self.graph_reader.get_snapshot(snapshot_id)
        repo_id = snapshot.repository_id if snapshot else None

        try:
            self.repository.execute_write(
                queries.CREATE_MANUAL_TEST_MAPPING,
                {
                    "mapping_id": mapping_id,
                    "test_entity_id": test_entity_id,
                    "code_entity_id": code_entity_id,
                    "snapshot_id": snapshot_id,
                    "repository_id": repo_id,
                    "status": status.value,
                    "mapping_method": mapping_method.value,
                    "evidence": evidence or f"Manual test mapping verified by {verified_by or 'developer'}",
                    "call_site_line": None,
                    "call_site_column": None,
                    "confidence": confidence,
                    "verification_notes": verification_notes,
                    "created_at": now_iso,
                    "verified_at": verified_at,
                    "verified_by": verified_by,
                },
            )
        except Exception as exc:
            err_msg = str(exc).lower()
            if "constraint" in err_msg or "already exists" in err_msg or "unique" in err_msg:
                raise DuplicateTestMappingError(
                    f"Test mapping already exists between '{test_entity_id}' and '{code_entity_id}'."
                ) from exc
            raise

        return TestToCodeMapping(
            id=mapping_id,
            test_entity_id=test_entity_id,
            code_entity_id=code_entity_id,
            snapshot_id=snapshot_id,
            repository_id=repo_id,
            status=status,
            mapping_method=mapping_method,
            evidence=evidence,
            confidence=confidence,
            verification_notes=verification_notes,
            created_at=now_iso,
            verified_at=verified_at,
            verified_by=verified_by,
        )

    def update_test_mapping(
        self,
        mapping_id: str,
        status: TestMappingStatus,
        verification_notes: Optional[str] = None,
        verified_by: Optional[str] = None,
    ) -> TestToCodeMapping:
        """
        Update the verification lifecycle status of a test mapping.
        """
        if status == TestMappingStatus.VERIFIED and (not verified_by or not verified_by.strip()):
            raise VerificationAttributionError(
                "Reviewer attribution ('verified_by') is mandatory when verifying a test mapping."
            )

        existing = self.repository.execute_read(
            queries.GET_TEST_MAPPING_BY_ID,
            {"mapping_id": mapping_id},
        )
        if not existing:
            raise TestMappingNotFoundError(f"Test mapping '{mapping_id}' not found.")

        now_iso = datetime.now(timezone.utc).isoformat()
        verified_at = now_iso if status in (TestMappingStatus.VERIFIED, TestMappingStatus.REJECTED) else None

        updated = self.repository.execute_write(
            queries.UPDATE_TEST_MAPPING_STATUS,
            {
                "mapping_id": mapping_id,
                "status": status.value,
                "verification_notes": verification_notes,
                "verified_by": verified_by,
                "verified_at": verified_at,
                "updated_at": now_iso,
            },
        )
        if not updated:
            raise TestMappingNotFoundError(f"Failed updating test mapping '{mapping_id}'.")

        rec = self.repository.execute_read(queries.GET_TEST_MAPPING_BY_ID, {"mapping_id": mapping_id})[0]
        return TestToCodeMapping(
            id=rec["id"],
            test_entity_id=rec["test_entity_id"],
            code_entity_id=rec["code_entity_id"],
            snapshot_id=rec["snapshot_id"],
            repository_id=rec.get("repository_id"),
            status=TestMappingStatus(rec["status"]),
            mapping_method=TestMappingMethod(rec["mapping_method"]),
            evidence=rec.get("evidence"),
            call_site_line=rec.get("call_site_line"),
            call_site_column=rec.get("call_site_column"),
            confidence=rec.get("confidence", 1.0),
            verification_notes=rec.get("verification_notes"),
            created_at=rec["created_at"],
            updated_at=rec.get("updated_at"),
            verified_at=rec.get("verified_at"),
            verified_by=rec.get("verified_by"),
        )

    def delete_test_mapping(self, mapping_id: str) -> bool:
        """
        Delete a test-to-code mapping relationship.
        """
        existing = self.repository.execute_read(
            queries.GET_TEST_MAPPING_BY_ID,
            {"mapping_id": mapping_id},
        )
        if not existing:
            raise TestMappingNotFoundError(f"Test mapping '{mapping_id}' not found.")

        res = self.repository.execute_write(
            queries.DELETE_TEST_MAPPING,
            {"mapping_id": mapping_id},
        )
        return (res[0]["deleted_count"] > 0) if res else False

    def get_coverage_metrics(self, snapshot_id: str) -> TestCoverageMetrics:
        """
        Calculate auditable test-mapping coverage metrics for a repository snapshot.
        """
        # Ensure tests are discovered
        test_count_rec = self.repository.execute_read(
            queries.COUNT_DISCOVERED_TESTS,
            {"snapshot_id": snapshot_id, "framework": None},
        )
        total_discovered = test_count_rec[0]["total"] if test_count_rec else 0
        if total_discovered == 0:
            self.discover_and_persist_tests(snapshot_id=snapshot_id)
            test_count_rec = self.repository.execute_read(
                queries.COUNT_DISCOVERED_TESTS,
                {"snapshot_id": snapshot_id, "framework": None},
            )
            total_discovered = test_count_rec[0]["total"] if test_count_rec else 0

        # Mapping counts by status
        status_counts = self.repository.execute_read(
            queries.GET_MAPPING_COUNTS_BY_STATUS,
            {"snapshot_id": snapshot_id},
        )
        sc_map = {r["status"]: r["count"] for r in status_counts}
        proposed_cnt = sc_map.get("proposed", 0)
        verified_cnt = sc_map.get("verified", 0)
        rejected_cnt = sc_map.get("rejected", 0)

        # Eligible code entities
        eligible_rec = self.repository.execute_read(
            queries.GET_ELIGIBLE_CODE_ENTITIES_COUNT,
            {"snapshot_id": snapshot_id},
        )
        total_eligible = eligible_rec[0]["total"] if eligible_rec else 0

        # Code entities with verified tests
        verified_ents_rec = self.repository.execute_read(
            queries.GET_VERIFIED_CODE_ENTITIES_COUNT,
            {"snapshot_id": snapshot_id},
        )
        verified_ents = verified_ents_rec[0]["total"] if verified_ents_rec else 0

        # Code entities with proposed tests
        proposed_ents_rec = self.repository.execute_read(
            queries.GET_PROPOSED_CODE_ENTITIES_COUNT,
            {"snapshot_id": snapshot_id},
        )
        proposed_ents = proposed_ents_rec[0]["total"] if proposed_ents_rec else 0

        unmapped_ents = max(0, total_eligible - verified_ents)

        # Coverage percentage: (verified_entities / total_eligible) * 100.0
        pct = round((verified_ents / total_eligible * 100.0), 2) if total_eligible > 0 else 0.0

        # Requirements with verified tests
        req_trace_records = self.repository.execute_read(
            queries.GET_REQUIREMENT_TEST_TRACEABILITY,
            {"snapshot_id": snapshot_id, "limit": 1000, "offset": 0},
        )
        total_reqs = len({r["requirement_id"] for r in req_trace_records})
        reqs_with_tests = len({r["requirement_id"] for r in req_trace_records if r.get("has_verified_test")})

        snapshot = self.graph_reader.get_snapshot(snapshot_id)
        repo_id = snapshot.repository_id if snapshot else None

        return TestCoverageMetrics(
            snapshot_id=snapshot_id,
            repository_id=repo_id,
            discovered_tests_count=total_discovered,
            proposed_mappings_count=proposed_cnt,
            verified_mappings_count=verified_cnt,
            rejected_mappings_count=rejected_cnt,
            total_eligible_code_entities=total_eligible,
            code_entities_with_verified_tests=verified_ents,
            code_entities_with_proposed_tests=proposed_ents,
            unmapped_eligible_code_entities=unmapped_ents,
            total_requirements=total_reqs,
            requirements_with_verified_tests=reqs_with_tests,
            verified_test_mapping_coverage_percentage=pct,
        )

    def get_unmapped_code_entities(
        self,
        snapshot_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[UnmappedCodeEntity], int]:
        """
        List eligible production components that have no verified test mapping.
        """
        total_rec = self.repository.execute_read(
            queries.COUNT_UNMAPPED_CODE_ENTITIES,
            {"snapshot_id": snapshot_id},
        )
        total = total_rec[0]["total"] if total_rec else 0

        records = self.repository.execute_read(
            queries.GET_UNMAPPED_CODE_ENTITIES,
            {"snapshot_id": snapshot_id, "limit": limit, "offset": offset},
        )

        unmapped = [
            UnmappedCodeEntity(
                entity_id=r["id"],
                name=r["name"],
                type=r["type"],
                file_path=r.get("file_path"),
                start_line=r.get("start_line"),
                end_line=r.get("end_line"),
                has_proposed_mapping=r.get("has_proposed_mapping", False),
                proposed_test_count=r.get("proposed_test_count", 0),
            )
            for r in records
        ]

        return unmapped, total

    def get_requirement_test_traceability(
        self,
        snapshot_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[RequirementTestTraceabilityItem], int]:
        """
        Retrieve unified Requirement -> Implementation -> Associated Test traceability chains.
        """
        total_rec = self.repository.execute_read(
            queries.COUNT_REQUIREMENT_TEST_TRACEABILITY,
            {"snapshot_id": snapshot_id},
        )
        total = total_rec[0]["total"] if total_rec else 0

        records = self.repository.execute_read(
            queries.GET_REQUIREMENT_TEST_TRACEABILITY,
            {"snapshot_id": snapshot_id, "limit": limit, "offset": offset},
        )

        items = [
            RequirementTestTraceabilityItem(
                requirement_id=r["requirement_id"],
                requirement_title=r["requirement_title"],
                requirement_external_id=r.get("requirement_external_id"),
                implementing_entity_id=r["implementing_entity_id"],
                implementing_entity_name=r["implementing_entity_name"],
                implementing_entity_type=r["implementing_entity_type"],
                implementing_file_path=r.get("implementing_file_path"),
                test_entity_id=r.get("test_entity_id"),
                test_name=r.get("test_name"),
                test_file=r.get("test_file"),
                test_mapping_status=r.get("test_mapping_status"),
                has_verified_test=r.get("has_verified_test", False),
            )
            for r in records
        ]

        return items, total

    def get_tests_for_impacted_entities(
        self,
        snapshot_id: str,
        entity_ids: List[str],
    ) -> Dict[str, List[ImpactedTestItem]]:
        """
        Retrieve associated tests for a collection of impacted entities.
        """
        if not entity_ids:
            return {}

        records = self.repository.execute_read(
            queries.GET_TESTS_FOR_IMPACTED_ENTITIES,
            {"snapshot_id": snapshot_id, "entity_ids": entity_ids},
        )

        res: Dict[str, List[ImpactedTestItem]] = {eid: [] for eid in entity_ids}
        for r in records:
            eid = r["entity_id"]
            if eid in res:
                res[eid].append(
                    ImpactedTestItem(
                        test_entity_id=r["test_entity_id"],
                        test_name=r["test_name"],
                        test_file=r["test_file"],
                        framework=r["framework"],
                        mapping_status=r["mapping_status"],
                        mapping_id=r["mapping_id"],
                        is_direct=r.get("is_direct", True),
                        evidence=r.get("evidence"),
                    )
                )

        return res
