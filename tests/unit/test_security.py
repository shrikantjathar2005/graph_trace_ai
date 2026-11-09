"""
Unit tests for security utilities: PathSanitizer, BinaryDetector, and SecretDetector.
"""

from pathlib import Path
import pytest

from src.infrastructure.security import (
    BinaryDetector,
    PathSanitizer,
    PathSecurityError,
    SecretDetector,
)


class TestPathSanitizer:
    """Verifies path containment, zip-slip prevention, and absolute/drive path rejection."""

    def test_sanitizes_normal_relative_path(self, tmp_path: Path):
        dest = PathSanitizer.sanitize_zip_path("src/app.py", tmp_path)
        assert dest == (tmp_path / "src" / "app.py").resolve()

    def test_rejects_parent_directory_traversal(self, tmp_path: Path):
        with pytest.raises(PathSecurityError, match="Path traversal detected"):
            PathSanitizer.sanitize_zip_path("../../etc/passwd", tmp_path)

    def test_rejects_nested_traversal(self, tmp_path: Path):
        with pytest.raises(PathSecurityError, match="Path traversal detected"):
            PathSanitizer.sanitize_zip_path("src/../../secret.txt", tmp_path)

    def test_rejects_posix_absolute_path(self, tmp_path: Path):
        with pytest.raises(PathSecurityError, match="Absolute archive path rejected"):
            PathSanitizer.sanitize_zip_path("/etc/passwd", tmp_path)

    def test_rejects_windows_drive_paths(self, tmp_path: Path):
        with pytest.raises(PathSecurityError, match="Windows drive path rejected"):
            PathSanitizer.sanitize_zip_path("C:\\Windows\\System32\\cmd.exe", tmp_path)

        with pytest.raises(PathSecurityError, match="Windows drive path rejected"):
            PathSanitizer.sanitize_zip_path("D:config.sys", tmp_path)

    def test_rejects_unc_network_share_paths(self, tmp_path: Path):
        with pytest.raises(PathSecurityError, match="UNC network share path rejected"):
            PathSanitizer.sanitize_zip_path(r"\\server\share\file.txt", tmp_path)


class TestBinaryDetector:
    """Verifies binary file identification via extension and null bytes."""

    def test_detects_binary_extensions(self):
        is_bin, reason = BinaryDetector.is_binary(Path("lib.so"))
        assert is_bin is True
        assert "Binary file extension" in reason

        is_bin_pyc, _ = BinaryDetector.is_binary(Path("module.cpython-312.pyc"))
        assert is_bin_pyc is True

    def test_detects_null_bytes_in_content(self, tmp_path: Path):
        bin_file = tmp_path / "mystery.dat"
        bin_file.write_bytes(b"hello world\x00this is binary")
        is_bin, reason = BinaryDetector.is_binary(bin_file)
        assert is_bin is True
        assert "null bytes" in reason

    def test_identifies_text_file(self, tmp_path: Path):
        txt_file = tmp_path / "script.py"
        txt_file.write_text("print('hello world')\n", encoding="utf-8")
        is_bin, reason = BinaryDetector.is_binary(txt_file)
        assert is_bin is False
        assert reason is None


class TestSecretDetector:
    """Verifies detection of sensitive credentials, tokens, and files."""

    def test_detects_env_file(self):
        is_secret, reason = SecretDetector.is_secret_file(Path(".env"))
        assert is_secret is True
        assert "Sensitive filename" in reason

        is_secret_local, _ = SecretDetector.is_secret_file(Path(".env.production"))
        assert is_secret_local is True

    def test_detects_private_key_extension(self):
        is_secret, reason = SecretDetector.is_secret_file(Path("certs/server.pem"))
        assert is_secret is True
        assert "Sensitive certificate/key extension" in reason

    def test_detects_aws_key_in_text(self):
        text = "AWS_KEY = 'AKIA1234567890ABCDEF'\nREGION = 'us-east-1'"
        is_secret, reason = SecretDetector.is_secret_file(Path("config.py"), sample_text=text)
        assert is_secret is True
        assert "AWS Access Key ID" in reason

    def test_detects_github_token_in_text(self):
        text = "GITHUB_PAT = 'ghp_123456789012345678901234567890123456'"
        is_secret, reason = SecretDetector.is_secret_file(Path("sync.py"), sample_text=text)
        assert is_secret is True
        assert "GitHub Personal Access Token" in reason

    def test_allows_safe_code(self):
        text = "def calculate_sum(a: int, b: int) -> int:\n    return a + b\n"
        is_secret, reason = SecretDetector.is_secret_file(Path("math.py"), sample_text=text)
        assert is_secret is False
        assert reason is None
