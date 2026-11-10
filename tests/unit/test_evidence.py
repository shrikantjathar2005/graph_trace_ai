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
