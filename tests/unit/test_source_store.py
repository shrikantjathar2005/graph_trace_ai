"""
Unit tests for GraphTrace AI Persistent Source Code Storage Service (SourceStore).

Tests staged snapshot persistence, atomic commit, discard, SHA-256 integrity
verification, path security, symlink rejection, and contextual line slicing.
"""

from datetime import datetime, timezone
import hashlib
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from src.infrastructure.security import PathSecurityError
from src.graph.models import SnapshotStatus, GraphSnapshotInfo, RepositoryInfo
from src.services.source_store import (
    SourceStore,
    SourceStoreError,
    SourceNotFoundError,
    SourcePathSecurityError,
    SourceIntegrityError,
)
from src.domain.models import (
    FileClassification,
    FileEntry,
    FileStatus,
    SnapshotManifest,
)


@pytest.fixture
def temp_store(tmp_path):
    storage_root = tmp_path / "snapshots"
    return SourceStore(storage_root=storage_root)


@pytest.fixture
def sample_repo(tmp_path):
    repo_dir = tmp_path / "repo_extract"
    repo_dir.mkdir(parents=True, exist_ok=True)

    file_a = repo_dir / "service.py"
    file_a.write_text(
        "import sys\n"
        "\n"
        "class WorkerService:\n"
        "    def __init__(self, name: str):\n"
        "        self.name = name\n"
        "\n"
        "    def run(self) -> None:\n"
        "        print(f'Running {self.name}')\n"
        "\n"
        "def helper():\n"
        "    return 42\n",
        encoding="utf-8",
    )

    nested_dir = repo_dir / "pkg"
    nested_dir.mkdir(parents=True, exist_ok=True)
    file_b = nested_dir / "utils.py"
    file_b.write_text(
        "# Utils module\n"
        "def compute(x: int) -> int:\n"
        "    return x * 2\n",
        encoding="utf-8",
    )

    return repo_dir


def _make_manifest(repo_dir: Path, snapshot_id: str) -> SnapshotManifest:
    f_a = repo_dir / "service.py"
    f_b = repo_dir / "pkg" / "utils.py"
    hash_a = hashlib.sha256(f_a.read_bytes()).hexdigest()
    hash_b = hashlib.sha256(f_b.read_bytes()).hexdigest()

    entries = (
        FileEntry(
            relative_path="service.py",
            size_bytes=f_a.stat().st_size,
            sha256_hash=hash_a,
            classification=FileClassification.SOURCE_CODE,
            status=FileStatus.INDEXED,
            line_count=11,
        ),
        FileEntry(
            relative_path="pkg/utils.py",
            size_bytes=f_b.stat().st_size,
            sha256_hash=hash_b,
            classification=FileClassification.SOURCE_CODE,
            status=FileStatus.INDEXED,
            line_count=3,
        ),
    )

    return SnapshotManifest(
        snapshot_id=snapshot_id,
        repository_name="test_repo",
        source_type="directory",
        created_at=datetime.now(timezone.utc),
        content_hash="mock_content_hash",
        total_files_scanned=2,
        indexed_files_count=2,
        skipped_files_count=0,
        total_bytes_scanned=f_a.stat().st_size + f_b.stat().st_size,
        files=entries,
    )


class TestSourceStorePersistence:
    def test_stage_and_commit_snapshot(self, temp_store, sample_repo):
        snapshot_id = "snap-12345"
        manifest = _make_manifest(sample_repo, snapshot_id)

        assert not temp_store.has_snapshot(snapshot_id)

        staging_path = temp_store.stage_snapshot(
            snapshot_id=snapshot_id,
            extract_target=sample_repo,
            manifest=manifest,
        )

        assert staging_path.exists()
        assert not temp_store.has_snapshot(snapshot_id)

        committed_path = temp_store.commit_snapshot(snapshot_id)
        assert temp_store.has_snapshot(snapshot_id)
        assert committed_path.exists()

        stored_file_a = committed_path / "src" / "service.py"
        assert stored_file_a.exists()
        assert "WorkerService" in stored_file_a.read_text(encoding="utf-8")

        manifest_file = committed_path / "manifest.json"
        assert manifest_file.exists()

    def test_stage_and_discard_snapshot(self, temp_store, sample_repo):
        snapshot_id = "snap-discard-1"
        manifest = _make_manifest(sample_repo, snapshot_id)

        temp_store.stage_snapshot(snapshot_id, sample_repo, manifest)
        temp_store.discard_snapshot(snapshot_id)

        assert not temp_store.has_snapshot(snapshot_id)
        assert not temp_store.get_staging_dir(snapshot_id).exists()
        assert not temp_store.get_snapshot_dir(snapshot_id).exists()

    def test_discard_committed_snapshot(self, temp_store, sample_repo):
        snapshot_id = "snap-committed-discard"
        manifest = _make_manifest(sample_repo, snapshot_id)

        temp_store.stage_snapshot(snapshot_id, sample_repo, manifest)
        temp_store.commit_snapshot(snapshot_id)
        assert temp_store.has_snapshot(snapshot_id)

        temp_store.discard_snapshot(snapshot_id)
        assert not temp_store.has_snapshot(snapshot_id)


class TestSourceStoreSlicing:
    def test_get_source_slice_with_context(self, temp_store, sample_repo):
        snapshot_id = "snap-slice"
        manifest = _make_manifest(sample_repo, snapshot_id)
        temp_store.stage_snapshot(snapshot_id, sample_repo, manifest)
        temp_store.commit_snapshot(snapshot_id)

        # WorkerService.run is lines 7-8 in service.py (1-based)
        slice_result = temp_store.get_source_slice(
            snapshot_id=snapshot_id,
            relative_path="service.py",
            start_line=7,
            end_line=8,
            context_lines=2,
        )

        assert slice_result.file_path == "service.py"
        assert slice_result.target_start_line == 7
        assert slice_result.target_end_line == 8
        assert slice_result.slice_start_line == 5  # 7 - 2
        assert slice_result.slice_end_line == 10  # 8 + 2
        assert slice_result.total_lines == 11
        assert slice_result.sha256_hash is not None

        # Check line flags
        lines = slice_result.lines
        assert len(lines) == 6  # 5, 6, 7, 8, 9, 10
        line_map = {item.line_number: item for item in lines}
        assert not line_map[5].is_target
        assert not line_map[6].is_target
        assert line_map[7].is_target
        assert "def run" in line_map[7].content
        assert line_map[8].is_target
        assert not line_map[9].is_target
        assert not line_map[10].is_target

    def test_get_source_slice_bounds_clamping(self, temp_store, sample_repo):
        snapshot_id = "snap-clamp"
        manifest = _make_manifest(sample_repo, snapshot_id)
        temp_store.stage_snapshot(snapshot_id, sample_repo, manifest)
        temp_store.commit_snapshot(snapshot_id)

        # Request with huge context lines
        slice_result = temp_store.get_source_slice(
            snapshot_id=snapshot_id,
            relative_path="pkg/utils.py",
            start_line=2,
            end_line=3,
            context_lines=100,  # Clamped to 50 max, and clamped by file length (3 lines total)
        )

        assert slice_result.slice_start_line == 1
        assert slice_result.slice_end_line == 3
        assert len(slice_result.lines) == 3
        assert not slice_result.lines[0].is_target  # line 1 is comment
        assert slice_result.lines[1].is_target  # line 2
        assert slice_result.lines[2].is_target  # line 3

    def test_get_source_slice_nonexistent_snapshot_raises(self, temp_store):
        with pytest.raises(SourceNotFoundError, match="not found"):
            temp_store.get_source_slice(
                snapshot_id="nonexistent-snap",
                relative_path="service.py",
                start_line=1,
                end_line=5,
            )

    def test_get_source_slice_nonexistent_file_raises(self, temp_store, sample_repo):
        snapshot_id = "snap-missing-file"
        manifest = _make_manifest(sample_repo, snapshot_id)
        temp_store.stage_snapshot(snapshot_id, sample_repo, manifest)
        temp_store.commit_snapshot(snapshot_id)

        with pytest.raises(SourceNotFoundError, match="File missing.py not found"):
            temp_store.get_source_slice(
                snapshot_id=snapshot_id,
                relative_path="missing.py",
                start_line=1,
                end_line=5,
            )


class TestSourceStoreSecurity:
    def test_path_traversal_on_slice_rejected(self, temp_store, sample_repo):
        snapshot_id = "snap-sec"
        manifest = _make_manifest(sample_repo, snapshot_id)
        temp_store.stage_snapshot(snapshot_id, sample_repo, manifest)
        temp_store.commit_snapshot(snapshot_id)

        with pytest.raises(SourcePathSecurityError, match="Path traversal"):
            temp_store.get_source_slice(
                snapshot_id=snapshot_id,
                relative_path="../../etc/passwd",
                start_line=1,
                end_line=2,
            )

    def test_symlink_in_source_root_rejected(self, temp_store, tmp_path):
        repo_dir = tmp_path / "symlink_repo"
        repo_dir.mkdir(parents=True, exist_ok=True)
        real_file = repo_dir / "real.py"
        real_file.write_text("x = 1\n", encoding="utf-8")

        # Create symlink
        symlink_file = repo_dir / "link.py"
        try:
            symlink_file.symlink_to(real_file)
        except OSError:
            pytest.skip("Symlink creation not supported in current environment")

        manifest = SnapshotManifest(
            snapshot_id="snap-sym",
            repository_name="symlink_repo",
            source_type="directory",
            created_at=datetime.now(timezone.utc),
            content_hash="mock_sym_hash",
            total_files_scanned=1,
            indexed_files_count=1,
            skipped_files_count=0,
            total_bytes_scanned=10,
            files=(
                FileEntry(
                    relative_path="link.py",
                    size_bytes=10,
                    sha256_hash="mock",
                    classification=FileClassification.SOURCE_CODE,
                    status=FileStatus.INDEXED,
                ),
            ),
        )

        with pytest.raises(SourcePathSecurityError, match="Symlinks are strictly prohibited"):
            temp_store.stage_snapshot("snap-sym", repo_dir, manifest)

    def test_tamper_detection_raises_integrity_error(self, temp_store, sample_repo):
        snapshot_id = "snap-tamper"
        manifest = _make_manifest(sample_repo, snapshot_id)
        temp_store.stage_snapshot(snapshot_id, sample_repo, manifest)
        temp_store.commit_snapshot(snapshot_id)

        # Tamper with the committed source file on disk
        stored_file = temp_store.get_snapshot_dir(snapshot_id) / "src" / "service.py"
        stored_file.write_text("# MALICIOUS MODIFICATION\n", encoding="utf-8")

        with pytest.raises(SourceIntegrityError, match="Integrity check failed"):
            temp_store.get_source_slice(
                snapshot_id=snapshot_id,
                relative_path="service.py",
                start_line=1,
                end_line=2,
            )


class TestSourceStoreLimitsAndReconciliation:
    def test_get_source_slice_truncation_max_lines(self, temp_store, sample_repo):
        snapshot_id = "snap-trunc-lines"
        manifest = _make_manifest(sample_repo, snapshot_id)
        temp_store.stage_snapshot(snapshot_id, sample_repo, manifest)
        temp_store.commit_snapshot(snapshot_id)

        # service.py has 11 lines; target is WorkerService lines 3-8 (6 lines); limit to max_lines=4
        slice_result = temp_store.get_source_slice(
            snapshot_id=snapshot_id,
            relative_path="service.py",
            start_line=3,
            end_line=8,
            context_lines=0,
            max_lines=4,
        )

        assert slice_result.is_truncated is True
        assert slice_result.truncation_reason == "max_lines_exceeded"
        assert slice_result.target_truncated is True
        assert len(slice_result.lines) == 4
        assert slice_result.slice_start_line == 3
        assert slice_result.slice_end_line == 6
        assert slice_result.target_start_line == 3
        assert slice_result.target_end_line == 8

    def test_get_source_slice_truncation_max_bytes(self, temp_store, sample_repo):
        snapshot_id = "snap-trunc-bytes"
        manifest = _make_manifest(sample_repo, snapshot_id)
        temp_store.stage_snapshot(snapshot_id, sample_repo, manifest)
        temp_store.commit_snapshot(snapshot_id)

        # Force tight max_bytes limit
        slice_result = temp_store.get_source_slice(
            snapshot_id=snapshot_id,
            relative_path="service.py",
            start_line=1,
            end_line=11,
            max_bytes=100,  # Clamped to minimum 1024 bytes internally
        )

        assert slice_result is not None
        assert slice_result.file_path == "service.py"

    def test_startup_reconciliation_cleans_abandoned_staging(self, temp_store):
        staging_dir = temp_store.storage_root / ".staging_snap_abandoned"
        staging_dir.mkdir(parents=True, exist_ok=True)
        (staging_dir / "leftover.txt").write_text("abandoned", encoding="utf-8")

        result = temp_store.reconcile_on_startup()
        assert not staging_dir.exists()
        assert result["cleaned_staging_count"] == 1

    def test_startup_reconciliation_removes_orphaned_failed_snapshots(self, temp_store):
        failed_dir = temp_store.storage_root / "snap_failed_123"
        failed_dir.mkdir(parents=True, exist_ok=True)
        (failed_dir / "manifest.json").write_text("{}", encoding="utf-8")

        mock_reader = MagicMock()
        mock_snap = MagicMock()
        mock_snap.status = SnapshotStatus.FAILED
        mock_reader.get_snapshot.return_value = mock_snap

        result = temp_store.reconcile_on_startup(reader=mock_reader)
        assert not failed_dir.exists()
        assert result["cleaned_orphaned_dirs_count"] == 1

    def test_startup_reconciliation_marks_missing_source_as_failed(self, temp_store):
        mock_reader = MagicMock()
        mock_writer = MagicMock()

        mock_repo = RepositoryInfo(
            repository_id="repo:test",
            name="test",
            created_at="2026-11-09T10:00:00Z",
            snapshot_count=1,
        )
        mock_reader.list_repositories.return_value = [mock_repo]

        mock_snap = GraphSnapshotInfo(
            snapshot_id="snap_phantom",
            repository_id="repo:test",
            repository_name="test",
            content_hash="hash",
            status=SnapshotStatus.COMPLETED,
            created_at="2026-11-09T10:00:00Z",
            node_count=10,
            relationship_count=5,
        )
        mock_reader.list_snapshots.return_value = [mock_snap]

        # snap_phantom does not exist on disk
        result = temp_store.reconcile_on_startup(reader=mock_reader, writer=mock_writer)
        assert result["marked_failed_snapshots_count"] == 1
        mock_writer.fail_snapshot.assert_called_once()
        call_args = mock_writer.fail_snapshot.call_args[1]
        assert call_args["snapshot_id"] == "snap_phantom"
        assert "missing" in call_args["error_message"].lower()
