"""
Repository ingestion service orchestrator.

This service traverses directories or unzips archives, filters out noise,
detects binary and secret contents, streams SHA-256 cryptographic hashes,
and generates a reproducible SnapshotManifest.
"""

import hashlib
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

from src.domain.models import (
    FileClassification,
    FileEntry,
    FileStatus,
    IngestionConfig,
    SnapshotManifest,
)
from src.infrastructure.security import BinaryDetector, SecretDetector
from src.services.zip_extractor import SecureZipExtractor


class IngestionService:
    """
    Coordinates repository ingestion and generates auditable snapshot manifests.

    Why:
        Serves as the gateway for Member 1 (Artifact Intelligence), translating
        raw repository files into structured, secure, and hashed file entries.
    """

    def __init__(self, config: Optional[IngestionConfig] = None):
        """
        Initializes the ingestion service.

        Args:
            config (Optional[IngestionConfig]): Custom thresholds or filters. Defaults to standard.
        """
        self.config = config or IngestionConfig()
        self.zip_extractor = SecureZipExtractor(self.config)

    def ingest_zip(
        self,
        zip_path: Path,
        repository_name: str,
        storage_base_dir: Path,
        snapshot_id: Optional[str] = None
    ) -> Tuple[SnapshotManifest, Path]:
        """
        Safely unpacks a repository ZIP and performs full manifest ingestion.

        Args:
            zip_path (Path): Path to the uploaded or local ZIP file.
            repository_name (str): Label for the repository.
            storage_base_dir (Path): Base directory on local disk to store snapshot.
            snapshot_id (Optional[str]): Unique ID. Auto-generated if omitted.

        Returns:
            Tuple[SnapshotManifest, Path]: Manifest and path to extracted root.

        Side Effects:
            Unpacks files to `storage_base_dir / snapshot_id`.

        Raises:
            ZipExtractionError: If archive limits or zip bombs are encountered.
        """
        snapshot_id = snapshot_id or f"snap_{uuid.uuid4().hex[:12]}"
        extract_target = (storage_base_dir / snapshot_id).resolve()

        # Extract archive securely
        self.zip_extractor.extract(zip_path, extract_target)

        # Ingest the extracted directory
        manifest = self.ingest_directory(
            root_dir=extract_target,
            repository_name=repository_name,
            source_type="zip",
            snapshot_id=snapshot_id
        )

        return manifest, extract_target

    def ingest_directory(
        self,
        root_dir: Path,
        repository_name: str,
        source_type: str = "directory",
        snapshot_id: Optional[str] = None
    ) -> SnapshotManifest:
        """
        Scans a local repository directory, applying filters, hashing, and classification.

        Args:
            root_dir (Path): Root directory of the repository to index.
            repository_name (str): Label for the repository.
            source_type (str): Source medium ('directory' or 'zip').
            snapshot_id (Optional[str]): Unique snapshot identifier.

        Returns:
            SnapshotManifest: Immutable manifest of indexed and excluded files.

        Side Effects:
            Reads file contents from disk using streaming I/O.
        """
        root_path = root_dir.resolve()
        snapshot_id = snapshot_id or f"snap_{uuid.uuid4().hex[:12]}"

        file_entries: list[FileEntry] = []
        total_files = 0
        total_bytes = 0
        indexed_count = 0
        skipped_count = 0

        # Walk repository files deterministically sorted
        for current_root, dirs, files in os.walk(root_path):
            # Prune ignored directory trees in-place to avoid descending into noise
            dirs[:] = sorted([d for d in dirs if d not in self.config.ignored_directories])

            for filename in sorted(files):
                total_files += 1
                full_path = Path(current_root) / filename
                rel_path = full_path.relative_to(root_path).as_posix()

                entry = self._evaluate_file(full_path, rel_path)
                file_entries.append(entry)
                total_bytes += entry.size_bytes

                if entry.status == FileStatus.INDEXED:
                    indexed_count += 1
                else:
                    skipped_count += 1

        return SnapshotManifest(
            snapshot_id=snapshot_id,
            repository_name=repository_name,
            source_type=source_type,
            created_at=datetime.now(timezone.utc),
            total_files_scanned=total_files,
            indexed_files_count=indexed_count,
            skipped_files_count=skipped_count,
            total_bytes_scanned=total_bytes,
            files=file_entries
        )

    def _evaluate_file(self, full_path: Path, rel_path: str) -> FileEntry:
        """
        Evaluates a single file against noise rules, secrets, binary signatures, and limits.

        Args:
            full_path (Path): Absolute path on disk.
            rel_path (str): Relative POSIX path from repository root.

        Returns:
            FileEntry: Domain model record with status and metadata.
        """
        # 1. Check ignored file names
        filename = full_path.name
        if filename in self.config.ignored_file_names:
            return FileEntry(
                relative_path=rel_path,
                size_bytes=self._safe_stat_size(full_path),
                status=FileStatus.SKIPPED_NOISE,
                skip_reason=f"Ignored noise filename: {filename}",
                classification=FileClassification.UNKNOWN
            )

        # 2. Check file size limits
        size_bytes = self._safe_stat_size(full_path)
        if size_bytes > self.config.max_single_file_size_bytes:
            return FileEntry(
                relative_path=rel_path,
                size_bytes=size_bytes,
                status=FileStatus.SKIPPED_SIZE_LIMIT,
                skip_reason=f"File size ({size_bytes} bytes) exceeds limit ({self.config.max_single_file_size_bytes} bytes)",
                classification=self._classify_file(rel_path)
            )

        # 3. Check for binary extensions and content
        is_bin, bin_reason = BinaryDetector.is_binary(full_path)
        if is_bin:
            return FileEntry(
                relative_path=rel_path,
                size_bytes=size_bytes,
                status=FileStatus.SKIPPED_BINARY,
                skip_reason=bin_reason,
                classification=FileClassification.DATA
            )

        # 4. Read initial preview for secret scanning and line counting
        sample_text, is_secret, secret_reason, line_count = self._inspect_text_and_secrets(full_path, Path(rel_path))
        if is_secret:
            return FileEntry(
                relative_path=rel_path,
                size_bytes=size_bytes,
                status=FileStatus.SKIPPED_SECRET,
                skip_reason=secret_reason,
                classification=FileClassification.CONFIGURATION
            )

        # 5. Compute streaming SHA-256
        sha256 = self._compute_sha256(full_path)
        classification = self._classify_file(rel_path)

        return FileEntry(
            relative_path=rel_path,
            size_bytes=size_bytes,
            sha256_hash=sha256,
            classification=classification,
            status=FileStatus.INDEXED,
            line_count=line_count
        )

    def _safe_stat_size(self, path: Path) -> int:
        """Safely gets file size in bytes without failing if deleted or broken symlink."""
        try:
            return path.stat().st_size
        except OSError:
            return 0

    def _compute_sha256(self, path: Path) -> str:
        """Computes SHA-256 hash using streaming chunks to minimize memory consumption."""
        hasher = hashlib.sha256()
        try:
            with open(path, "rb") as f:
                while chunk := f.read(self.config.stream_chunk_size):
                    hasher.update(chunk)
            return hasher.hexdigest()
        except OSError:
            return ""

    def _inspect_text_and_secrets(
        self,
        full_path: Path,
        rel_path: Path
    ) -> Tuple[Optional[str], bool, Optional[str], Optional[int]]:
        """
        Reads file text in a streaming manner, checking for secrets and counting lines.

        Returns:
            Tuple: (sample_text, is_secret, secret_reason, line_count)
        """
        # Quick check on filename/extension before opening
        is_secret, reason = SecretDetector.is_secret_file(rel_path, sample_text=None)
        if is_secret:
            return None, True, reason, None

        line_count = 0
        sample_chunks = []
        bytes_read_for_sample = 0
        max_sample_bytes = 16 * 1024  # 16 KB preview for secret regex matching

        try:
            with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line_count += 1
                    if bytes_read_for_sample < max_sample_bytes:
                        sample_chunks.append(line)
                        bytes_read_for_sample += len(line.encode("utf-8", errors="replace"))

            sample_text = "".join(sample_chunks)
            is_secret, reason = SecretDetector.is_secret_file(rel_path, sample_text=sample_text)
            return sample_text, is_secret, reason, line_count

        except OSError as err:
            return None, False, None, None

    @staticmethod
    def _classify_file(rel_path: str) -> FileClassification:
        """
        Categorizes file by semantic role based on path and extension.

        Args:
            rel_path (str): Relative POSIX path.

        Returns:
            FileClassification: Semantic category.
        """
        lower = rel_path.lower()
        parts = lower.split("/")
        filename = parts[-1]
        ext = os.path.splitext(filename)[1]

        # Test detection: paths with /tests/ or test_*.py or *_test.py
        if "test" in parts or "tests" in parts or filename.startswith("test_") or filename.endswith("_test.py"):
            return FileClassification.TEST

        # Documentation
        if ext in {".md", ".rst", ".txt", ".adoc"} or "docs" in parts or "documentation" in parts:
            return FileClassification.DOCUMENTATION

        # Source code
        if ext in {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".c", ".cpp", ".h", ".go", ".rs", ".rb", ".php"}:
            return FileClassification.SOURCE_CODE

        # Configuration
        if ext in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".xml"}:
            return FileClassification.CONFIGURATION

        # Build / CI
        if filename in {"dockerfile", "makefile", "gemfile"} or ".github" in parts:
            return FileClassification.BUILD_OR_CI

        return FileClassification.UNKNOWN
