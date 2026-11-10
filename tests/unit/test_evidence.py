"""
Unit tests for Deterministic Evidence Retrieval Engine (Milestone 3.1).

Verifies multi-source evidence aggregation, deterministic ranking tiers,
snapshot isolation, human-verified vs proposed separation, heuristic filtering,
and evidence bundle validation.
"""

from unittest.mock import MagicMock
import pytest

from src.evidence.evidence_ranker import EvidenceRanker
from src.evidence.evidence_retriever import EvidenceRetriever
from src.evidence.evidence_validator import EvidenceValidator
from src.evidence.models import (
    CodeEntityEvidence,
    DependencyRelationshipEvidence,
    EvidenceBundle,
    EvidenceCertainty,
    EvidenceItem,
    EvidenceRetrievalRequest,
    EvidenceSnapshotNotCompletedError,
    EvidenceTargetNotFoundError,
    EvidenceType,
    EvidenceValidationError,
    EvidenceVerificationStatus,
    RequirementEvidence,
    SourceExcerptEvidence,
    TestEvidence,
)
from src.graph.models import (
    CallerNode,
    DependencyEdge,
    GraphSnapshotInfo,
    SnapshotStatus,
)
from src.impact.models import ImpactAnalysisResult, ImpactCategory, ImpactedEntity
from src.requirements.models import (
    EntityTraceabilityItem,
    MappingMethod,
    MappingStatus,
    RequirementArtifact,
    RequirementPriority,
    RequirementType,
)
from src.services.source_store import SourceLineItem, SourceSliceResult
from src.testing.models import (
    ForwardTestTraceabilityItem,
    TestArtifact,
    TestDiscoveryMethod,
    TestFramework,
    TestMappingMethod,
    TestMappingStatus,
    TestToCodeMapping,
)
from src.traversal.models import TraversedEntity


@pytest.fixture
def mock_repo():
    return MagicMock()


@pytest.fixture
def mock_reader():
    reader = MagicMock()
    # Default snapshot
    reader.get_snapshot.return_value = GraphSnapshotInfo(
        snapshot_id="snap1",
        repository_id="repo1",
        repository_name="test_repo",
        content_hash="hash123",
        status=SnapshotStatus.COMPLETED,
        created_at="2026-11-10T00:00:00Z",
    )
    # Default target entity
    reader.get_entity.side_effect = lambda eid: {
        "func:snap1:src/auth.py:login": TraversedEntity(
            id="func:snap1:src/auth.py:login",
            name="login",
            label="Function",
            file_path="src/auth.py",
            start_line=10,
            end_line=25,
            symbol_key="func:src/auth.py:login",
            docstring="Authenticate user.",
        ),
        "func:snap1:src/db.py:find_user": TraversedEntity(
            id="func:snap1:src/db.py:find_user",
            name="find_user",
            label="Function",
            file_path="src/db.py",
            start_line=40,
            end_line=55,
            symbol_key="func:src/db.py:find_user",
            docstring="Lookup user record.",
        ),
        "func:snap1:src/api.py:handle_request": TraversedEntity(
            id="func:snap1:src/api.py:handle_request",
            name="handle_request",
            label="Function",
            file_path="src/api.py",
            start_line=5,
            end_line=20,
            symbol_key="func:src/api.py:handle_request",
            docstring="HTTP entrypoint.",
        ),
    }.get(eid)

    # Outgoing relationships from target
    reader.find_outgoing_dependencies.return_value = [
        DependencyEdge(
            relationship_id="rel1",
            target_id="func:snap1:src/db.py:find_user",
            target_name="find_user",
            target_type="Function",
            relationship_type="CALLS",
            target_file="src/db.py",
            target_start_line=40,
        )
    ]

    # Incoming callers
    reader.find_incoming_callers.return_value = [
        CallerNode(
            relationship_id="rel_caller_1",
            caller_id="func:snap1:src/api.py:handle_request",
            caller_name="handle_request",
            caller_type="Function",
            caller_file="src/api.py",
            caller_start_line=5,
            call_site_line=12,
            call_site_column=4,
            confidence=1.0,
        )
    ]
    return reader


@pytest.fixture
def mock_source_store():
    store = MagicMock()
    store.get_source_slice.return_value = SourceSliceResult(
        snapshot_id="snap1",
        relative_path="src/auth.py",
        file_path="/data/src/auth.py",
        start_line=7,
        end_line=28,
        target_start_line=10,
        target_end_line=25,
        total_file_lines=100,
        content="def login(user, password):\n    return find_user(user)\n",
        lines=[
            SourceLineItem(line_number=10, content="def login(user, password):", is_target=True),
            SourceLineItem(line_number=11, content="    return find_user(user)", is_target=True),
        ],
        source_hash="sha256_mock_hash",
        encoding="utf-8",
    )
    return store


@pytest.fixture
def mock_impact():
    impact = MagicMock()
    direct_imp = ImpactedEntity(
        entity_id="func:snap1:src/api.py:handle_request",
        name="handle_request",
        type="Function",
        file_path="src/api.py",
        start_line=5,
        end_line=20,
        depth=1,
        category=ImpactCategory.DIRECT,
    )
    impact.analyze_impact.return_value = ImpactAnalysisResult(
        target_entity_id="func:snap1:src/auth.py:login",
        target_name="login",
        target_type="Function",
        snapshot_id="snap1",
        max_depth_requested=3,
        max_depth_reached=1,
        total_impacted=1,
        direct_impact_count=1,
        transitive_impact_count=0,
        direct_entities=(direct_imp,),
        transitive_entities=(),
        all_entities=(direct_imp,),
    )
    return impact


@pytest.fixture
def mock_traceability():
    trace = MagicMock()
    req_art = RequirementArtifact(
        id="req:repo1:set1:REQ-AUTH",
        requirement_id="REQ-AUTH",
        external_id="REQ-AUTH-01",
        repository_id="repo1",
        requirement_set_id="set1",
        title="User Authentication",
        description="System shall authenticate users securely.",
        requirement_type=RequirementType.FUNCTIONAL,
        priority=RequirementPriority.HIGH,
        document_name="srs.md",
        document_format="markdown",
        content_hash="hash_req",
        created_at="2026-11-10T00:00:00Z",
    )
    item = EntityTraceabilityItem(
        requirement=req_art,
        mapping_status=MappingStatus.VERIFIED,
        mapping_method=MappingMethod.MANUAL,
        evidence="Audited implementation",
        is_direct=True,
        transitive_distance=0,
    )
    trace.get_reverse_traceability.return_value = [item]
    return trace


@pytest.fixture
def mock_testing():
    test_svc = MagicMock()
    test_art = TestArtifact(
        id="func:snap1:tests/test_auth.py:test_login",
        test_name="test_login",
        framework=TestFramework.PYTEST,
        file_path="tests/test_auth.py",
        start_line=15,
        end_line=25,
        snapshot_id="snap1",
        discovery_method=TestDiscoveryMethod.AST_PATTERN,
    )
    mapping = TestToCodeMapping(
        id="map_test1",
        test_entity_id=test_art.id,
        code_entity_id="func:snap1:src/auth.py:login",
        snapshot_id="snap1",
        status=TestMappingStatus.VERIFIED,
        mapping_method=TestMappingMethod.DIRECT_CALL,
        evidence="Direct call in test body",
        verified_by="lead_reviewer",
        created_at="2026-11-10T00:00:00Z",
    )
    item = ForwardTestTraceabilityItem(
        test_entity=test_art,
        mapping=mapping,
        is_direct=True,
    )
    test_svc.get_entity_tests.return_value = [item]
    return test_svc


class TestEvidenceRetriever:
    """Test suite for EvidenceRetriever service."""

    def test_full_evidence_bundle_retrieval(
        self,
        mock_repo,
        mock_reader,
        mock_source_store,
        mock_impact,
        mock_traceability,
        mock_testing,
    ):
        retriever = EvidenceRetriever(
            repository=mock_repo,
            graph_reader=mock_reader,
            source_store=mock_source_store,
            impact_analyzer=mock_impact,
            traceability_service=mock_traceability,
            test_intelligence_service=mock_testing,
        )

        req = EvidenceRetrievalRequest(
            target_entity_id="func:snap1:src/auth.py:login",
            snapshot_id="snap1",
            include_heuristic=False,
            include_source_excerpts=True,
            max_depth=3,
        )

        bundle = retriever.retrieve_evidence(req)

        assert isinstance(bundle, EvidenceBundle)
        assert bundle.target_entity_id == "func:snap1:src/auth.py:login"
        assert bundle.snapshot_id == "snap1"
        assert bundle.repository_id == "repo1"

        # Verify target entity metadata
        assert bundle.target_entity is not None
        assert bundle.target_entity.name == "login"
        assert bundle.target_entity.file_path == "src/auth.py"

        # Verify requirements evidence
        assert len(bundle.requirements) == 1
        assert bundle.requirements[0].external_id == "REQ-AUTH-01"
        assert bundle.requirements[0].mapping_status == "verified"
        assert bundle.requirements[0].is_direct is True

        # Verify test evidence
        assert len(bundle.tests) == 1
        assert bundle.tests[0].test_name == "test_login"
        assert bundle.tests[0].framework == "pytest"
        assert bundle.tests[0].mapping_status == "verified"
        assert bundle.tests[0].is_direct is True

        # Verify source excerpt
        assert len(bundle.source_excerpts) == 1
        assert bundle.source_excerpts[0].source_hash == "sha256_mock_hash"
        assert bundle.source_excerpts[0].target_start_line == 10

        # Verify dependencies and callers
        assert len(bundle.dependency_relationships) == 1
        assert bundle.dependency_relationships[0].target_id == "func:snap1:src/db.py:find_user"

        # Verify impact summary
        assert bundle.impact_summary["total_impacted"] == 1
        assert bundle.impact_summary["direct_impacted_count"] == 1

        # Verify statistics
        assert bundle.statistics.total_items > 0
        assert bundle.statistics.deterministic_count > 0
        assert bundle.statistics.human_verified_count >= 2  # verified req + verified test
        assert bundle.statistics.requirements_count == 1
        assert bundle.statistics.tests_count == 1

        # Verify rankings: Target entity must be rank 1
        items = list(bundle.items)
        assert items[0].evidence_type == EvidenceType.TARGET_ENTITY
        assert items[0].rank == 1

    def test_target_entity_not_found_raises(
        self,
        mock_repo,
        mock_reader,
        mock_source_store,
        mock_impact,
        mock_traceability,
        mock_testing,
    ):
        mock_reader.get_entity.return_value = None
        retriever = EvidenceRetriever(
            repository=mock_repo,
            graph_reader=mock_reader,
            source_store=mock_source_store,
            impact_analyzer=mock_impact,
            traceability_service=mock_traceability,
            test_intelligence_service=mock_testing,
        )

        req = EvidenceRetrievalRequest(
            target_entity_id="func:snap1:src/missing.py:nope",
            snapshot_id="snap1",
        )

        with pytest.raises(EvidenceTargetNotFoundError) as exc_info:
            retriever.retrieve_evidence(req)
        assert "not found" in str(exc_info.value)

    def test_snapshot_not_completed_raises(
        self,
        mock_repo,
        mock_reader,
        mock_source_store,
        mock_impact,
        mock_traceability,
        mock_testing,
    ):
        mock_reader.get_snapshot.return_value = GraphSnapshotInfo(
            snapshot_id="snap_staging",
            repository_id="repo1",
            repository_name="test_repo",
            content_hash="hash123",
            status=SnapshotStatus.STAGING,
            created_at="2026-11-10T00:00:00Z",
        )
        retriever = EvidenceRetriever(
            repository=mock_repo,
            graph_reader=mock_reader,
            source_store=mock_source_store,
            impact_analyzer=mock_impact,
            traceability_service=mock_traceability,
            test_intelligence_service=mock_testing,
        )

        req = EvidenceRetrievalRequest(
            target_entity_id="func:snap_staging:src/auth.py:login",
            snapshot_id="snap_staging",
        )

        with pytest.raises(EvidenceSnapshotNotCompletedError) as exc_info:
            retriever.retrieve_evidence(req)
        assert "staging" in str(exc_info.value).lower()

    def test_snapshot_missing_raises(
        self,
        mock_repo,
        mock_reader,
        mock_source_store,
        mock_impact,
        mock_traceability,
        mock_testing,
    ):
        mock_reader.get_snapshot.return_value = None
        retriever = EvidenceRetriever(
            repository=mock_repo,
            graph_reader=mock_reader,
            source_store=mock_source_store,
            impact_analyzer=mock_impact,
            traceability_service=mock_traceability,
            test_intelligence_service=mock_testing,
        )

        req = EvidenceRetrievalRequest(
            target_entity_id="func:snap_none:src/auth.py:login",
            snapshot_id="snap_none",
        )

        with pytest.raises(EvidenceSnapshotNotCompletedError) as exc_info:
            retriever.retrieve_evidence(req)
        assert "not found" in str(exc_info.value).lower()

    def test_heuristic_exclusion_by_default(
        self,
        mock_repo,
        mock_reader,
        mock_source_store,
        mock_impact,
        mock_traceability,
        mock_testing,
    ):
        # Configure a heuristic requirement mapping
        req_art = RequirementArtifact(
            id="req:repo1:set1:REQ-HEUR",
            requirement_id="REQ-HEUR",
            external_id="REQ-HEUR",
            repository_id="repo1",
            requirement_set_id="set1",
            title="Heuristic Req",
            description="Inferred requirement link",
            document_name="srs.md",
            document_format="markdown",
            content_hash="hash_heur",
            created_at="2026-11-10T00:00:00Z",
        )
        heur_req = EntityTraceabilityItem(
            requirement=req_art,
            mapping_status=MappingStatus.PROPOSED,
            mapping_method=MappingMethod.HEURISTIC,
            evidence="Inferred from naming heuristic",
            is_direct=True,
            transitive_distance=0,
        )
        mock_traceability.get_reverse_traceability.return_value = [heur_req]

        # Configure a heuristic test mapping
        test_art = TestArtifact(
            id="func:snap1:tests/test.py:test_heur",
            test_name="test_heur",
            framework=TestFramework.PYTEST,
            file_path="tests/test.py",
            start_line=1,
            end_line=5,
            snapshot_id="snap1",
            discovery_method=TestDiscoveryMethod.HEURISTIC,
        )
        heur_map = TestToCodeMapping(
            id="map_heur",
            test_entity_id=test_art.id,
            code_entity_id="func:snap1:src/auth.py:login",
            snapshot_id="snap1",
            status=TestMappingStatus.PROPOSED,
            mapping_method=TestMappingMethod.HEURISTIC,
            evidence="Inferred by heuristic match",
            created_at="2026-11-10T00:00:00Z",
        )
        mock_testing.get_entity_tests.return_value = [
            ForwardTestTraceabilityItem(test_entity=test_art, mapping=heur_map, is_direct=True)
        ]

        retriever = EvidenceRetriever(
            repository=mock_repo,
            graph_reader=mock_reader,
            source_store=mock_source_store,
            impact_analyzer=mock_impact,
            traceability_service=mock_traceability,
            test_intelligence_service=mock_testing,
        )

        # Default: include_heuristic=False -> should drop heuristic items
        req = EvidenceRetrievalRequest(
            target_entity_id="func:snap1:src/auth.py:login",
            snapshot_id="snap1",
            include_heuristic=False,
        )
        bundle = retriever.retrieve_evidence(req)
        assert len(bundle.requirements) == 0
        assert len(bundle.tests) == 0

        # When include_heuristic=True -> included
        req_with_heur = EvidenceRetrievalRequest(
            target_entity_id="func:snap1:src/auth.py:login",
            snapshot_id="snap1",
            include_heuristic=True,
        )
        bundle_with_heur = retriever.retrieve_evidence(req_with_heur)
        assert len(bundle_with_heur.requirements) == 1
        assert len(bundle_with_heur.tests) == 1
        heur_items = [i for i in bundle_with_heur.items if i.certainty == EvidenceCertainty.HEURISTIC]
        assert len(heur_items) >= 2

    def test_rejected_mappings_excluded_from_active_evidence(
        self,
        mock_repo,
        mock_reader,
        mock_source_store,
        mock_impact,
        mock_traceability,
        mock_testing,
    ):
        # Set requirement mapping to REJECTED
        req_art = RequirementArtifact(
            id="req:repo1:set1:REQ-REJ",
            requirement_id="REQ-REJ",
            external_id="REQ-REJ",
            repository_id="repo1",
            requirement_set_id="set1",
            title="Rejected Req",
            description="Rejected requirement link",
            document_name="srs.md",
            document_format="markdown",
            content_hash="hash_rej",
            created_at="2026-11-10T00:00:00Z",
        )
        rej_req = EntityTraceabilityItem(
            requirement=req_art,
            mapping_status=MappingStatus.REJECTED,
            is_direct=True,
        )
        mock_traceability.get_reverse_traceability.return_value = [rej_req]

        # Set test mapping to REJECTED
        test_art = TestArtifact(
            id="func:snap1:tests/test.py:test_bad",
            test_name="test_bad",
            framework=TestFramework.PYTEST,
            file_path="tests/test.py",
            start_line=1,
            end_line=5,
            snapshot_id="snap1",
            discovery_method=TestDiscoveryMethod.AST_PATTERN,
        )
        rej_map = TestToCodeMapping(
            id="map_rej",
            test_entity_id=test_art.id,
            code_entity_id="func:snap1:src/auth.py:login",
            snapshot_id="snap1",
            status=TestMappingStatus.REJECTED,
            mapping_method=TestMappingMethod.DIRECT_CALL,
            created_at="2026-11-10T00:00:00Z",
        )
        mock_testing.get_entity_tests.return_value = [
            ForwardTestTraceabilityItem(test_entity=test_art, mapping=rej_map, is_direct=True)
        ]

        retriever = EvidenceRetriever(
            repository=mock_repo,
            graph_reader=mock_reader,
            source_store=mock_source_store,
            impact_analyzer=mock_impact,
            traceability_service=mock_traceability,
            test_intelligence_service=mock_testing,
        )

        bundle = retriever.retrieve_evidence(
            EvidenceRetrievalRequest(
                target_entity_id="func:snap1:src/auth.py:login",
                snapshot_id="snap1",
            )
        )

        # Rejected items must NOT be present in requirements or tests
        assert len(bundle.requirements) == 0
        assert len(bundle.tests) == 0
        for item in bundle.items:
            assert item.verification_status != EvidenceVerificationStatus.REJECTED

    def test_evidence_ranker_hierarchy(self):
        ranker = EvidenceRanker()
        items = [
            EvidenceItem(
                id="ev:src:1",
                evidence_type=EvidenceType.SOURCE_EXCERPT,
                source_entity_id="target",
                explanation="Source excerpt",
                rank=1,
            ),
            EvidenceItem(
                id="ev:dep:1",
                evidence_type=EvidenceType.DIRECT_DEPENDENCY,
                source_entity_id="target",
                target_entity_id="callee",
                explanation="Outgoing call",
                rank=1,
            ),
            EvidenceItem(
                id="ev:target:1",
                evidence_type=EvidenceType.TARGET_ENTITY,
                source_entity_id="target",
                explanation="Target entity",
                rank=1,
            ),
            EvidenceItem(
                id="ev:req_ver:1",
                evidence_type=EvidenceType.REQUIREMENT_VERIFIED,
                source_entity_id="req1",
                verification_status=EvidenceVerificationStatus.VERIFIED,
                certainty=EvidenceCertainty.HUMAN_VERIFIED,
                explanation="Verified requirement",
                rank=1,
            ),
            EvidenceItem(
                id="ev:test_ver:1",
                evidence_type=EvidenceType.TEST_DIRECT_VERIFIED,
                source_entity_id="test1",
                verification_status=EvidenceVerificationStatus.VERIFIED,
                certainty=EvidenceCertainty.HUMAN_VERIFIED,
                explanation="Verified test",
                rank=1,
            ),
            EvidenceItem(
                id="ev:impact:trans",
                evidence_type=EvidenceType.IMPACT_TRANSITIVE,
                source_entity_id="imp_trans",
                metadata={"depth": 3},
                explanation="Transitive impact",
                rank=1,
            ),
        ]

        ranked, is_truncated, _ = ranker.rank_items(items, max_items=10)

        assert not is_truncated
        assert len(ranked) == 6
        # Target must be #1
        assert ranked[0].evidence_type == EvidenceType.TARGET_ENTITY
        assert ranked[0].rank == 1
        # Verified requirement should be #2
        assert ranked[1].evidence_type == EvidenceType.REQUIREMENT_VERIFIED
        assert ranked[1].rank == 2
        # Verified test should be #3
        assert ranked[2].evidence_type == EvidenceType.TEST_DIRECT_VERIFIED
        assert ranked[2].rank == 3
        # Direct dependency should be #4
        assert ranked[3].evidence_type == EvidenceType.DIRECT_DEPENDENCY
        assert ranked[3].rank == 4
        # Transitive impact should be near the end
        assert ranked[-2].evidence_type == EvidenceType.IMPACT_TRANSITIVE or ranked[-1].evidence_type == EvidenceType.IMPACT_TRANSITIVE

    def test_truncation_limits_enforced(self):
        ranker = EvidenceRanker()
        items = [
            EvidenceItem(
                id=f"ev:item:{i}",
                evidence_type=EvidenceType.DIRECT_DEPENDENCY,
                source_entity_id="target",
                target_entity_id=f"callee_{i}",
                explanation=f"Dependency {i}",
                rank=1,
            )
            for i in range(25)
        ]

        ranked, is_truncated, reasons = ranker.rank_items(items, max_items=5)
        assert is_truncated is True
        assert len(ranked) == 5
        assert len(reasons) >= 1
        assert "capped at max_evidence_items=5" in reasons[0]

    def test_validator_detects_snapshot_mismatch(self):
        validator = EvidenceValidator()
        target = CodeEntityEvidence(
            entity_id="func:snap_WRONG:src/auth.py:login",
            name="login",
            entity_type="Function",
            file_path="src/auth.py",
            start_line=1,
            end_line=10,
        )

        warnings, missing = validator.validate_bundle(
            snapshot_id="snap_EXPECTED",
            target_entity=target,
            requirements=[],
            code_entities=[],
            relationships=[],
            tests=[],
            source_excerpts=[],
            items=[],
        )

        assert any("ID prefix does not match" in w for w in warnings)
        assert any("No software requirements" in m for m in missing)
        assert any("No automated test cases" in m for m in missing)

    def test_evidence_taxonomy_count_and_members(self):
        """Audit test: verify exact enum count is 13 and all expected members exist."""
        assert len(EvidenceType) == 13
        expected_members = {
            "target_entity",
            "direct_dependency",
            "caller",
            "related_class",
            "requirement_verified",
            "requirement_proposed",
            "requirement_transitive",
            "test_direct_verified",
            "test_direct_proposed",
            "test_transitive",
            "impact_direct",
            "impact_transitive",
            "source_excerpt",
        }
        actual_members = {m.value for m in EvidenceType}
        assert actual_members == expected_members

    def test_deterministic_ranking_tie_breaker_stability(self):
        """Audit test: verify ranking is 100% stable and independent of input ordering."""
        import random
        ranker = EvidenceRanker()
        items = [
            EvidenceItem(
                id=f"ev:item:{i:02d}",
                evidence_type=EvidenceType.DIRECT_DEPENDENCY,
                source_entity_id="func:snap1:src/auth.py:login",
                target_entity_id=f"func:snap1:src/callee_{i}.py:run",
                explanation=f"Dependency {i}",
                rank=1,
            )
            for i in range(15)
        ]

        # Rank original
        ranked_original, _, _ = ranker.rank_items(list(items), max_items=10)

        # Shuffle and rank 5 times, ensure output order is identical each time
        for seed in [42, 1337, 2026, 9999, 123]:
            shuffled = list(items)
            random.Random(seed).shuffle(shuffled)
            ranked_shuffled, _, _ = ranker.rank_items(shuffled, max_items=10)
            assert [it.id for it in ranked_shuffled] == [it.id for it in ranked_original]
            assert [it.rank for it in ranked_shuffled] == list(range(1, 11))

    def test_dependency_aware_truncation_preserves_endpoints_and_paths(
        self, mock_repo, mock_reader, mock_traceability, mock_testing, mock_impact, mock_source_store
    ):
        """
        Audit test: verify dependency-aware truncation at small limits.
        Retained relationships must have both source and target in code_entities.
        Retained impact paths must have all intermediate entities in code_entities.
        Sub-collections (requirements, tests, relationships) must match retained items.
        """
        retriever = EvidenceRetriever(
            repository=mock_repo,
            graph_reader=mock_reader,
            source_store=mock_source_store,
            impact_analyzer=mock_impact,
            traceability_service=mock_traceability,
            test_intelligence_service=mock_testing,
        )

        trans_imp = ImpactedEntity(
            entity_id="func:snap1:src/api.py:handle_request",
            name="handle_request",
            type="Function",
            file_path="src/api.py",
            start_line=5,
            end_line=20,
            depth=2,
            category=ImpactCategory.TRANSITIVE,
            representative_path=["func:snap1:src/auth.py:login", "func:snap1:src/db.py:find_user", "func:snap1:src/api.py:handle_request"],
            intermediate_entities=["func:snap1:src/db.py:find_user"],
        )
        mock_impact.analyze_impact.return_value = ImpactAnalysisResult(
            target_entity_id="func:snap1:src/auth.py:login",
            target_name="login",
            target_type="Function",
            snapshot_id="snap1",
            max_depth_requested=3,
            max_depth_reached=2,
            total_impacted=1,
            direct_impact_count=0,
            transitive_impact_count=1,
            direct_entities=(),
            transitive_entities=(trans_imp,),
            all_entities=(trans_imp,),
            intermediate_entities_resolved=(
                TraversedEntity(
                    id="func:snap1:src/db.py:find_user",
                    name="find_user",
                    label="Function",
                    file_path="src/db.py",
                    start_line=40,
                    end_line=55,
                    symbol_key="func:src/db.py:find_user",
                ),
            ),
        )

        # Request with small max_evidence_items = 2
        req = EvidenceRetrievalRequest(
            target_entity_id="func:snap1:src/auth.py:login",
            snapshot_id="snap1",
            max_evidence_items=2,
            include_heuristic=False,
        )
        bundle = retriever.retrieve_evidence(req)

        assert bundle.is_truncated is True
        assert len(bundle.items) <= 2
        assert any("truncated" in r or "capped" in r for r in bundle.truncation_reasons)

        # Check endpoints invariant: every retained relationship must have both endpoints in code_entities
        retained_ce_ids = {ce.entity_id for ce in bundle.code_entities}
        for rel in bundle.dependency_relationships:
            assert rel.source_id in retained_ce_ids
            assert rel.target_id in retained_ce_ids

        # If an impact item with intermediate entities is retained, its intermediate entities must be in code_entities
        for it in bundle.items:
            if it.evidence_type in (EvidenceType.IMPACT_DIRECT, EvidenceType.IMPACT_TRANSITIVE):
                intermediates = it.metadata.get("intermediate_entities", [])
                for inter in intermediates:
                    assert inter in retained_ce_ids

        # Sub-collections must synchronize with retained items
        retained_item_ids = {it.id for it in bundle.items}
        for r in bundle.requirements:
            assert any(it.source_entity_id == r.requirement_id for it in bundle.items)
        for t in bundle.tests:
            assert any(it.source_entity_id == t.test_entity_id for it in bundle.items)

    def test_retrieval_query_level_bounds_passed_to_graph_reader(
        self, mock_repo, mock_reader, mock_traceability, mock_testing, mock_impact, mock_source_store
    ):
        """Audit test: verify reader dependency queries receive limit parameter."""
        retriever = EvidenceRetriever(
            repository=mock_repo,
            graph_reader=mock_reader,
            source_store=mock_source_store,
            impact_analyzer=mock_impact,
            traceability_service=mock_traceability,
            test_intelligence_service=mock_testing,
        )

        req = EvidenceRetrievalRequest(
            target_entity_id="func:snap1:src/auth.py:login",
            snapshot_id="snap1",
            max_evidence_items=15,
            include_heuristic=False,
        )
        retriever.retrieve_evidence(req)

        # Verify limit passed to reader
        mock_reader.find_outgoing_dependencies.assert_called_with(
            "func:snap1:src/auth.py:login",
            "snap1",
            limit=15,
        )
        mock_reader.find_incoming_callers.assert_called_with(
            "func:snap1:src/auth.py:login",
            "snap1",
            limit=15,
        )

    def test_heuristic_inclusion_and_unresolved_reference_handling(
        self, mock_repo, mock_reader, mock_traceability, mock_testing, mock_impact, mock_source_store
    ):
        """Audit test: verify heuristic inclusion and unresolved reference tag."""
        # Add an unresolved outgoing dependency and a heuristic caller
        mock_reader.find_outgoing_dependencies.return_value = [
            DependencyEdge(
                relationship_id="edge:1",
                target_id="func:snap1:src/unknown.py:ext_lib",
                target_name="ext_lib",
                target_type="Function",
                relationship_type="CALLS",
                target_file="src/unknown.py",
                target_start_line=100,
                relationship_nature="unresolved",
                resolution_status="unresolved",
            )
        ]
        mock_reader.find_incoming_callers.return_value = [
            CallerNode(
                caller_id="func:snap1:src/heuri.py:guessed_caller",
                caller_name="guessed_caller",
                caller_type="Function",
                caller_file="src/heuri.py",
                caller_start_line=12,
                call_site_line=15,
                relationship_id="edge:2",
                confidence=0.6,
                relationship_nature="heuristic",
                resolution_status="heuristic",
            )
        ]

        retriever = EvidenceRetriever(
            repository=mock_repo,
            graph_reader=mock_reader,
            source_store=mock_source_store,
            impact_analyzer=mock_impact,
            traceability_service=mock_traceability,
            test_intelligence_service=mock_testing,
        )

        # When include_heuristic is False
        req_no_h = EvidenceRetrievalRequest(
            target_entity_id="func:snap1:src/auth.py:login",
            snapshot_id="snap1",
            include_heuristic=False,
        )
        bundle_no_h = retriever.retrieve_evidence(req_no_h)
        assert bundle_no_h.include_heuristic is False
        # Heuristic caller must NOT be present
        assert not any(it.source_entity_id == "func:snap1:src/heuri.py:guessed_caller" for it in bundle_no_h.items)
        # Unresolved dependency should NOT be traversable or in items
        assert not any("ext_lib" in it.explanation for it in bundle_no_h.items)

        # When include_heuristic is True
        req_h = EvidenceRetrievalRequest(
            target_entity_id="func:snap1:src/auth.py:login",
            snapshot_id="snap1",
            include_heuristic=True,
        )
        bundle_h = retriever.retrieve_evidence(req_h)
        assert bundle_h.include_heuristic is True
        # Heuristic caller should be present with HEURISTIC certainty
        caller_item = next((it for it in bundle_h.items if it.source_entity_id == "func:snap1:src/heuri.py:guessed_caller"), None)
        assert caller_item is not None
        assert caller_item.certainty == EvidenceCertainty.HEURISTIC

    def test_validator_enforces_sha256_hash_format(self):
        """Audit test: validator must detect non-64-character or non-hex source excerpt hashes."""
        validator = EvidenceValidator()
        target = CodeEntityEvidence(
            entity_id="func:snap1:src/auth.py:login",
            name="login",
            entity_type="Function",
            file_path="src/auth.py",
            start_line=1,
            end_line=10,
        )
        invalid_excerpt = SourceExcerptEvidence(
            entity_id="func:snap1:src/auth.py:login",
            file_path="src/auth.py",
            start_line=1,
            end_line=10,
            target_start_line=1,
            target_end_line=10,
            total_file_lines=50,
            content="def login(): pass",
            source_hash="not_a_valid_sha256_hash",
        )

        warnings, missing = validator.validate_bundle(
            snapshot_id="snap1",
            target_entity=target,
            requirements=[],
            code_entities=[target],
            relationships=[],
            tests=[],
            source_excerpts=[invalid_excerpt],
            items=[],
        )
        assert any("invalid SHA-256 integrity digest" in w for w in warnings)

    def test_validator_catches_dangling_relationship_endpoints(self):
        """Audit test: validator must warn if relationship endpoints are missing from known entities."""
        validator = EvidenceValidator()
        target = CodeEntityEvidence(
            entity_id="func:snap1:src/auth.py:login",
            name="login",
            entity_type="Function",
            file_path="src/auth.py",
            start_line=1,
            end_line=10,
        )
        dangling_rel = DependencyRelationshipEvidence(
            id="rel:calls:1",
            source_id="func:snap1:src/auth.py:login",
            target_id="func:snap1:src/ghost.py:missing_entity",
            relationship_type="CALLS",
            is_heuristic=False,
            confidence=1.0,
        )

        warnings, missing = validator.validate_bundle(
            snapshot_id="snap1",
            target_entity=target,
            requirements=[],
            code_entities=[target],  # ghost entity missing!
            relationships=[dangling_rel],
            tests=[],
            source_excerpts=[],
            items=[],
        )
        assert any("not in bundle code entities" in w for w in warnings)

    def test_validator_catches_missing_intermediate_entities(self):
        """Audit test: validator must warn if intermediate path entities are missing."""
        validator = EvidenceValidator()
        target = CodeEntityEvidence(
            entity_id="func:snap1:src/auth.py:login",
            name="login",
            entity_type="Function",
            file_path="src/auth.py",
            start_line=1,
            end_line=10,
        )
        impact_item = EvidenceItem(
            id="ev:impact:func:snap1:src/api.py:handler",
            evidence_type=EvidenceType.IMPACT_TRANSITIVE,
            source_entity_id="func:snap1:src/auth.py:login",
            target_entity_id="func:snap1:src/api.py:handler",
            explanation="Transitive impact via find_user",
            rank=1,
            metadata={"intermediate_entities": ["func:snap1:src/db.py:find_user"]},
        )
        handler_entity = CodeEntityEvidence(
            entity_id="func:snap1:src/api.py:handler",
            name="handler",
            entity_type="Function",
            file_path="src/api.py",
            start_line=1,
            end_line=10,
        )

        warnings, missing = validator.validate_bundle(
            snapshot_id="snap1",
            target_entity=target,
            requirements=[],
            code_entities=[target, handler_entity],  # db.find_user is missing!
            relationships=[],
            tests=[],
            source_excerpts=[],
            items=[impact_item],
        )
        assert any("is missing from code entities" in w for w in warnings)

