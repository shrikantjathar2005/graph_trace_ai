"""
Unit tests for SecureZipExtractor resource limits and decompression safeguards.
"""

import io
import zipfile
from pathlib import Path
import pytest

from src.domain.models import IngestionConfig
from src.infrastructure.security import PathSecurityError
from src.services.zip_extractor import SecureZipExtractor, ZipExtractionError


class TestSecureZipExtractor:
    """Verifies safe archive extraction, path traversal blocking, and size guards."""

    def test_extracts_valid_zip(self, tmp_path: Path):
        zip_path = tmp_path / "valid.zip"
        dest_dir = tmp_path / "extracted"

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("module/app.py", "print('hello from extracted app')\n")
            zf.writestr("README.md", "# Valid Repository\n")

        extractor = SecureZipExtractor(IngestionConfig())
        extracted_files = extractor.extract(zip_path, dest_dir)

        assert len(extracted_files) == 2
        assert (dest_dir / "module" / "app.py").exists()
        assert (dest_dir / "README.md").exists()
        assert (dest_dir / "module" / "app.py").read_text() == "print('hello from extracted app')\n"

    def test_blocks_archive_exceeding_max_archive_size(self, tmp_path: Path):
        zip_path = tmp_path / "oversize.zip"
        zip_path.write_bytes(b"0" * 5000)

        # Config with very small archive limit
        config = IngestionConfig(max_archive_size_bytes=1000)
        extractor = SecureZipExtractor(config)

        with pytest.raises(ZipExtractionError, match="exceeds limit"):
            extractor.extract(zip_path, tmp_path / "out")

    def test_blocks_archive_exceeding_max_file_count(self, tmp_path: Path):
        zip_path = tmp_path / "too_many_files.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            for i in range(10):
                zf.writestr(f"file_{i}.txt", f"data {i}")

        config = IngestionConfig(max_file_count=5)
        extractor = SecureZipExtractor(config)

        with pytest.raises(ZipExtractionError, match="exceeding limit of 5"):
            extractor.extract(zip_path, tmp_path / "out")

    def test_blocks_zip_bomb_compression_ratio(self, tmp_path: Path):
        zip_path = tmp_path / "bomb.zip"
        # Highly repetitive data compresses from 2MB to ~2KB (ratio > 500:1)
        large_uncompressed = b"0" * (2 * 1024 * 1024)

        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("bomb.txt", large_uncompressed)

        config = IngestionConfig(max_compression_ratio=10.0)
        extractor = SecureZipExtractor(config)

        with pytest.raises(ZipExtractionError, match="Potential zip-bomb"):
            extractor.extract(zip_path, tmp_path / "out")

    def test_blocks_path_traversal_in_zip_members(self, tmp_path: Path):
        zip_path = tmp_path / "malicious.zip"
        dest_dir = tmp_path / "target"

        # Create zip with zip-slip entry
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("../../escape.txt", "malicious payload")

        extractor = SecureZipExtractor(IngestionConfig())
        with pytest.raises(PathSecurityError, match="Path traversal detected"):
            extractor.extract(zip_path, dest_dir)

        # Verify target folder is cleaned up and escape file does not exist
        assert not (tmp_path / "escape.txt").exists()
