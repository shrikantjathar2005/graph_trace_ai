"""
Security and sanitization utilities for repository ingestion.

This module provides binary detection, secret scanning, and path traversal
guards to protect the development host and maintain repository data hygiene.
"""

import os
import re
from pathlib import Path
from typing import Optional, Set, Tuple


class PathSecurityError(ValueError):
    """Raised when an archive entry attempts path traversal, absolute escape, or unsafe linking."""
    pass


class BinaryDetector:
    """
    Detects whether a file is binary rather than plain text.

    Why:
        Binary files cannot be parsed by AST extractors or indexed into
        text-based Knowledge Graph nodes. Skipping them prevents parsing crashes.
    """

    BINARY_EXTENSIONS: Set[str] = {
        ".pyc", ".pyo", ".pyd", ".so", ".dylib", ".dll", ".exe", ".bin",
        ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".bmp", ".webp",
        ".pdf", ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
        ".parquet", ".avro", ".feather", ".db", ".sqlite", ".sqlite3",
        ".wasm", ".class", ".jar", ".war", ".o", ".a"
    }

    @classmethod
    def is_binary(cls, path: Path, sample_bytes: Optional[bytes] = None) -> Tuple[bool, Optional[str]]:
        """
        Determines if a file is binary based on extension and initial bytes.

        What:
            Checks file extension, then inspects for null bytes in initial chunk.
        Why:
            Null-byte detection is the standard POSIX/Git heuristic for binary detection.

        Args:
            path (Path): Path to the target file.
            sample_bytes (Optional[bytes]): First 1024-4096 bytes of the file, if already read.

        Returns:
            Tuple[bool, Optional[str]]: (is_binary, reason_if_binary)

        Side Effects:
            Reads up to 1024 bytes from disk if sample_bytes is not supplied and file exists.

        Raises:
            None (handles I/O errors gracefully).
        """
        ext = path.suffix.lower()
        if ext in cls.BINARY_EXTENSIONS:
            return True, f"Binary file extension: {ext}"

        if sample_bytes is None and path.exists() and path.is_file():
            try:
                with open(path, "rb") as f:
                    sample_bytes = f.read(1024)
            except OSError as err:
                return True, f"Unable to read file for binary check: {err}"

        if sample_bytes and b"\x00" in sample_bytes:
            return True, "Contains null bytes (binary content detected)"

        return False, None


class SecretDetector:
    """
    Identifies credentials, private keys, and sensitive tokens in source code.

    Why:
        Prevents security leaks into knowledge graphs, logs, and LLM prompts.

    Limitations:
        - Detects common known patterns, high-entropy tokens, and standard key formats.
        - Does NOT detect encrypted credentials, custom obfuscated/split tokens,
          or secrets retrieved dynamically from external vaults.
    """

    SENSITIVE_FILENAMES: Set[str] = {
        ".env", ".env.local", ".env.production", ".env.development",
        "id_rsa", "id_dsa", "id_ed25519", "credentials.json", "service_account.json"
    }

    SENSITIVE_EXTENSIONS: Set[str] = {
        ".pem", ".key", ".p12", ".pfx", ".pkcs12", ".crt", ".der"
    }

    # Strict regex patterns for high-risk credentials
    SECRET_PATTERNS = [
        (re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----", re.IGNORECASE), "Private Key block"),
        (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS Access Key ID"),
        (re.compile(r"\bghp_[a-zA-Z0-9]{36}\b"), "GitHub Personal Access Token"),
        (re.compile(r"\bgho_[a-zA-Z0-9]{36}\b"), "GitHub OAuth Token"),
        (re.compile(r"\b(?:api[_-]?key|secret[_-]?key|auth[_-]?token)\s*[:=]\s*['\"][a-zA-Z0-9_\-]{20,}['\"]", re.IGNORECASE), "High-entropy API key assignment"),
        (re.compile(r"\bpassword\s*[:=]\s*['\"][^\s'\"]{8,}['\"]", re.IGNORECASE), "Hardcoded password assignment"),
    ]

    @classmethod
    def is_secret_file(cls, relative_path: Path, sample_text: Optional[str] = None) -> Tuple[bool, Optional[str]]:
        """
        Checks whether a file path or its text content indicates a secret or credential.

        What:
            Evaluates filename and scans first lines for known credential signatures.
        Why:
            Grounded defense: avoids exposing secrets in logs or downstream graph nodes.

        Args:
            relative_path (Path): Relative path of the candidate file.
            sample_text (Optional[str]): Initial text preview of the file.

        Returns:
            Tuple[bool, Optional[str]]: (is_secret, reason_if_secret)

        Side Effects:
            None.
        """
        filename = relative_path.name
        if filename in cls.SENSITIVE_FILENAMES or filename.startswith(".env"):
            return True, f"Sensitive filename: {filename}"

        if relative_path.suffix.lower() in cls.SENSITIVE_EXTENSIONS:
            return True, f"Sensitive certificate/key extension: {relative_path.suffix}"

        if sample_text:
            for pattern, label in cls.SECRET_PATTERNS:
                if pattern.search(sample_text):
                    # Mask and report the rule category, NEVER the matched token value
                    return True, f"Detected credential pattern: {label}"

        return False, None


class PathSanitizer:
    """
    Validates filesystem paths to prevent directory traversal and symlink vulnerabilities.

    Why:
        Protects against maliciously crafted ZIP files (Zip Slip attack)
        attempting to overwrite system files or escape the workspace.
    """

    WINDOWS_DRIVE_PATTERN = re.compile(r"^[a-zA-Z]:")

    @classmethod
    def sanitize_zip_path(cls, raw_path: str, target_dir: Path) -> Path:
        """
        Resolves an archive path against target directory and verifies strict containment.

        What:
            Rejects absolute paths, Windows drive paths, UNC shares, and traversal sequences.
        Why:
            Enforces that untrusted archive members cannot target locations outside target_dir.

        Args:
            raw_path (str): Relative path extracted from the ZIP archive header.
            target_dir (Path): Base destination folder on disk.

        Returns:
            Path: Safe absolute destination Path within target_dir.

        Raises:
            PathSecurityError: If the path is absolute, uses a drive letter, or attempts traversal.
        """
        # Reject Windows UNC network shares (e.g., \\server\share)
        if raw_path.startswith(r"\\") or raw_path.startswith("//"):
            raise PathSecurityError(f"UNC network share path rejected: '{raw_path}'")

        # Reject absolute paths (POSIX / Unix root or Windows root)
        if raw_path.startswith("/") or raw_path.startswith("\\"):
            raise PathSecurityError(f"Absolute archive path rejected: '{raw_path}'")

        # Reject Windows drive letters (e.g., C:foo or C:\foo)
        if cls.WINDOWS_DRIVE_PATTERN.match(raw_path):
            raise PathSecurityError(f"Windows drive path rejected: '{raw_path}'")

        # Normalize relative path
        clean_rel = os.path.normpath(raw_path)

        # Check for path traversal components
        parts = clean_rel.split(os.sep)
        if ".." in parts:
            raise PathSecurityError(f"Path traversal detected: '{raw_path}' attempts to escape destination.")

        target_dir = target_dir.resolve()
        candidate = (target_dir / clean_rel).resolve()

        # Strict containment verification
        try:
            candidate.relative_to(target_dir)
        except ValueError:
            raise PathSecurityError(
                f"Path traversal detected: '{raw_path}' resolves outside '{target_dir}'"
            )

        return candidate
