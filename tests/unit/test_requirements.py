"""
Unit tests for Requirement-to-Code Traceability Engine (Milestone 2.5 Audit).

Tests domain models, multi-format parsing (JSON, CSV, Markdown, Text),
document provenance preservation, tamper-evident SHA-256 hashing,
duplicate ID detection, cross-repository/set isolation, idempotent re-import,
conflict rejection, human verification attribution, and direct vs transitive distinction.
"""

import json
import pytest
from unittest.mock import MagicMock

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
from src.requirements.parser import RequirementParser, RequirementParseError, MAX_REQUIREMENT_FILE_SIZE
from src.requirements.traceability_service import (
    DuplicateMappingError,
    RequirementConflictError,
    RequirementNotFoundError,
    TargetEntityNotFoundError,
    TraceabilityService,
)


class TestRequirementModels:
    """Tests for immutable domain models and enums."""

    def test_requirement_artifact_immutability(self):
        req = RequirementArtifact(
            id="req:repo1:set1:REQ-001",
            requirement_id="REQ-001",
            external_id="REQ-001",
            repository_id="repo1",
            requirement_set_id="set1",
            title="User Authentication",
            description="System shall authenticate users with password hash.",
            requirement_type=RequirementType.FUNCTIONAL,
            priority=RequirementPriority.HIGH,
            document_name="spec.json",
            document_format="json",
            location="item #1",
            content_hash="abc123hash",
            created_at="2026-11-09T00:00:00Z",
        )
        assert req.requirement_id == "REQ-001"
        assert req.external_id == "REQ-001"
        assert req.document_format == "json"
        assert req.priority == RequirementPriority.HIGH
        with pytest.raises(Exception):
            req.title = "Modified"  # frozen model

    def test_requirement_mapping_model(self):
        mapping = RequirementMapping(
            id="map:req_repo1_set1_REQ-001:func1:snap1",
            requirement_id="REQ-001",
            code_entity_id="func1",
            repository_id="repo1",
            snapshot_id="snap1",
            status=MappingStatus.PROPOSED,
            mapping_method=MappingMethod.MANUAL,
            evidence="Implements auth routine",
            verification_notes="Initial manual proposal",
            created_at="2026-11-09T00:00:00Z",
            updated_at="2026-11-09T00:00:00Z",
        )
        assert mapping.status == MappingStatus.PROPOSED
        assert mapping.mapping_method == MappingMethod.MANUAL
        assert mapping.confidence == 1.0
        assert mapping.updated_at == "2026-11-09T00:00:00Z"

    def test_traceability_coverage_calculation(self):
        cov = TraceabilityCoverage(
            snapshot_id="snap1",
            repository_id="repo1",
            total_requirements=10,
            verified_mapped_requirements=6,
            proposed_mapped_requirements=2,
            unmapped_requirements=2,
            total_mappings=8,
            verified_mappings=6,
            proposed_mappings=2,
            rejected_mappings=0,
            verified_coverage_percentage=60.0,
        )
        assert cov.verified_coverage_percentage == 60.0
        assert cov.total_requirements == 10


class TestRequirementParser:
    """Tests for multi-format parser (JSON, CSV, Markdown, Text) and provenance."""

    def test_parse_json_array(self):
        doc = json.dumps([
            {
                "id": "REQ-01",
                "title": "Password Hashing",
                "description": "Store passwords as argon2 hashes.",
                "type": "security",
                "priority": "critical",
            },
            {
                "id": "REQ-02",
                "title": "Rate Limiting",
                "description": "Limit requests to 100/minute.",
                "type": "performance",
                "priority": "medium",
            }
        ])
        set_id, reqs = RequirementParser.parse_document(
            content=doc,
            document_name="requirements.json",
            format="json",
            repository_id="repo_alpha",
        )
        assert len(reqs) == 2
        assert reqs[0].requirement_id == "REQ-01"
        assert reqs[0].document_format == "json"
        assert reqs[0].location == "item #1"
        assert reqs[0].requirement_type == RequirementType.SECURITY
        assert reqs[0].priority == RequirementPriority.CRITICAL
        assert len(reqs[0].content_hash) == 64
        assert reqs[1].requirement_id == "REQ-02"
        assert reqs[1].requirement_type == RequirementType.PERFORMANCE

    def test_parse_json_envelope(self):
        doc = json.dumps({
            "requirement_set_id": "v2_release",
            "requirements": [
                {
                    "requirement_id": "AUTH-10",
                    "title": "OAuth Login",
                    "description": "Support GitHub OAuth.",
                }
            ]
        })
        set_id, reqs = RequirementParser.parse_document(
            content=doc,
            document_name="envelope.json",
            format="json",
            repository_id="repo_alpha",
        )
        assert len(reqs) == 1
        assert reqs[0].requirement_id == "AUTH-10"
        assert reqs[0].requirement_set_id == "v2_release"
        assert reqs[0].id == "req:repo_alpha:v2_release:AUTH-10"

    def test_parse_csv(self):
        doc = """id,title,description,type,priority
REQ-CSV-01,Database Pooling,Manage connection pool of max 20,reliability,high
REQ-CSV-02,Health Check,Return HTTP 200 on /health,interface,low
"""
        set_id, reqs = RequirementParser.parse_document(
            content=doc,
            document_name="spec.csv",
            format="csv",
            repository_id="repo_alpha",
        )
        assert len(reqs) == 2
        assert reqs[0].requirement_id == "REQ-CSV-01"
        assert reqs[0].document_format == "csv"
        assert reqs[0].location == "row 2"
        assert reqs[0].requirement_type == RequirementType.RELIABILITY
        assert reqs[0].priority == RequirementPriority.HIGH
        assert reqs[1].requirement_id == "REQ-CSV-02"

    def test_parse_markdown_headings(self):
        doc = """# Software Requirements Specification

### REQ-MD-01: Session Management [security] [high]
Users sessions must invalidate after 30 minutes of inactivity.
Acceptance criteria: token is revoked on logout.

### REQ-MD-02: Export User Data [functional]
Users can download a JSON archive of their profile.
"""
        set_id, reqs = RequirementParser.parse_document(
            content=doc,
            document_name="README_reqs.md",
            format="markdown",
            repository_id="repo_alpha",
        )
        assert len(reqs) == 2
        assert reqs[0].requirement_id == "REQ-MD-01"
        assert reqs[0].title == "Session Management"
        assert "line 3" in reqs[0].location
        assert reqs[0].document_format == "markdown"
        assert "invalidate after 30 minutes" in reqs[0].description
        assert reqs[0].requirement_type == RequirementType.SECURITY
        assert reqs[0].priority == RequirementPriority.HIGH
        assert reqs[1].requirement_id == "REQ-MD-02"
        assert reqs[1].title == "Export User Data"

    def test_parse_markdown_bullets(self):
        doc = """* **REQ-B-01**: Caching Layer - Cache graph traversals in memory.
* **REQ-B-02**: CORS Whitelist - Enforce strictly permitted origins.
"""
        set_id, reqs = RequirementParser.parse_document(
            content=doc,
            document_name="bullets.md",
            format="markdown",
            repository_id="repo_alpha",
        )
        assert len(reqs) == 2
        assert reqs[0].requirement_id == "REQ-B-01"
        assert reqs[0].title == "Caching Layer"
        assert reqs[0].document_format == "markdown"
        assert "line 1 (bullet)" in reqs[0].location
        assert "Cache graph traversals" in reqs[0].description
        assert reqs[1].requirement_id == "REQ-B-02"

    def test_parse_plain_text(self):
        doc = """REQ-TXT-01: Background Task Worker
Workers must process queue jobs with exponential backoff on failure.

REQ-TXT-02: Audit Logging
All security-relevant actions must be written to an immutable log file.
"""
        set_id, reqs = RequirementParser.parse_document(
            content=doc,
            document_name="requirements.txt",
            format="text",
            repository_id="repo_alpha",
        )
        assert len(reqs) == 2
        assert reqs[0].requirement_id == "REQ-TXT-01"
        assert reqs[0].title == "Background Task Worker"
        assert reqs[0].document_format == "text"
        assert "paragraph 1" in reqs[0].location
        assert reqs[1].requirement_id == "REQ-TXT-02"

    def test_duplicate_requirement_id_rejection(self):
        doc = json.dumps([
            {"id": "REQ-DUP", "title": "First", "description": "Desc 1"},
            {"id": "REQ-DUP", "title": "Second", "description": "Desc 2"},
        ])
        with pytest.raises(RequirementParseError) as exc:
            RequirementParser.parse_document(
                content=doc,
                document_name="dups.json",
                format="json",
                repository_id="repo_alpha",
            )
        assert "Duplicate requirement ID 'REQ-DUP'" in str(exc.value)

    def test_empty_content_rejection(self):
        with pytest.raises(RequirementParseError):
            RequirementParser.parse_document(
                content="   ",
                document_name="empty.txt",
                format="text",
                repository_id="repo_alpha",
            )

    def test_max_file_size_exceeded_rejected(self):
        oversized = "a" * (MAX_REQUIREMENT_FILE_SIZE + 100)
        with pytest.raises(RequirementParseError) as exc:
            RequirementParser.parse_document(
                content=oversized,
                document_name="large.txt",
                format="text",
                repository_id="repo_alpha",
            )
        assert "exceeds maximum allowed size of 5 MB" in str(exc.value)


class TestTraceabilityService:
    """Unit tests for TraceabilityService with mocked Neo4jRepository."""

    def test_import_requirements(self):
        mock_repo = MagicMock()
        mock_repo.execute_read.return_value = []  # No existing conflict
        mock_repo.execute_write.return_value = None

        service = TraceabilityService(repository=mock_repo)
        reqs = [
            RequirementArtifact(
                id="req:repo1:set1:REQ-1",
                requirement_id="REQ-1",
                external_id="REQ-1",
                repository_id="repo1",
                requirement_set_id="set1",
                title="T1",
                description="D1",
                requirement_type=RequirementType.FUNCTIONAL,
                priority=RequirementPriority.HIGH,
                document_name="doc.json",
                document_format="json",
                location=None,
                content_hash="h1",
                created_at="2026-11-09T00:00:00Z",
            )
        ]
        set_id, saved = service.import_requirements("repo1", reqs)
        assert len(saved) == 1
        assert mock_repo.execute_write.call_count == 2

    def test_reimport_identical_content_idempotent(self):
        """Idempotent re-import of identical requirement content succeeds."""
        mock_repo = MagicMock()
        # Mock finding an existing requirement with identical content_hash
        mock_repo.execute_read.return_value = [
            {
                "id": "req:repo1:set1:REQ-1",
                "content_hash": "identical_hash",
                "requirement_id": "REQ-1",
                "requirement_set_id": "set1",
            }
        ]
        mock_repo.execute_write.return_value = None

        service = TraceabilityService(repository=mock_repo)
        reqs = [
            RequirementArtifact(
                id="req:repo1:set1:REQ-1",
                requirement_id="REQ-1",
                external_id="REQ-1",
                repository_id="repo1",
                requirement_set_id="set1",
                title="T1",
                description="D1",
                document_name="doc.json",
                document_format="json",
                content_hash="identical_hash",
                created_at="2026-11-09T00:00:00Z",
            )
        ]
        set_id, saved = service.import_requirements("repo1", reqs)
        assert len(saved) == 1

    def test_reimport_conflicting_content_rejected(self):
        """Attempting to overwrite a requirement in the same set with different content is rejected."""
        mock_repo = MagicMock()
        # Mock finding an existing requirement with different content_hash
        mock_repo.execute_read.return_value = [
            {
                "id": "req:repo1:set1:REQ-1",
                "content_hash": "original_hash_12345",
                "requirement_id": "REQ-1",
                "requirement_set_id": "set1",
            }
        ]

        service = TraceabilityService(repository=mock_repo)
        reqs = [
            RequirementArtifact(
                id="req:repo1:set1:REQ-1",
                requirement_id="REQ-1",
                external_id="REQ-1",
                repository_id="repo1",
                requirement_set_id="set1",
                title="T1 Changed",
                description="D1 Changed",
                document_name="doc.json",
                document_format="json",
                content_hash="differing_hash_67890",
                created_at="2026-11-09T00:00:00Z",
            )
        ]
        with pytest.raises(RequirementConflictError) as exc:
            service.import_requirements("repo1", reqs)
        assert "already exists with different content" in str(exc.value)

    def test_cross_repository_external_id_independence(self):
        """Two repositories can have REQ-001 without ID collision."""
        doc = json.dumps([{"id": "REQ-001", "title": "Alpha Req", "description": "Desc"}])

        _, reqs_a = RequirementParser.parse_document(
            content=doc,
            filename="srs.json",
            repository_id="repo_alpha",
            requirement_set_id="set_1",
        )
        _, reqs_b = RequirementParser.parse_document(
            content=doc,
            filename="srs.json",
            repository_id="repo_beta",
            requirement_set_id="set_1",
        )

        assert reqs_a[0].id == "req:repo_alpha:set_1:REQ-001"
        assert reqs_b[0].id == "req:repo_beta:set_1:REQ-001"
        assert reqs_a[0].id != reqs_b[0].id
        assert reqs_a[0].requirement_id == reqs_b[0].requirement_id == "REQ-001"

    def test_requirement_set_isolation(self):
        """Two requirement sets in the same repository have distinct node IDs."""
        doc = json.dumps([{"id": "REQ-001", "title": "Alpha Req", "description": "Desc"}])

        _, reqs_v1 = RequirementParser.parse_document(
            content=doc,
            filename="srs.json",
            repository_id="repo_alpha",
            requirement_set_id="v1_baseline",
        )
        _, reqs_v2 = RequirementParser.parse_document(
            content=doc,
            filename="srs.json",
            repository_id="repo_alpha",
            requirement_set_id="v2_revision",
        )

        assert reqs_v1[0].id == "req:repo_alpha:v1_baseline:REQ-001"
        assert reqs_v2[0].id == "req:repo_alpha:v2_revision:REQ-001"
        assert reqs_v1[0].id != reqs_v2[0].id

    def test_create_mapping_validation(self):
        mock_repo = MagicMock()
        mock_repo.execute_read.side_effect = [
            # 1. get_requirement
            [{
                "id": "req:repo1:set1:REQ-1",
                "requirement_id": "REQ-1",
                "external_id": "REQ-1",
                "repository_id": "repo1",
                "requirement_set_id": "set1",
                "title": "T",
                "description": "D",
                "type": "functional",
                "priority": "high",
                "document_name": "f",
                "document_format": "json",
                "location": None,
                "content_hash": "h",
                "created_at": "t",
            }],
            # 2. entity check in snapshot (with matching repository_id)
            [{"repo_id": "repo1", "id": "func1", "name": "func1", "type": "Function"}],
            # 3. duplicate check
            [],
            # 4. get_mapping_by_id (after creation)
            [{
                "id": "map:req_repo1_set1_REQ-1:func1:snap1",
                "requirement_id": "REQ-1",
                "code_entity_id": "func1",
                "repository_id": "repo1",
                "snapshot_id": "snap1",
                "status": "proposed",
                "mapping_method": "manual",
                "evidence": "evidence notes",
                "verification_notes": None,
                "created_at": "2026-11-09T00:00:00Z",
                "updated_at": "2026-11-09T00:00:00Z",
                "verified_at": None,
                "verified_by": None,
                "confidence": 1.0,
            }],
        ]
        mock_repo.execute_write.return_value = None

        service = TraceabilityService(repository=mock_repo)
        mapping = service.create_mapping(
            requirement_id="REQ-1",
            code_entity_id="func1",
            snapshot_id="snap1",
            status=MappingStatus.PROPOSED,
            mapping_method=MappingMethod.MANUAL,
            evidence="evidence notes",
        )
        assert mapping.id == "map:req_repo1_set1_REQ-1:func1:snap1"
        assert mapping.status == MappingStatus.PROPOSED

    def test_cross_repository_mapping_rejected(self):
        """Mappings cannot cross repository boundaries."""
        mock_repo = MagicMock()
        mock_repo.execute_read.side_effect = [
            # 1. get_requirement belonging to repo1
            [{
                "id": "req:repo1:set1:REQ-1",
                "requirement_id": "REQ-1",
                "repository_id": "repo1",
                "requirement_set_id": "set1",
                "title": "T",
                "description": "D",
                "type": "functional",
                "priority": "high",
                "document_name": "f",
                "content_hash": "h",
                "created_at": "t",
            }],
            # 2. entity check in snapshot belonging to repo2
            [{"repo_id": "repo2", "id": "func1", "name": "func1", "type": "Function"}],
        ]

        service = TraceabilityService(repository=mock_repo)
        with pytest.raises(ValueError) as exc:
            service.create_mapping(
                requirement_id="REQ-1",
                code_entity_id="func1",
                snapshot_id="snap_repo2",
                status=MappingStatus.PROPOSED,
            )
        assert "Cross-repository mapping rejected" in str(exc.value)

    def test_prevent_heuristic_auto_verification(self):
        mock_repo = MagicMock()
        service = TraceabilityService(repository=mock_repo)
        with pytest.raises(ValueError) as exc:
            service.create_mapping(
                requirement_id="REQ-1",
                code_entity_id="func1",
                snapshot_id="snap1",
                status=MappingStatus.VERIFIED,
                mapping_method=MappingMethod.HEURISTIC,
            )
        assert "Heuristic mappings cannot be created directly with VERIFIED status" in str(exc.value)

    def test_verification_requires_attribution(self):
        """Transitioning to VERIFIED requires non-empty verifier attribution."""
        mock_repo = MagicMock()
        # Mock get_mapping returning unverified mapping
        mock_repo.execute_read.return_value = [
            {
                "id": "map1",
                "requirement_id": "REQ-1",
                "code_entity_id": "func1",
                "repository_id": "repo1",
                "snapshot_id": "snap1",
                "status": "proposed",
                "mapping_method": "manual",
                "evidence": None,
                "verification_notes": None,
                "created_at": "t",
                "verified_at": None,
                "verified_by": None,
                "confidence": 1.0,
            }
        ]

        service = TraceabilityService(repository=mock_repo)
        with pytest.raises(ValueError) as exc:
            service.update_mapping(
                mapping_id="map1",
                status=MappingStatus.VERIFIED,
                verified_by="",  # Empty attribution
            )
        assert "Verification requires a supplied verifier attribution" in str(exc.value)

    def test_update_mapping_status_with_attribution(self):
        mock_repo = MagicMock()
        # Mock get_mapping_by_id then execute_write then get_mapping_by_id
        mock_repo.execute_read.side_effect = [
            [{"id": "map1", "requirement_id": "REQ-1", "code_entity_id": "func1", "repository_id": "repo1", "snapshot_id": "snap1", "status": "proposed", "mapping_method": "manual", "evidence": None, "verification_notes": None, "created_at": "t", "updated_at": "t", "verified_at": None, "verified_by": None, "confidence": 1.0}],
            [{"id": "map1", "requirement_id": "REQ-1", "code_entity_id": "func1", "repository_id": "repo1", "snapshot_id": "snap1", "status": "verified", "mapping_method": "manual", "evidence": "approved", "verification_notes": "approved", "created_at": "t", "updated_at": "t2", "verified_at": "t2", "verified_by": "lead_dev", "confidence": 1.0}],
        ]
        mock_repo.execute_write.return_value = None

        service = TraceabilityService(repository=mock_repo)
        updated = service.update_mapping(
            mapping_id="map1",
            status=MappingStatus.VERIFIED,
            verified_by="lead_dev",
            evidence="approved",
        )
        assert updated is not None
        assert updated.status == MappingStatus.VERIFIED
        assert updated.verified_by == "lead_dev"

    def test_direct_vs_transitive_traceability_distinction(self):
        """Direct mappings are distance=0/is_direct=True; callers are distance>=1/is_direct=False."""
        mock_repo = MagicMock()
        # 1. Direct query returns direct requirement R1
        # 2. Transitive query returns R2 via dependency path
        mock_repo.execute_read.side_effect = [
            # Direct records
            [
                {
                    "id": "req:repo1:set1:R1",
                    "requirement_id": "R1",
                    "external_id": "R1",
                    "repository_id": "repo1",
                    "requirement_set_id": "set1",
                    "title": "Direct Req",
                    "description": "Directly implemented",
                    "type": "functional",
                    "priority": "high",
                    "document_name": "spec.json",
                    "document_format": "json",
                    "location": "item #1",
                    "content_hash": "hash1",
                    "created_at": "t",
                    "mapping_status": "verified",
                    "mapping_method": "manual",
                    "evidence": "Direct code annotation",
                }
            ],
            # Transitive records
            [
                {
                    "id": "req:repo1:set1:R2",
                    "requirement_id": "R2",
                    "external_id": "R2",
                    "repository_id": "repo1",
                    "requirement_set_id": "set1",
                    "title": "Transitive Req",
                    "description": "Downstream implemented",
                    "type": "functional",
                    "priority": "medium",
                    "document_name": "spec.json",
                    "document_format": "json",
                    "location": "item #2",
                    "content_hash": "hash2",
                    "created_at": "t",
                    "mapping_status": "verified",
                    "mapping_method": "manual",
                    "evidence": "Downstream dep",
                    "transitive_distance": 2,
                    "path_via": ["func_b", "helper", "func_a"],
                }
            ],
        ]

        service = TraceabilityService(repository=mock_repo)
        items = service.get_reverse_traceability(
            entity_id="func_b",
            snapshot_id="snap1",
            include_transitive=True,
        )

        assert len(items) == 2
        # Direct item
        assert items[0].requirement.requirement_id == "R1"
        assert items[0].is_direct is True
        assert items[0].transitive_distance == 0
        assert items[0].path_via == ()

        # Transitive item
        assert items[1].requirement.requirement_id == "R2"
        assert items[1].is_direct is False
        assert items[1].transitive_distance == 2
        assert items[1].path_via == ("func_b", "helper", "func_a")

    def test_get_coverage_zero_denominator_safety(self):
        mock_repo = MagicMock()
        mock_repo.execute_read.side_effect = [
            [{"repository_id": "repo1"}],  # snapshot check
            [{"total_requirements": 0, "verified_mapped_requirements": 0, "proposed_mapped_requirements": 0, "unmapped_requirements": 0}],
            [{"total_mappings": 0, "verified_mappings": 0, "proposed_mappings": 0, "rejected_mappings": 0}],
        ]

        service = TraceabilityService(repository=mock_repo)
        cov = service.get_coverage(snapshot_id="snap_empty")
        assert cov.total_requirements == 0
        assert cov.verified_coverage_percentage == 0.0
