"""
Integration test connecting the Repository Ingestion Engine to the Parsing Orchestrator.

Verifies that the orchestrator consumes the SnapshotManifest directly,
respects ingestion exclusions, and accurately coordinates AST extraction.
"""

from pathlib import Path
import pytest

from src.parsers.base import ParsingOrchestrator
from src.parsers.python.parser import PythonAstParser
from src.services.ingestion import IngestionService


class TestParsingOrchestratorIntegration:
    """Verifies pipeline flow from IngestionService SnapshotManifest to AST extraction."""

    def test_orchestrator_consumes_snapshot_manifest(self, tmp_path: Path):
        repo_dir = tmp_path / "mock_repo"
        repo_dir.mkdir()

        # 1. Source code file
        auth_file = repo_dir / "auth.py"
        auth_file.write_text(
            '''import jwt

class AuthTokenManager:
    """Manages creation and verification of JWTs."""
    def __init__(self, secret: str):
        self.secret = secret

    def verify_token(self, token: str) -> bool:
        return jwt.decode(token, self.secret)
'''
        )

        # 2. Test file
        test_file = repo_dir / "tests" / "test_auth.py"
        test_file.parent.mkdir(parents=True)
        test_file.write_text(
            '''from auth import AuthTokenManager

def test_token_verification():
    mgr = AuthTokenManager(secret="test_secret")
    assert mgr.verify_token("dummy") is False
'''
        )

        # 3. Documentation (must be skipped by code parser)
        (repo_dir / "README.md").write_text("# Project Auth\nDocumentation.\n")

        # 4. Noise file (.DS_Store) and secret (.env) (filtered out by ingestion engine)
        (repo_dir / ".DS_Store").write_bytes(b"\x00\x01\x02")
        (repo_dir / ".env").write_text("API_SECRET=supersecret\n")

        # Step 1: Ingest directory
        ingest_service = IngestionService()
        manifest = ingest_service.ingest_directory(repo_dir, repository_name="auth_repo")

        # Step 2: Orchestrate AST parsing
        orchestrator = ParsingOrchestrator()
        orchestrator.register_parser(PythonAstParser())

        extraction_result = orchestrator.parse_snapshot(manifest, repo_dir)

        # Step 3: Verify extraction results
        assert extraction_result.snapshot_id == manifest.snapshot_id
        assert extraction_result.repository_name == "auth_repo"
        assert extraction_result.total_files_parsed == 2  # auth.py and tests/test_auth.py
        assert extraction_result.total_classes == 1        # AuthTokenManager
        assert extraction_result.total_methods == 2        # __init__, verify_token
        assert extraction_result.total_functions == 1      # test_token_verification
        assert extraction_result.total_imports >= 2        # import jwt, from auth import AuthTokenManager
        assert extraction_result.total_calls >= 3          # jwt.decode, AuthTokenManager(), mgr.verify_token

        # Step 4: Verify entity IDs and provenance
        auth_res = next(f for f in extraction_result.files if f.relative_path == "auth.py")
        cls_entity = auth_res.classes[0]
        assert cls_entity.name == "AuthTokenManager"
        assert cls_entity.entity_id == f"class:{manifest.snapshot_id}:auth.py:AuthTokenManager"
        assert cls_entity.start_line == 3
        assert cls_entity.end_line == 9

        # Verify no parsing errors
        assert len(extraction_result.parsing_errors) == 0
