"""
Unit tests for IngestionService: directory scanning, noise filtering,
secret detection, streaming SHA-256 calculation, manifest generation,
reproducibility content hashing, and symlink security.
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
    """Verifies end-to-end repository ingestion, security guards, and manifest reproducibility."""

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
        assert bool(manifest.content_hash)  # Content hash must be populated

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

    def test_manifest_content_hash_reproducibility(self, tmp_path: Path):
        """Verifies identical contents in different directories produce the exact same content hash."""
        repo1 = tmp_path / "repo1"
        repo2 = tmp_path / "repo2"
        repo1.mkdir()
        repo2.mkdir()

        (repo1 / "main.py").write_text("print('hello')\n")
        (repo1 / "README.md").write_text("# Project\n")

        (repo2 / "main.py").write_text("print('hello')\n")
        (repo2 / "README.md").write_text("# Project\n")

        service = IngestionService()
        manifest1 = service.ingest_directory(repo1, repository_name="repo1", snapshot_id="snap_111")
        manifest2 = service.ingest_directory(repo2, repository_name="repo2", snapshot_id="snap_222")

        # Snapshot IDs and timestamps differ, but content_hash must be strictly identical
        assert manifest1.snapshot_id != manifest2.snapshot_id
        assert manifest1.content_hash == manifest2.content_hash

    def test_manifest_content_hash_changes_on_file_modification(self, tmp_path: Path):
        """Verifies that altering a single file byte changes the overall content hash."""
        repo = tmp_path / "repo"
        repo.mkdir()
        main_file = repo / "main.py"
        main_file.write_text("v1\n")

        service = IngestionService()
        manifest_v1 = service.ingest_directory(repo, repository_name="test")

        # Modify file
        main_file.write_text("v2\n")
        manifest_v2 = service.ingest_directory(repo, repository_name="test")

        assert manifest_v1.content_hash != manifest_v2.content_hash

    def test_model_immutability(self, tmp_path: Path):
        """Verifies that SnapshotManifest.files and IngestionConfig collections cannot be mutated."""
        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "test.py").write_text("pass\n")

        service = IngestionService()
        manifest = service.ingest_directory(repo, repository_name="immutability_test")

        # Verify files is a Tuple
        assert isinstance(manifest.files, tuple)

        # Attempting in-place mutation must fail with AttributeError
        with pytest.raises(AttributeError, match="has no attribute 'append'"):
            manifest.files.append(None)  # type: ignore

        # Verify IngestionConfig collections are tuples
        config = IngestionConfig()
        assert isinstance(config.ignored_directories, tuple)
        with pytest.raises(AttributeError, match="has no attribute 'append'"):
            config.ignored_directories.append(".custom")  # type: ignore

    def test_unsafe_directory_symlink_pruning(self, tmp_path: Path):
        """Verifies that a directory symlink pointing outside the repository is pruned."""
        outside_dir = tmp_path / "outside_dir"
        outside_dir.mkdir()
        (outside_dir / "external_secret.txt").write_text("secret outside repo\n")

        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "safe.py").write_text("pass\n")

        # Create symlink pointing outside
        symlink_dir = repo / "linked_outside"
        symlink_dir.symlink_to(outside_dir, target_is_directory=True)

        service = IngestionService()
        manifest = service.ingest_directory(repo, repository_name="symlink_test")

        # External file must NOT be present in manifest
        indexed_paths = [f.relative_path for f in manifest.files]
        assert "safe.py" in indexed_paths
        assert not any("external_secret.txt" in p for p in indexed_paths)

    def test_unsafe_file_symlink_marked_as_error(self, tmp_path: Path):
        """Verifies that a file symlink pointing outside repository root is flagged SKIPPED_ERROR."""
        outside_file = tmp_path / "outside_target.txt"
        outside_file.write_text("outside contents\n")

        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "normal.py").write_text("pass\n")

        symlink_file = repo / "symlink_to_outside.txt"
        symlink_file.symlink_to(outside_file)

        service = IngestionService()
        manifest = service.ingest_directory(repo, repository_name="symlink_file_test")

        file_map = {f.relative_path: f for f in manifest.files}
        assert "symlink_to_outside.txt" in file_map
        entry = file_map["symlink_to_outside.txt"]
        assert entry.status == FileStatus.SKIPPED_ERROR
        assert "outside repository root" in (entry.skip_reason or "")


class TestIngestionConfigCompatibility:
    """Verifies dual-limit alias synchronization, precedence, and boundary validation in IngestionConfig."""

    def test_only_max_file_count_supplied(self):
        """Supplying only legacy max_file_count synchronizes max_accepted_files and max_archive_entries."""
        cfg = IngestionConfig(max_file_count=2500)
        assert cfg.max_file_count == 2500
        assert cfg.max_accepted_files == 2500
        assert cfg.max_archive_entries == 100_000

    def test_only_max_accepted_files_supplied(self):
        """Supplying only canonical max_accepted_files synchronizes max_file_count."""
        cfg = IngestionConfig(max_accepted_files=3200)
        assert cfg.max_accepted_files == 3200
        assert cfg.max_file_count == 3200
        assert cfg.max_archive_entries == 100_000

    def test_both_supplied_with_identical_values(self):
        """Supplying both identical values maintains consistent limit state."""
        cfg = IngestionConfig(max_accepted_files=4000, max_file_count=4000)
        assert cfg.max_accepted_files == 4000
        assert cfg.max_file_count == 4000

    def test_both_supplied_with_conflicting_values_precedence(self):
        """When both are supplied with conflicting values, canonical max_accepted_files is authoritative."""
        cfg = IngestionConfig(max_accepted_files=1500, max_file_count=6000)
        assert cfg.max_accepted_files == 1500
        assert cfg.max_file_count == 1500

    def test_invalid_negative_or_zero_limits_rejected(self):
        """Non-positive limits must be rejected with Pydantic validation error."""
        with pytest.raises(Exception):
            IngestionConfig(max_accepted_files=0)

        with pytest.raises(Exception):
            IngestionConfig(max_accepted_files=-5)

        with pytest.raises(Exception):
            IngestionConfig(max_file_count=0)

        with pytest.raises(Exception):
            IngestionConfig(max_file_count=-100)

        with pytest.raises(Exception):
            IngestionConfig(max_archive_entries=0)

    def test_max_archive_entries_cannot_be_less_than_max_accepted_files(self):
        """Ensures raw entry safety ceiling cannot be configured smaller than accepted project file budget."""
        with pytest.raises(ValueError, match="cannot be smaller than max_accepted_files"):
            IngestionConfig(max_accepted_files=5000, max_archive_entries=1000)

    def test_preserves_lockfiles_and_configs_by_default(self):
        """Verify lockfiles, .gitignore, and linters are NOT ignored by default."""
        cfg = IngestionConfig()
        assert ".DS_Store" in cfg.ignored_file_names
        assert "Thumbs.db" in cfg.ignored_file_names
        # Meaningful project artifacts are preserved
        assert "package-lock.json" not in cfg.ignored_file_names
        assert "yarn.lock" not in cfg.ignored_file_names
        assert "poetry.lock" not in cfg.ignored_file_names
        assert "pnpm-lock.yaml" not in cfg.ignored_file_names
        assert ".gitignore" not in cfg.ignored_file_names
        assert ".gitattributes" not in cfg.ignored_file_names
        assert ".editorconfig" not in cfg.ignored_file_names
        assert ".pylintrc" not in cfg.ignored_file_names
