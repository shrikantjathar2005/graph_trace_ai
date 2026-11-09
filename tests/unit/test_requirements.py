"""
Unit tests for Requirement-to-Code Traceability Engine (Milestone 2.5).

Tests domain models, multi-format parsing (JSON, CSV, Markdown, Text),
tamper-evident SHA-256 hashing, duplicate ID detection, mapping lifecycle
(PROPOSED, VERIFIED, REJECTED), and coverage calculations.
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
from src.requirements.parser import RequirementParser
from src.requirements.traceability_service import TraceabilityService


class TestRequirementModels:
    """Tests for immutable domain models and enums."""

    def test_requirement_artifact_immutability(self):
        req = RequirementArtifact(
            id="req:repo1:REQ-001",
            requirement_id="REQ-001",
            repository_id="repo1",
            requirement_set_id="set1",
            title="User Authentication",
            description="System shall authenticate users with password hash.",
            requirement_type=RequirementType.FUNCTIONAL,
            priority=RequirementPriority.HIGH,
            document_name="spec.json",
            location="line 1",
            content_hash="abc123hash",
            created_at="2026-11-09T00:00:00Z",
        )
        assert req.requirement_id == "REQ-001"
        assert req.priority == RequirementPriority.HIGH
        with pytest.raises(Exception):
            req.title = "Modified"  # frozen model

    def test_requirement_mapping_model(self):
        mapping = RequirementMapping(
            id="map:REQ-001:func1:snap1",
            requirement_id="REQ-001",
            code_entity_id="func1",
            repository_id="repo1",
            snapshot_id="snap1",
            status=MappingStatus.PROPOSED,
            mapping_method=MappingMethod.MANUAL,
            evidence="Implements auth routine",
            created_at="2026-11-09T00:00:00Z",
        )
        assert mapping.status == MappingStatus.PROPOSED
        assert mapping.mapping_method == MappingMethod.MANUAL
        assert mapping.confidence == 1.0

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
    """Tests for multi-format parser (JSON, CSV, Markdown, Text)."""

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
        assert reqs[1].requirement_id == "REQ-TXT-02"

    def test_duplicate_requirement_id_rejection(self):
        doc = json.dumps([
            {"id": "REQ-DUP", "title": "First", "description": "Desc 1"},
            {"id": "REQ-DUP", "title": "Second", "description": "Desc 2"},
        ])
        with pytest.raises(Exception) as exc:
            RequirementParser.parse_document(
                content=doc,
                document_name="dups.json",
                format="json",
                repository_id="repo_alpha",
            )
        assert "Duplicate requirement ID 'REQ-DUP'" in str(exc.value)

    def test_empty_content_rejection(self):
        with pytest.raises(Exception):
            RequirementParser.parse_document(
                content="   ",
                document_name="empty.txt",
                format="text",
                repository_id="repo_alpha",
            )


class TestTraceabilityService:
    """Unit tests for TraceabilityService with mocked Neo4jRepository."""

    def test_import_requirements(self):
        mock_repo = MagicMock()
        mock_repo.execute_write.return_value = None

        service = TraceabilityService(repository=mock_repo)
        reqs = [
            RequirementArtifact(
                id="req:repo1:REQ-1",
                requirement_id="REQ-1",
                repository_id="repo1",
                requirement_set_id="set1",
                title="T1",
                description="D1",
                requirement_type=RequirementType.FUNCTIONAL,
                priority=RequirementPriority.HIGH,
                document_name="doc.json",
                location=None,
                content_hash="h1",
                created_at="2026-11-09T00:00:00Z",
            )
        ]
        set_id, saved = service.import_requirements("repo1", reqs)
        assert len(saved) == 1
        assert mock_repo.execute_write.call_count == 2

    def test_create_mapping_validation(self):
        mock_repo = MagicMock()
        mock_repo.execute_read.side_effect = [
            # 1. get_requirement
            [{
                "id": "req:repo1:REQ-1",
                "requirement_id": "REQ-1",
                "repository_id": "repo1",
                "requirement_set_id": "set1",
                "title": "T",
                "description": "D",
                "type": "functional",
                "priority": "high",
                "document_name": "f",
                "location": None,
                "content_hash": "h",
                "created_at": "t",
            }],
            # 2. entity check in snapshot
            [{"id": "func1", "name": "func1", "type": "Function"}],
            # 3. duplicate check
            [],
            # 4. get_mapping_by_id (after creation)
            [{
                "id": "map:REQ-1:func1:snap1",
                "requirement_id": "REQ-1",
                "code_entity_id": "func1",
                "repository_id": "repo1",
                "snapshot_id": "snap1",
                "status": "proposed",
                "mapping_method": "manual",
                "evidence": "evidence notes",
                "created_at": "2026-11-09T00:00:00Z",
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
        assert mapping.id == "map:REQ-1:func1:snap1"
        assert mapping.status == MappingStatus.PROPOSED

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

    def test_update_mapping_status(self):
        mock_repo = MagicMock()
        # Mock get_mapping_by_id then execute_write then get_mapping_by_id
        mock_repo.execute_read.side_effect = [
            [{"id": "map1", "requirement_id": "REQ-1", "code_entity_id": "func1", "repository_id": "repo1", "snapshot_id": "snap1", "status": "proposed", "mapping_method": "manual", "evidence": None, "created_at": "t", "verified_at": None, "verified_by": None, "confidence": 1.0}],
            [{"id": "map1", "requirement_id": "REQ-1", "code_entity_id": "func1", "repository_id": "repo1", "snapshot_id": "snap1", "status": "verified", "mapping_method": "manual", "evidence": "approved", "created_at": "t", "verified_at": "t2", "verified_by": "lead_dev", "confidence": 1.0}],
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
