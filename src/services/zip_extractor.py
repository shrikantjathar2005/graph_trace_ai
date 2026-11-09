"""
Secure ZIP archive extraction service with resource limits and decompression bomb defense.

This service streams file decompression while verifying path boundaries,
total file counts, compression ratios, and byte limits.
"""

import os
import shutil
import stat
import zipfile
from pathlib import Path
from typing import List, Set

from src.domain.models import IngestionConfig
from src.infrastructure.security import PathSanitizer, PathSecurityError


class ZipExtractionError(RuntimeError):
    """Raised when ZIP extraction violates security or resource thresholds."""
    pass


class SecureZipExtractor:
    """
    Safely extracts ZIP archives onto local filesystem under strict resource constraints.

    What:
        Inspects headers, streams chunks to disk, enforces size/count limits,
        neutralizes path traversal, and rejects duplicate archive entries.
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

    def extract(self, zip_path: Path, destination_dir: Path) -> List[Path]:
        """
        Extracts all valid entries from a ZIP archive to a destination directory.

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

        destination_dir.mkdir(parents=True, exist_ok=True)
        extracted_paths: List[Path] = []
        seen_normalized_destinations: Set[Path] = set()
        seen_raw_names: Set[str] = set()
        total_extracted_bytes = 0

        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                infolist = zf.infolist()

                if len(infolist) > self.config.max_file_count:
                    raise ZipExtractionError(
                        f"ZIP contains {len(infolist)} files, exceeding limit of {self.config.max_file_count}."
                    )

                for member in infolist:
                    # 1. Reject duplicate raw entries in the ZIP header
                    if member.filename in seen_raw_names:
                        raise ZipExtractionError(
                            f"Duplicate archive entry detected: '{member.filename}'"
                        )
                    seen_raw_names.add(member.filename)

                    # 2. Reject symbolic links in ZIP entries (POSIX mode check)
                    mode = member.external_attr >> 16
                    if stat.S_ISLNK(mode):
                        raise PathSecurityError(
                            f"Symbolic link archive entry rejected: '{member.filename}'"
                        )

                    # Skip directory entries
                    if member.is_dir():
                        continue

                    # 3. Zip bomb protection: check compression ratio on member
                    if member.compress_size > 0:
                        ratio = member.file_size / member.compress_size
                        if ratio > self.config.max_compression_ratio and member.file_size > 1024 * 1024:
                            raise ZipExtractionError(
                                f"High compression ratio ({ratio:.1f}:1) detected on '{member.filename}'. Potential zip-bomb."
                            )

                    # 4. Preliminary header file size check
                    if member.file_size > self.config.max_single_file_size_bytes:
                        raise ZipExtractionError(
                            f"File '{member.filename}' ({member.file_size} bytes) exceeds single-file limit ({self.config.max_single_file_size_bytes} bytes)."
                        )

                    # 5. Secure destination path calculation & collision prevention
                    dest_file_path = PathSanitizer.sanitize_zip_path(member.filename, destination_dir)

                    if dest_file_path in seen_normalized_destinations:
                        raise ZipExtractionError(
                            f"Path collision detected: multiple entries resolve to '{dest_file_path.relative_to(destination_dir)}'"
                        )
                    seen_normalized_destinations.add(dest_file_path)

                    dest_file_path.parent.mkdir(parents=True, exist_ok=True)

                    # 6. Stream file contents with active byte counting (guards against spoofed headers)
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

        return extracted_paths
