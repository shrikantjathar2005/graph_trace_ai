"""
Unit tests for IngestionService: directory scanning, noise filtering,
secret detection, streaming SHA-256 calculation, and manifest generation.
"""

import hashlib
import zipfile
from pathlib import Path
import pytest

from src.domain.models import (
    FileClassification,
    FileStatus,
    IngestionConfig,
    SnapshotManifest,
)
from src.services.ingestion import IngestionService


class TestIngestionService:
    """Verifies end-to-end repository ingestion and manifest precision."""

    def test_ingest_directory_with_mixed_artifacts(self, tmp_path: Path):
        repo_root = tmp_path / "sample_repo"
        repo_root.mkdir()

        # 1. Source code file
        src_file = repo_root / "src" / "calculator.py"
        src_file.parent.mkdir(parents=True)
        src_content = "def add(x: int, y: int) -> int:\n    return x + y\n"
        src_file.write_text(src_content, encoding="utf-8")

        # 2. Test file
        test_file = repo_root / "tests" / "test_calculator.py"
        test_file.parent.mkdir(parents=True)
        test_content = "from src.calculator import add\ndef test_add():\n    assert add(1, 2) == 3\n"
        test_file.write_text(test_content, encoding="utf-8")

        # 3. Documentation file
        doc_file = repo_root / "README.md"
        doc_file.write_text("# Calculator Project\nDocumentation here.\n", encoding="utf-8")

        # 4. Configuration file
        conf_file = repo_root / "config.json"
        conf_file.write_text('{"env": "development"}\n', encoding="utf-8")

        # 5. Noise directory: .git & node_modules
        git_dir = repo_root / ".git"
        git_dir.mkdir()
        (git_dir / "HEAD").write_text("ref: refs/heads/main\n")

        node_mod = repo_root / "node_modules" / "pkg"
        node_mod.mkdir(parents=True)
        (node_mod / "index.js").write_text("console.log('noise');\n")

        # 6. Noise file: .DS_Store
        (repo_root / ".DS_Store").write_bytes(b"\x00\x01\x02")

        # 7. Binary file: image.png
        (repo_root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")

        # 8. Secret file: .env
        (repo_root / ".env").write_text("DATABASE_PASSWORD=supersecret\n")

        service = IngestionService()
        manifest = service.ingest_directory(repo_root, repository_name="sample_repo")

        assert isinstance(manifest, SnapshotManifest)
        assert manifest.repository_name == "sample_repo"
        assert manifest.source_type == "directory"

        # Verify indexed files
        indexed_paths = {f.relative_path: f for f in manifest.files if f.status == FileStatus.INDEXED}
        assert "src/calculator.py" in indexed_paths
        assert "tests/test_calculator.py" in indexed_paths
        assert "README.md" in indexed_paths
        assert "config.json" in indexed_paths

        # Verify classifications
        assert indexed_paths["src/calculator.py"].classification == FileClassification.SOURCE_CODE
        assert indexed_paths["tests/test_calculator.py"].classification == FileClassification.TEST
        assert indexed_paths["README.md"].classification == FileClassification.DOCUMENTATION
        assert indexed_paths["config.json"].classification == FileClassification.CONFIGURATION

        # Verify SHA-256 hash correctness
        expected_src_sha = hashlib.sha256(src_content.encode("utf-8")).hexdigest()
        assert indexed_paths["src/calculator.py"].sha256_hash == expected_src_sha
        assert indexed_paths["src/calculator.py"].line_count == 2

        # Verify noise pruning
        all_paths = [f.relative_path for f in manifest.files]
        # Noise directories (.git, node_modules) should be completely pruned
        assert not any(".git/" in p for p in all_paths)
        assert not any("node_modules/" in p for p in all_paths)

        # Verify noise files (.DS_Store) skipped
        skipped_noise = {f.relative_path: f for f in manifest.files if f.status == FileStatus.SKIPPED_NOISE}
        assert ".DS_Store" in skipped_noise

        # Verify binary file skipped
        skipped_binary = {f.relative_path: f for f in manifest.files if f.status == FileStatus.SKIPPED_BINARY}
        assert "logo.png" in skipped_binary

        # Verify secret file skipped
        skipped_secret = {f.relative_path: f for f in manifest.files if f.status == FileStatus.SKIPPED_SECRET}
        assert ".env" in skipped_secret

    def test_ingest_zip_end_to_end(self, tmp_path: Path):
        zip_file = tmp_path / "repo.zip"
        storage_dir = tmp_path / "storage"

        with zipfile.ZipFile(zip_file, "w") as zf:
            zf.writestr("core/engine.py", "def run(): pass\n")
            zf.writestr(".env", "SECRET=12345\n")
            zf.writestr(".DS_Store", "binary noise")

        service = IngestionService()
        manifest, extracted_dir = service.ingest_zip(
            zip_path=zip_file,
            repository_name="test_zip_repo",
            storage_base_dir=storage_dir
        )

        assert manifest.repository_name == "test_zip_repo"
        assert manifest.source_type == "zip"
        assert extracted_dir.exists()
        assert (extracted_dir / "core" / "engine.py").exists()

        indexed = [f for f in manifest.files if f.status == FileStatus.INDEXED]
        assert len(indexed) == 1
        assert indexed[0].relative_path == "core/engine.py"
        assert indexed[0].classification == FileClassification.SOURCE_CODE
