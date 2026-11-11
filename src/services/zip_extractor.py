"""
Secure ZIP archive extraction service with resource limits and decompression bomb defense.

This service streams file decompression while verifying path boundaries,
total file counts, compression ratios, and byte limits.
Separates raw archive entry safety limits from accepted project file budgets.
"""

import os
import shutil
import stat
import struct
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from src.domain.models import IngestionConfig
from src.infrastructure.security import PathSanitizer, PathSecurityError


class ZipExtractionError(RuntimeError):
    """
    Raised when ZIP extraction violates security or resource thresholds.

    Contains structured diagnostic attributes to provide actionable upload feedback
    without exposing internal server paths.
    """

    def __init__(
        self,
        message: str,
        raw_entry_count: Optional[int] = None,
        accepted_file_count: Optional[int] = None,
        max_archive_entries: Optional[int] = None,
        max_accepted_files: Optional[int] = None,
        ignored_by_reason: Optional[Dict[str, int]] = None,
        recommendation: Optional[str] = None,
    ):
        super().__init__(message)
        self.message = message
        self.raw_entry_count = raw_entry_count
        self.accepted_file_count = accepted_file_count
        self.max_archive_entries = max_archive_entries
        self.max_accepted_files = max_accepted_files
        self.ignored_by_reason = ignored_by_reason or {}
        self.recommendation = recommendation

    def to_dict(self) -> Dict[str, Any]:
        """Convert error metadata into an API-safe dictionary."""
        return {
            "error": "ZipExtractionError",
            "detail": self.message,
            "raw_entry_count": self.raw_entry_count,
            "accepted_file_count": self.accepted_file_count,
            "max_archive_entries": self.max_archive_entries,
            "max_accepted_files": self.max_accepted_files,
            "ignored_by_reason": self.ignored_by_reason,
            "recommendation": self.recommendation,
        }


def is_ignored_archive_member(
    filename: str,
    ignored_directories: Tuple[str, ...],
    ignored_file_names: Tuple[str, ...],
) -> Tuple[bool, Optional[str]]:
    """
    Determine whether an archive entry belongs to an ignored directory or noise file pattern.

    Args:
        filename: Relative archive member path inside the ZIP.
        ignored_directories: Tuple of directory names to exclude.
        ignored_file_names: Tuple of exact file basenames to exclude.

    Returns:
        Tuple of (is_ignored, reason_description).
    """
    clean_path = filename.replace("\\", "/").strip("/")
    parts = [p for p in clean_path.split("/") if p]
    if not parts:
        return False, None

    ignored_dirs_set = {d.strip("/").lower() for d in ignored_directories}

    # Check all path segments for ignored directories (handles top-level or deeply nested)
    for part in parts:
        if part.lower() in ignored_dirs_set:
            return True, f"ignored directory '{part}'"

    # Check file basename against ignored file names
    basename = parts[-1]
    ignored_files_set = {f.lower() for f in ignored_file_names}
    if basename.lower() in ignored_files_set:
        return True, f"ignored file '{basename}'"

    return False, None


class SecureZipExtractor:
    """
    Safely extracts ZIP archives onto local filesystem under strict resource constraints.

    What:
        Inspects headers, streams chunks to disk, enforces separate raw entry and accepted file limits,
        skips ignored directory trees during extraction, neutralizes path traversal,
        and rejects duplicate archive entries.
    Why:
        Guarantees that untrusted or student-uploaded ZIP archives cannot exhaust
        host disk/memory, overwrite files silently, or compromise file safety.
    """

    def __init__(self, config: IngestionConfig):
        """
        Initializes extractor with specified security configuration.

        Args:
            config (IngestionConfig): Configuration containing threshold limits.
        """
        self.config = config
        self.last_extraction_stats: Dict[str, Any] = {}

    def extract(self, zip_path: Path, destination_dir: Path) -> List[Path]:
        """
        Extracts all valid entries from a ZIP archive to a destination directory.

        Ignored directories and noise files are skipped during extraction and do NOT
        consume the accepted-file budget or disk space.

        Args:
            zip_path (Path): Path to the source .zip file on disk.
            destination_dir (Path): Target directory to extract files into.

        Returns:
            List[Path]: List of absolute paths of successfully extracted files.

        Side Effects:
            Creates directories and writes extracted files to destination_dir.
            Removes destination_dir if extraction fails mid-way to prevent orphan state.

        Raises:
            ZipExtractionError: If limits are violated, duplicates exist, or archive is corrupt.
            PathSecurityError: If path traversal or symbolic link entries are attempted.
        """
        if not zip_path.exists() or not zip_path.is_file():
            raise ZipExtractionError(f"ZIP file does not exist: {zip_path}")

        archive_size = zip_path.stat().st_size
        if archive_size > self.config.max_archive_size_bytes:
            raise ZipExtractionError(
                f"ZIP archive size ({archive_size} bytes) exceeds limit of {self.config.max_archive_size_bytes} bytes."
            )

        # Preflight central directory check before ZipFile allocates memory for entry objects
        self._preflight_check_central_directory(zip_path, archive_size)

        destination_dir.mkdir(parents=True, exist_ok=True)
        extracted_paths: List[Path] = []
        seen_normalized_destinations: Set[Path] = set()
        seen_raw_names: Set[str] = set()
        ignored_by_reason: Dict[str, int] = {}
        accepted_files_count = 0
        total_extracted_bytes = 0

        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                infolist = zf.infolist()
                raw_entry_count = len(infolist)

                # 1. Enforce raw archive entry safety limit (defends against millions of dummy entries/zip bombs)
                if raw_entry_count > self.config.max_archive_entries:
                    raise ZipExtractionError(
                        f"ZIP archive contains {raw_entry_count} entries, exceeding safety limit of {self.config.max_archive_entries}.",
                        raw_entry_count=raw_entry_count,
                        max_archive_entries=self.config.max_archive_entries,
                        max_accepted_files=self.config.max_accepted_files,
                        recommendation="Archive contains too many entries. Remove deep or generated directory trees before archiving.",
                    )

                for member in infolist:
                    # 2. Reject duplicate raw entries in the ZIP header
                    if member.filename in seen_raw_names:
                        raise ZipExtractionError(
                            f"Duplicate archive entry detected: '{member.filename}'",
                            raw_entry_count=raw_entry_count,
                            max_archive_entries=self.config.max_archive_entries,
                            max_accepted_files=self.config.max_accepted_files,
                        )
                    seen_raw_names.add(member.filename)

                    # 3. Reject symbolic links in ZIP entries (POSIX mode check)
                    mode = member.external_attr >> 16
                    if stat.S_ISLNK(mode):
                        raise PathSecurityError(
                            f"Symbolic link archive entry rejected: '{member.filename}'"
                        )

                    # 4. Skip directory entries
                    if member.is_dir() or member.filename.endswith("/"):
                        continue

                    # 5. Check if entry belongs to an ignored directory or noise file
                    is_ignored, reason = is_ignored_archive_member(
                        member.filename,
                        self.config.ignored_directories,
                        self.config.ignored_file_names,
                    )
                    if is_ignored:
                        reason_key = reason or "ignored noise"
                        ignored_by_reason[reason_key] = ignored_by_reason.get(reason_key, 0) + 1
                        # Skip decompression and extraction: ignored entries do NOT consume accepted file budget
                        continue

                    # 6. Enforce accepted project file budget
                    accepted_files_count += 1
                    if accepted_files_count > self.config.max_accepted_files:
                        ignored_total = sum(ignored_by_reason.values())
                        ignored_breakdown = ", ".join(f"{k}: {v}" for k, v in sorted(ignored_by_reason.items()))
                        raise ZipExtractionError(
                            f"ZIP contains {accepted_files_count} files, exceeding limit of {self.config.max_accepted_files}.",
                            raw_entry_count=raw_entry_count,
                            accepted_file_count=accepted_files_count,
                            max_archive_entries=self.config.max_archive_entries,
                            max_accepted_files=self.config.max_accepted_files,
                            ignored_by_reason=dict(ignored_by_reason),
                            recommendation="Exclude generated or dependency directories (e.g. node_modules, .git, .venv, target, build, dist) before archiving.",
                        )

                    # 7. Zip bomb protection: check compression ratio on member
                    if member.compress_size > 0:
                        ratio = member.file_size / member.compress_size
                        if ratio > self.config.max_compression_ratio and member.file_size > 1024 * 1024:
                            raise ZipExtractionError(
                                f"High compression ratio ({ratio:.1f}:1) detected on '{member.filename}'. Potential zip-bomb."
                            )

                    # 8. Preliminary header file size check
                    if member.file_size > self.config.max_single_file_size_bytes:
                        raise ZipExtractionError(
                            f"File '{member.filename}' ({member.file_size} bytes) exceeds single-file limit ({self.config.max_single_file_size_bytes} bytes)."
                        )

                    # 9. Secure destination path calculation & collision prevention
                    dest_file_path = PathSanitizer.sanitize_zip_path(member.filename, destination_dir)

                    if dest_file_path in seen_normalized_destinations:
                        raise ZipExtractionError(
                            f"Path collision detected: multiple entries resolve to '{dest_file_path.relative_to(destination_dir)}'"
                        )
                    seen_normalized_destinations.add(dest_file_path)

                    dest_file_path.parent.mkdir(parents=True, exist_ok=True)

                    # 10. Stream file contents with active byte counting (guards against spoofed headers)
                    file_bytes_written = 0
                    with zf.open(member, "r") as source, open(dest_file_path, "wb") as target:
                        while True:
                            chunk = source.read(self.config.stream_chunk_size)
                            if not chunk:
                                break
                            target.write(chunk)
                            file_bytes_written += len(chunk)
                            total_extracted_bytes += len(chunk)

                            # Guard against spoofed individual file size during decompression
                            if file_bytes_written > self.config.max_single_file_size_bytes:
                                raise ZipExtractionError(
                                    f"Extracted bytes for '{member.filename}' ({file_bytes_written} bytes) exceeded single-file limit ({self.config.max_single_file_size_bytes} bytes)."
                                )

                            # Guard against cumulative extracted size limit
                            if total_extracted_bytes > self.config.max_extracted_size_bytes:
                                raise ZipExtractionError(
                                    f"Total extracted size exceeded maximum limit of {self.config.max_extracted_size_bytes} bytes."
                                )

                    extracted_paths.append(dest_file_path)

        except (zipfile.BadZipFile, OSError) as err:
            if destination_dir.exists():
                shutil.rmtree(destination_dir, ignore_errors=True)
            raise ZipExtractionError(f"Failed to extract archive: {err}") from err
        except (ZipExtractionError, PathSecurityError):
            if destination_dir.exists():
                shutil.rmtree(destination_dir, ignore_errors=True)
            raise

        self.last_extraction_stats = {
            "raw_entry_count": raw_entry_count,
            "accepted_file_count": accepted_files_count,
            "ignored_by_reason": ignored_by_reason,
            "total_extracted_bytes": total_extracted_bytes,
        }

        return extracted_paths

    def _preflight_check_central_directory(self, zip_path: Path, archive_size: int) -> None:
        """
        Fast bounded preflight check on ZIP central directory to defend against entry-count zip bombs.

        Inspects the End of Central Directory (EOCD) record (including ZIP64 EOCD if present)
        and validates that entry counts and central directory byte bounds do not exceed
        configured safety limits BEFORE zipfile.ZipFile parses the entire table of contents.
        This prevents massive heap allocations of ZipInfo objects from archives with millions of entries.

        Raises:
            ZipExtractionError: If entry count limits are exceeded or central directory is corrupt.
        """
        try:
            with open(zip_path, "rb") as fp:
                endrec = zipfile._EndRecData(fp)
                if not endrec:
                    raise ZipExtractionError("File is not a valid ZIP archive (missing End of Central Directory record).")

                declared_entries = endrec[zipfile._ECD_ENTRIES_TOTAL]
                cd_size = endrec[zipfile._ECD_SIZE]
                raw_cd_offset = endrec[zipfile._ECD_OFFSET]

                # Account for prepended / concatenated data (e.g. self-extracting SFX stub or binary prefix)
                if hasattr(zipfile, "_handle_prepended_data"):
                    _, concat = zipfile._handle_prepended_data(endrec)
                else:
                    concat = endrec[zipfile._ECD_LOCATION] - cd_size - raw_cd_offset
                cd_offset = raw_cd_offset + concat

                # 1. Reject if declared entries in EOCD/ZIP64 header exceed max_archive_entries
                if declared_entries > self.config.max_archive_entries:
                    raise ZipExtractionError(
                        f"ZIP archive contains {declared_entries} entries, exceeding safety limit of {self.config.max_archive_entries}.",
                        raw_entry_count=declared_entries,
                        max_archive_entries=self.config.max_archive_entries,
                        max_accepted_files=self.config.max_accepted_files,
                        recommendation="Exclude generated or dependency directories (e.g. node_modules, .git, .venv, target, build, dist) before archiving."
                    )

                # 2. Validate central directory size bounds
                if cd_size > self.config.max_archive_size_bytes or cd_size > archive_size:
                    raise ZipExtractionError(
                        f"ZIP central directory size ({cd_size} bytes) exceeds safety limit ({self.config.max_archive_size_bytes} bytes)."
                    )

                if cd_offset < 0 or (cd_offset + cd_size) > archive_size:
                    raise ZipExtractionError("Corrupt ZIP archive: central directory offset or size out of file bounds.")

                # 3. Fast bounded jump through central directory headers to verify true entry count
                # without allocating ZipInfo objects or decoding file names into memory.
                fp.seek(cd_offset, 0)
                read_bytes = 0
                actual_entries = 0

                while read_bytes < cd_size:
                    header = fp.read(46)
                    if len(header) < 46:
                        raise ZipExtractionError("Truncated central directory in ZIP archive.")
                    read_bytes += 46

                    if header[:4] != b"PK\x01\x02":
                        raise ZipExtractionError("Corrupt central directory record signature.")

                    actual_entries += 1
                    if actual_entries > self.config.max_archive_entries:
                        raise ZipExtractionError(
                            f"ZIP archive contains at least {actual_entries} entries, exceeding safety limit of {self.config.max_archive_entries}.",
                            raw_entry_count=actual_entries,
                            max_archive_entries=self.config.max_archive_entries,
                            max_accepted_files=self.config.max_accepted_files,
                            recommendation="Exclude generated or dependency directories (e.g. node_modules, .git, .venv, target, build, dist) before archiving."
                        )

                    # Extract fn_len (offset 28), extra_len (offset 30), comment_len (offset 32)
                    fn_len, extra_len, comment_len = struct.unpack_from("<HHH", header, 28)
                    skip = fn_len + extra_len + comment_len
                    read_bytes += skip
                    if read_bytes > cd_size:
                        raise ZipExtractionError("Corrupt central directory entry lengths exceed total directory size.")
                    fp.seek(skip, 1)

        except ZipExtractionError:
            raise
        except (zipfile.BadZipFile, struct.error, OSError) as err:
            raise ZipExtractionError(f"Malformed or unreadable ZIP archive: {err}") from err
