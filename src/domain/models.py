"""
Domain models for repository ingestion and snapshot manifest.

This module defines the immutable value objects and data structures
used across the ingestion layer, adhering to Clean Architecture principles.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FileClassification(str, Enum):
    """
    Categorizes the semantic role of a file in the software repository.

    Why:
        Enables downstream parsers and Knowledge Graph engines to route
        files to appropriate extractors (e.g., Code vs SRS vs Test).
    """
    SOURCE_CODE = "source_code"
    TEST = "test"
    DOCUMENTATION = "documentation"
    CONFIGURATION = "configuration"
    BUILD_OR_CI = "build_or_ci"
    DATA = "data"
    UNKNOWN = "unknown"


class FileStatus(str, Enum):
    """
    Indicates whether a file was indexed or skipped during ingestion.

    Why:
        Maintains an auditable, explainable record of every file in the repository,
        fulfilling the academic requirement that exclusions must be justified.
    """
    INDEXED = "indexed"
    SKIPPED_NOISE = "skipped_noise"
    SKIPPED_BINARY = "skipped_binary"
    SKIPPED_SECRET = "skipped_secret"
    SKIPPED_SIZE_LIMIT = "skipped_size_limit"
    SKIPPED_UNSUPPORTED = "skipped_unsupported"
    SKIPPED_ERROR = "skipped_error"


class FileEntry(BaseModel):
    """
    Represents an individual file evaluated during repository ingestion.

    What:
        Stores path, size, cryptographic hash, classification, and status.
    Why:
        Provides provenance and exact fingerprinting for every file in a snapshot.
    """
    model_config = ConfigDict(frozen=True)

    relative_path: str = Field(..., description="Normalized relative POSIX path from repository root.")
    size_bytes: int = Field(..., ge=0, description="Size of file on disk in bytes.")
    sha256_hash: Optional[str] = Field(None, description="Hex digest of file contents (None if skipped prior to hashing).")
    classification: FileClassification = Field(default=FileClassification.UNKNOWN, description="Semantic classification of the file.")
    status: FileStatus = Field(..., description="Ingestion status of the file.")
    skip_reason: Optional[str] = Field(None, description="Human-readable explanation if the file was skipped.")
    line_count: Optional[int] = Field(None, ge=0, description="Total line count if file was text-readable.")


class IngestionConfig(BaseModel):
    """
    Configuration parameters and security limits for repository ingestion.

    What:
        Defines threshold limits for ZIP extraction, file sizes, and noise filters.
    Why:
        Protects the local development machine from denial-of-service (Zip bombs),
        excessive memory consumption, and credential leakage.
    """
    model_config = ConfigDict(frozen=True)

    # Security & resource bounds (in bytes)
    max_archive_size_bytes: int = Field(default=100 * 1024 * 1024, gt=0, description="Maximum ZIP archive size (100 MB).")
    max_extracted_size_bytes: int = Field(default=250 * 1024 * 1024, gt=0, description="Maximum total extracted size (250 MB).")
    max_single_file_size_bytes: int = Field(default=10 * 1024 * 1024, gt=0, description="Maximum individual file size (10 MB).")
    max_archive_entries: int = Field(default=100_000, gt=0, description="Maximum raw ZIP archive entries (including directories and ignored entries).")
    max_accepted_files: int = Field(default=5000, gt=0, description="Maximum total accepted project files permitted for extraction, parsing, and ingestion.")
    max_file_count: int = Field(default=5000, gt=0, description="Legacy alias for max_accepted_files.")
    max_compression_ratio: float = Field(default=100.0, gt=0.0, description="Maximum compression ratio before triggering zip-bomb guard.")
    stream_chunk_size: int = Field(default=64 * 1024, gt=0, description="Chunk size for streaming I/O operations (64 KB).")

    @model_validator(mode="before")
    @classmethod
    def _sync_file_count_limits(cls, data: Any) -> Any:
        if isinstance(data, dict):
            has_accepted = "max_accepted_files" in data and data["max_accepted_files"] is not None
            has_legacy = "max_file_count" in data and data["max_file_count"] is not None

            # Deterministic alias rule: canonical max_accepted_files is authoritative if both are supplied
            if has_accepted and has_legacy:
                data["max_file_count"] = data["max_accepted_files"]
            elif has_legacy and not has_accepted:
                data["max_accepted_files"] = data["max_file_count"]
            elif has_accepted and not has_legacy:
                data["max_file_count"] = data["max_accepted_files"]

            # If max_archive_entries is specified, ensure it is not less than accepted file budget
            acc = data.get("max_accepted_files")
            if acc is not None:
                if "max_archive_entries" not in data or data["max_archive_entries"] is None:
                    data["max_archive_entries"] = max(100_000, acc)
                elif data["max_archive_entries"] < acc:
                    raise ValueError(
                        f"max_archive_entries ({data['max_archive_entries']}) cannot be smaller than max_accepted_files ({acc})."
                    )
        return data

    # Noise directory exclusions - strictly immutable Tuple
    ignored_directories: Tuple[str, ...] = Field(
        default=(
            ".git", ".svn", ".hg", ".bzr",
            "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".coverage", "htmlcov",
            "node_modules", ".npm", ".yarn",
            ".venv", "venv", "env", "ENV", ".env",
            ".gradle", ".m2", "target",
            "build", "dist", "out",
            ".idea", ".vscode", ".tox",
            "caches", ".cache",
            "generated", ".generated", "bin", "obj", "binaries"
        ),
        description="Directory names to skip unconditionally."
    )

    # Noise file patterns - strictly immutable Tuple.
    # Note: Dependency lockfiles and project configs are preserved by default.
    ignored_file_names: Tuple[str, ...] = Field(
        default=(
            ".DS_Store", "Thumbs.db"
        ),
        description="Exact file basenames to ignore as noise."
    )


class SnapshotManifest(BaseModel):
    """
    Reproducible manifest summarizing an ingested repository snapshot.

    What:
        Contains full file listing, statistics, cryptographic hashes,
        and a deterministic content hash.
    Why:
        Serves as the foundation for Knowledge Graph versioning and academic verification.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str = Field(..., description="Unique snapshot identifier.")
    repository_name: str = Field(..., description="Human-readable name of the repository.")
    source_type: str = Field(..., description="Ingestion source: 'zip' or 'directory'.")
    created_at: datetime = Field(..., description="Timestamp when ingestion was completed.")
    content_hash: str = Field(..., description="Deterministic SHA-256 fingerprint of repository content (independent of timestamp and paths).")
    total_files_scanned: int = Field(..., ge=0, description="Total files encountered during scanning.")
    indexed_files_count: int = Field(..., ge=0, description="Number of files successfully indexed.")
    skipped_files_count: int = Field(..., ge=0, description="Number of files skipped due to noise, binary, or security rules.")
    total_bytes_scanned: int = Field(..., ge=0, description="Total size in bytes of all files scanned.")
    files: Tuple[FileEntry, ...] = Field(default_factory=tuple, description="Deterministically ordered tuple of file records.")
