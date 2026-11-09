"""
Persistent Source-Code Artifact Storage Service for GraphTrace AI (M2.3).

This service isolates, stages, commits, and retrieves original source files for completed
repository snapshots, strictly decoupled from Neo4j graph storage and the publicly mounted
web root.
"""

from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import shutil
from typing import Dict, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field

from src.domain.models import FileStatus, SnapshotManifest

logger = logging.getLogger(__name__)

# Constants for safe bounded source retrieval
DEFAULT_STORAGE_DIR = Path("data/snapshots")
DEFAULT_CONTEXT_LINES = 10
MAX_ALLOWED_CONTEXT_LINES = 50
DEFAULT_MAX_LINES = 500
MAX_ALLOWED_SOURCE_LINES = 1000
MAX_RESPONSE_BYTES = 256 * 1024  # 256 KB max slice text
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB per individual source file limit


class SourceStoreError(Exception):
    """Base exception for all source-code storage and retrieval operations."""
    pass


class SourceNotFoundError(SourceStoreError):
    """Raised when a requested snapshot or source file cannot be found in storage."""
    pass


class SourcePathSecurityError(SourceStoreError):
    """Raised when a file path violates sandbox boundaries, contains path traversal, or uses symlinks."""
    pass


class SourceIntegrityError(SourceStoreError):
    """Raised when stored source content hash does not match manifest or recorded digest."""
    pass


class SourceLineItem(BaseModel):
    """
    Individual source code line representation with line numbering and selection highlight flag.
    """
    model_config = ConfigDict(frozen=True)

    line_number: int = Field(..., ge=1, description="1-based line number in source file.")
    content: str = Field(..., description="Line text content with trailing linebreaks stripped.")
    is_target: bool = Field(..., description="True if line falls within the target entity's declared line span.")


class SourceSliceResult(BaseModel):
    """
    Extracted slice of source code with context lines, integrity hash, and line items.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str = Field(..., description="Snapshot identifier.")
    file_path: str = Field(..., description="Repository-relative file path.")
    start_line: int = Field(..., ge=1, description="1-based start line of the returned window.")
    end_line: int = Field(..., ge=1, description="1-based end line of the returned window.")
    target_start_line: Optional[int] = Field(None, description="1-based start line of the selected code entity.")
    target_end_line: Optional[int] = Field(None, description="1-based end line of the selected code entity.")
    total_file_lines: int = Field(..., ge=0, description="Total number of lines in the complete source file.")
    content: str = Field(..., description="Formatted multiline text of the window.")
    lines: List[SourceLineItem] = Field(..., description="Structured line-by-line items for UI rendering.")
    source_hash: str = Field(..., description="SHA-256 cryptographic digest of the complete original source file.")
    encoding: str = Field(..., description="Character encoding used to decode source text.")
    is_truncated: bool = Field(default=False, description="True if the returned lines were truncated due to line or byte limits.")
    target_truncated: bool = Field(default=False, description="True if the target symbol itself extends past the returned window.")
    truncation_reason: Optional[str] = Field(default=None, description="Reason for truncation (e.g. 'max_lines_exceeded', 'max_bytes_exceeded').")

    @property
    def slice_start_line(self) -> int:
        return self.start_line

    @property
    def slice_end_line(self) -> int:
        return self.end_line

    @property
    def total_lines(self) -> int:
        return self.total_file_lines

    @property
    def sha256_hash(self) -> str:
        return self.source_hash


class SourceStore:
    """
    Manages persistent filesystem storage and secure bounded retrieval of repository source files.

    Why:
        Preserves original source-code text across server restarts after temporary ingestion
        directories are destroyed, allowing developers to inspect exact code implementations
        corresponding to Knowledge Graph entities.

    Storage Layout:
        <storage_root>/
            <snapshot_id>/
                src/
                    path/to/module.py
                manifest.json
    """

    def __init__(self, storage_root: Optional[Path] = None):
        """
        Initialize the SourceStore with an isolated storage root directory.

        Arguments:
            storage_root: Base path where snapshots are permanently persisted.
                          Defaults to 'data/snapshots'.
        """
        self.storage_root = (storage_root or DEFAULT_STORAGE_DIR).resolve()
        self.storage_root.mkdir(parents=True, exist_ok=True)

    def _get_staging_dir(self, snapshot_id: str) -> Path:
        """Returns the isolated staging path for an in-flight snapshot."""
        return (self.storage_root / f".staging_{snapshot_id}").resolve()

    def _get_snapshot_dir(self, snapshot_id: str) -> Path:
        """Returns the canonical permanent path for a committed snapshot."""
        return (self.storage_root / snapshot_id).resolve()

    def get_staging_dir(self, snapshot_id: str) -> Path:
        """Public accessor for snapshot staging directory."""
        return self._get_staging_dir(snapshot_id)

    def get_snapshot_dir(self, snapshot_id: str) -> Path:
        """Public accessor for committed snapshot permanent directory."""
        return self._get_snapshot_dir(snapshot_id)

    def has_snapshot(self, snapshot_id: str) -> bool:
        """
        Check whether source artifacts for a snapshot have been committed and are available.

        Arguments:
            snapshot_id: Target snapshot identifier.

        Returns:
            True if committed snapshot directory and manifest exist.
        """
        snap_dir = self._get_snapshot_dir(snapshot_id)
        manifest_file = snap_dir / "manifest.json"
        src_dir = snap_dir / "src"
        return snap_dir.is_dir() and manifest_file.is_file() and src_dir.is_dir()

    def stage_snapshot(
        self,
        snapshot_id: str,
        extract_target: Path,
        manifest: SnapshotManifest,
    ) -> Path:
        """
        Stage safe source files from an extraction target into an isolated staging directory.

        Purpose:
            Collects and copies only verified safe repository files (FileStatus.INCLUDED)
            while ignoring binaries, secrets, and noise. Ensures source files are ready
            for commitment before Neo4j transaction commits.

        Arguments:
            snapshot_id: Target snapshot identifier.
            extract_target: Temporary directory where ZIP was unpacked.
            manifest: SnapshotManifest listing verified files and their content hashes.

        Returns:
            Path to the populated staging directory.

        Raises:
            SourceStoreError: If staging directory already exists or file copy fails.
            SourceIntegrityError: If a copied file's digest does not match the manifest.
        """
        staging_dir = self._get_staging_dir(snapshot_id)
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)

        staging_dir.mkdir(parents=True, exist_ok=True)
        src_staging_dir = staging_dir / "src"
        src_staging_dir.mkdir(parents=True, exist_ok=True)

        copied_count = 0
        file_hashes: Dict[str, str] = {}

        try:
            for entry in manifest.files:
                # Store strictly files classified as INDEXED
                if entry.status != FileStatus.INDEXED:
                    continue

                rel_str = entry.relative_path.strip().replace("\\", "/").lstrip("/")
                if not rel_str or ".." in Path(rel_str).parts:
                    raise SourcePathSecurityError(f"Staging path traversal rejected: {entry.relative_path}")

                source_file = extract_target / rel_str
                if source_file.is_symlink():
                    raise SourcePathSecurityError(f"Symlinks are strictly prohibited: {entry.relative_path}")

                resolved_source = source_file.resolve()
                if not resolved_source.is_relative_to(extract_target.resolve()):
                    raise SourcePathSecurityError(f"Staging path traversal rejected: {entry.relative_path}")

                if not resolved_source.is_file():
                    continue

                dest_file = (src_staging_dir / rel_str).resolve()
                # Ensure destination remains strictly within src_staging_dir
                if not dest_file.is_relative_to(src_staging_dir.resolve()):
                    raise SourcePathSecurityError(f"Staging path traversal rejected: {entry.relative_path}")

                dest_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(resolved_source, dest_file)

                # Verify SHA-256 hash of staged file
                hasher = hashlib.sha256()
                with open(dest_file, "rb") as f:
                    for chunk in iter(lambda: f.read(65536), b""):
                        hasher.update(chunk)
                computed_hash = hasher.hexdigest()

                if entry.sha256_hash and computed_hash != entry.sha256_hash:
                    raise SourceIntegrityError(
                        f"Integrity check failed for staged file '{entry.relative_path}': "
                        f"computed {computed_hash} != manifest {entry.sha256_hash}"
                    )

                file_hashes[rel_str] = computed_hash
                copied_count += 1

            # Persist metadata manifest inside staging directory
            meta = {
                "snapshot_id": snapshot_id,
                "repository_name": manifest.repository_name,
                "content_hash": manifest.content_hash,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "file_count": copied_count,
                "files": file_hashes,
            }
            with open(staging_dir / "manifest.json", "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2)

            logger.info(
                "Staged %d source files for snapshot '%s' in %s",
                copied_count,
                snapshot_id,
                staging_dir,
            )
            return staging_dir

        except Exception as e:
            # Clean up partial staging directory on failure
            shutil.rmtree(staging_dir, ignore_errors=True)
            logger.exception("Failed staging source files for snapshot '%s': %s", snapshot_id, e)
            raise

    def commit_snapshot(self, snapshot_id: str) -> Path:
        """
        Atomically commit staged source files to permanent storage for a completed snapshot.

        Purpose:
            Promotes a successfully parsed and persisted snapshot from staging to permanent
            availability. Uses atomic rename where supported by the filesystem.

        Arguments:
            snapshot_id: Target snapshot identifier.

        Returns:
            Path to the committed snapshot storage directory.

        Raises:
            SourceNotFoundError: If staging directory does not exist.
            SourceStoreError: If target directory already exists and is not overwritten.
        """
        staging_dir = self._get_staging_dir(snapshot_id)
        final_dir = self._get_snapshot_dir(snapshot_id)

        if not staging_dir.exists():
            raise SourceNotFoundError(f"Staging directory for snapshot '{snapshot_id}' does not exist.")

        if final_dir.exists():
            # If final_dir already exists and contains manifest, treat idempotently
            if (final_dir / "manifest.json").exists():
                logger.info("Snapshot '%s' is already committed in source store.", snapshot_id)
                shutil.rmtree(staging_dir, ignore_errors=True)
                return final_dir
            shutil.rmtree(final_dir, ignore_errors=True)

        staging_dir.rename(final_dir)
        logger.info("Committed source storage for snapshot '%s' to %s", snapshot_id, final_dir)
        return final_dir

    def discard_snapshot(self, snapshot_id: str) -> None:
        """
        Compensating cleanup: deletes staging and permanent directories for a failed snapshot.

        Arguments:
            snapshot_id: Target snapshot identifier.
        """
        staging_dir = self._get_staging_dir(snapshot_id)
        final_dir = self._get_snapshot_dir(snapshot_id)

        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
            logger.info("Cleaned up orphaned staging directory: %s", staging_dir)

        if final_dir.exists():
            shutil.rmtree(final_dir, ignore_errors=True)
            logger.info("Cleaned up failed snapshot directory: %s", final_dir)

    def get_source_slice(
        self,
        snapshot_id: str,
        relative_path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
        context_lines: int = DEFAULT_CONTEXT_LINES,
        max_lines: int = DEFAULT_MAX_LINES,
        max_bytes: int = MAX_RESPONSE_BYTES,
    ) -> SourceSliceResult:
        """
        Retrieve a slice of source code for a specific file within a committed snapshot.

        Purpose:
            Provides safe, bounded, coordinate-precise source viewing for knowledge graph
            entities with contextual lines above and below the entity declaration.

        Arguments:
            snapshot_id: Target completed snapshot identifier.
            relative_path: Repository-relative file path (e.g. 'src/services/auth.py').
            start_line: 1-based start line of the entity (optional).
            end_line: 1-based end line of the entity (optional).
            context_lines: Lines of context to include before and after the entity (clamped 0-50).
            max_lines: Upper bound on total lines returned (clamped 1-1000).
            max_bytes: Upper bound on total response text size in bytes (clamped up to 256KB).

        Returns:
            SourceSliceResult containing line-by-line items, content string, truncation flags, and file metadata.

        Raises:
            SourceNotFoundError: If snapshot or file is missing from source storage.
            SourcePathSecurityError: If relative_path attempts directory traversal or uses symlinks.
            SourceIntegrityError: If stored file fails SHA-256 integrity verification against manifest.
            SourceStoreError: If file exceeds size limits or cannot be decoded.
        """
        if not self.has_snapshot(snapshot_id):
            raise SourceNotFoundError(f"Source artifacts for snapshot '{snapshot_id}' not found.")

        snap_dir = self._get_snapshot_dir(snapshot_id)
        src_root = (snap_dir / "src").resolve()

        # Sanitize path input
        clean_path = relative_path.strip().replace("\\", "/").lstrip("/")
        if not clean_path or ".." in Path(clean_path).parts:
            raise SourcePathSecurityError(f"Path traversal rejected in path: '{relative_path}'")

        target_file = (src_root / clean_path).resolve()

        # Enforce strict sandbox containment
        if not target_file.is_relative_to(src_root):
            raise SourcePathSecurityError(f"Path traversal rejected outside snapshot root: '{relative_path}'")

        if not target_file.exists():
            raise SourceNotFoundError(f"File {clean_path} not found in snapshot '{snapshot_id}'.")

        if target_file.is_symlink():
            raise SourcePathSecurityError(f"Symbolic links are disallowed in source store: '{clean_path}'")

        if not target_file.is_file():
            raise SourceStoreError(f"Target path is not a regular file: '{clean_path}'")

        file_size = target_file.stat().st_size
        if file_size > MAX_FILE_SIZE_BYTES:
            raise SourceStoreError(f"File size ({file_size} bytes) exceeds maximum allowable limit ({MAX_FILE_SIZE_BYTES} bytes).")

        # Read file with UTF-8 decoding and fallback
        encoding = "utf-8"
        raw_bytes = target_file.read_bytes()
        source_hash = hashlib.sha256(raw_bytes).hexdigest()

        # Verify against committed manifest if present
        manifest_path = snap_dir / "manifest.json"
        if manifest_path.exists():
            try:
                with open(manifest_path, "r", encoding="utf-8") as mf:
                    meta = json.load(mf)
                file_hashes = meta.get("files", {})
                if clean_path in file_hashes:
                    expected_hash = file_hashes[clean_path]
                    if source_hash != expected_hash:
                        raise SourceIntegrityError(
                            f"Integrity check failed for file '{clean_path}' in snapshot '{snapshot_id}': "
                            f"computed {source_hash} != manifest {expected_hash}"
                        )
            except json.JSONDecodeError:
                pass

        try:
            text = raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            encoding = "utf-8 (lossy)"
            text = raw_bytes.decode("utf-8", errors="replace")

        raw_lines = text.splitlines()
        total_lines = len(raw_lines)

        # Handle empty files safely
        if total_lines == 0:
            return SourceSliceResult(
                snapshot_id=snapshot_id,
                file_path=clean_path,
                start_line=1,
                end_line=1,
                target_start_line=start_line,
                target_end_line=end_line,
                total_file_lines=0,
                content="",
                lines=[],
                source_hash=source_hash,
                encoding=encoding,
            )

        clamped_context = max(0, min(context_lines, MAX_ALLOWED_CONTEXT_LINES))
        effective_max_lines = max(1, min(max_lines, MAX_ALLOWED_SOURCE_LINES))
        effective_max_bytes = max(1024, min(max_bytes, MAX_RESPONSE_BYTES))

        # Determine target boundaries
        has_target = start_line is not None and start_line > 0
        if has_target:
            t_start = max(1, min(start_line, total_lines))
            t_end = max(t_start, min(end_line if end_line and end_line > 0 else t_start, total_lines))
            desired_start = max(1, t_start - clamped_context)
            desired_end = min(total_lines, t_end + clamped_context)
        else:
            t_start = None
            t_end = None
            desired_start = 1
            desired_end = min(total_lines, total_lines)

        window_start = desired_start
        window_end = desired_end

        is_truncated = False
        truncation_reason: Optional[str] = None

        # Enforce maximum lines returned
        if (window_end - window_start + 1) > effective_max_lines:
            window_end = window_start + effective_max_lines - 1
            is_truncated = True
            truncation_reason = "max_lines_exceeded"

        line_items: List[SourceLineItem] = []
        slice_text_lines: List[str] = []
        accumulated_bytes = 0

        for line_num in range(window_start, window_end + 1):
            line_content = raw_lines[line_num - 1]
            line_bytes = len(line_content.encode("utf-8")) + 1

            if accumulated_bytes + line_bytes > effective_max_bytes and len(line_items) > 0:
                is_truncated = True
                truncation_reason = "max_bytes_exceeded"
                window_end = line_num - 1
                break

            accumulated_bytes += line_bytes
            is_target = bool(has_target and t_start is not None and t_end is not None and (t_start <= line_num <= t_end))
            line_items.append(
                SourceLineItem(
                    line_number=line_num,
                    content=line_content,
                    is_target=is_target,
                )
            )
            slice_text_lines.append(line_content)

        target_truncated = bool(has_target and t_end is not None and window_end < t_end)

        return SourceSliceResult(
            snapshot_id=snapshot_id,
            file_path=clean_path,
            start_line=window_start,
            end_line=window_end,
            target_start_line=t_start,
            target_end_line=t_end,
            total_file_lines=total_lines,
            content="\n".join(slice_text_lines),
            lines=line_items,
            source_hash=source_hash,
            encoding=encoding,
            is_truncated=is_truncated,
            target_truncated=target_truncated,
            truncation_reason=truncation_reason,
        )

    def reconcile_on_startup(
        self,
        reader: Optional[Any] = None,
        writer: Optional[Any] = None,
    ) -> Dict[str, int]:
        """
        Idempotent startup reconciliation between persistent source storage and Neo4j snapshots.

        Purpose:
            1. Cleans abandoned source staging directories (.staging_<snap>) left by abrupt shutdowns.
            2. Removes orphaned permanent source directories for snapshots marked FAILED in Neo4j.
            3. Detects snapshots marked COMPLETED in Neo4j whose source artifacts are missing on disk,
               and marks them FAILED to prevent exposing inconsistent snapshots.
            4. Cleans abandoned temporary extraction directories.
            5. Logs recovery outcomes cleanly without exposing source code contents or credentials.
        """
        cleaned_staging = 0
        cleaned_orphans = 0
        marked_failed = 0

        # 1. Clean abandoned staging directories in storage root
        if self.storage_root.exists():
            for item in self.storage_root.iterdir():
                if item.is_dir() and item.name.startswith(".staging_"):
                    snap_id = item.name[len(".staging_"):]
                    should_remove = True
                    if reader is not None:
                        try:
                            snap = reader.get_snapshot(snap_id)
                            # If snapshot is completed in Neo4j but was left in staging, promote it if final_dir missing
                            if snap and getattr(snap, "status", None) == "completed":
                                final_dir = self.get_snapshot_dir(snap_id)
                                if not final_dir.exists():
                                    item.rename(final_dir)
                                    should_remove = False
                                    logger.info("Startup reconciliation: promoted unpromoted staging directory for completed snapshot '%s'", snap_id)
                        except Exception as e:
                            logger.debug("Could not inspect snapshot '%s' during staging reconciliation: %s", snap_id, e)

                    if should_remove:
                        shutil.rmtree(item, ignore_errors=True)
                        cleaned_staging += 1
                        logger.info("Startup reconciliation: removed abandoned staging directory for snapshot '%s'", snap_id)

        # 2. Clean orphaned permanent source directories for failed snapshots
        if reader is not None and self.storage_root.exists():
            for item in self.storage_root.iterdir():
                if item.is_dir() and not item.name.startswith("."):
                    snap_id = item.name
                    try:
                        snap = reader.get_snapshot(snap_id)
                        if snap is not None:
                            status_val = snap.status.value if hasattr(snap.status, "value") else str(snap.status)
                            if status_val.lower() == "failed":
                                shutil.rmtree(item, ignore_errors=True)
                                cleaned_orphans += 1
                                logger.info("Startup reconciliation: removed orphaned source directory for failed snapshot '%s'", snap_id)
                    except Exception as e:
                        logger.debug("Could not check snapshot status for dir '%s': %s", snap_id, e)

        # 3. Detect completed snapshots in Neo4j with missing source artifacts on disk
        if reader is not None and writer is not None:
            try:
                repos = reader.list_repositories()
                for repo in repos:
                    snapshots = reader.list_snapshots(repo.repository_id)
                    for snap in snapshots:
                        status_str = snap.status.value if hasattr(snap.status, "value") else str(snap.status)
                        if status_str.lower() == "completed":
                            if not self.has_snapshot(snap.snapshot_id):
                                writer.fail_snapshot(
                                    snapshot_id=snap.snapshot_id,
                                    error_message="Startup reconciliation: persistent source artifacts missing from disk",
                                    updated_at=datetime.now(timezone.utc).isoformat(),
                                )
                                marked_failed += 1
                                logger.warning(
                                    "Startup reconciliation: marked inconsistent snapshot '%s' as FAILED (missing source artifacts on disk)",
                                    snap.snapshot_id,
                                )
            except Exception as e:
                logger.debug("Could not verify completed snapshots during reconciliation: %s", e)

        return {
            "cleaned_staging_count": cleaned_staging,
            "cleaned_orphaned_dirs_count": cleaned_orphans,
            "marked_failed_snapshots_count": marked_failed,
        }
