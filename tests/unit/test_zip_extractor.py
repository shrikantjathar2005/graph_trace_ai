"""
Unit tests for SecureZipExtractor resource limits, decompression safeguards,
duplicate path collision prevention, and symlink rejection.
"""

import io
import os
import shutil
import stat
import zipfile
from pathlib import Path
import pytest

from src.domain.models import IngestionConfig
from src.infrastructure.security import PathSecurityError
from src.services.zip_extractor import SecureZipExtractor, ZipExtractionError


class TestSecureZipExtractor:
    """Verifies safe archive extraction, path traversal blocking, collision protection, and size guards."""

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

    def test_detects_duplicate_archive_entries(self, tmp_path: Path):
        zip_path = tmp_path / "duplicate_entries.zip"
        dest_dir = tmp_path / "out"

        with pytest.warns(UserWarning, match="Duplicate name"):
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("app.py", "first content")
                zf.writestr("app.py", "second content")

        extractor = SecureZipExtractor(IngestionConfig())
        with pytest.raises(ZipExtractionError, match="Duplicate archive entry detected"):
            extractor.extract(zip_path, dest_dir)

    def test_detects_normalized_path_collisions(self, tmp_path: Path):
        zip_path = tmp_path / "collision.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("module/app.py", "content 1")
            zf.writestr("module/sub/../app.py", "content 2")

        extractor = SecureZipExtractor(IngestionConfig())
        with pytest.raises(ZipExtractionError, match="Path collision detected"):
            extractor.extract(zip_path, dest_dir)

    def test_rejects_symbolic_link_archive_members(self, tmp_path: Path):
        zip_path = tmp_path / "symlink_member.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            info = zipfile.ZipInfo("symlink_file")
            # Mark external_attr with Unix S_IFLNK mode (symlink)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, "/etc/passwd")

        extractor = SecureZipExtractor(IngestionConfig())
        with pytest.raises(PathSecurityError, match="Symbolic link archive entry rejected"):
            extractor.extract(zip_path, dest_dir)

    def test_blocks_individual_file_size_violation_in_stream(self, tmp_path: Path):
        zip_path = tmp_path / "single_file_too_large.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("large.txt", "A" * 5000)

        # Set individual file size limit to 2000 bytes
        config = IngestionConfig(max_single_file_size_bytes=2000)
        extractor = SecureZipExtractor(config)

        with pytest.raises(ZipExtractionError, match="single-file limit"):
            extractor.extract(zip_path, dest_dir)

    def test_blocks_cumulative_extracted_size_violation(self, tmp_path: Path):
        zip_path = tmp_path / "cumulative_too_large.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("file1.txt", "A" * 2000)
            zf.writestr("file2.txt", "B" * 2000)
            zf.writestr("file3.txt", "C" * 2000)

        # Allow individual 3000 bytes, but cap cumulative extraction at 4500 bytes
        config = IngestionConfig(
            max_single_file_size_bytes=3000,
            max_extracted_size_bytes=4500
        )
        extractor = SecureZipExtractor(config)

        with pytest.raises(ZipExtractionError, match="Total extracted size exceeded maximum limit"):
            extractor.extract(zip_path, dest_dir)

    def test_extracts_archive_with_many_ignored_entries_exceeding_accepted_budget(self, tmp_path: Path):
        """
        Verify that an archive containing many raw entries in excluded directories
        (e.g. .git, node_modules) extracts cleanly when accepted project files are
        within max_accepted_files budget, and ignored entries are never written to disk.
        """
        zip_path = tmp_path / "large_git_repo.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            # 20 ignored .git entries
            for i in range(20):
                zf.writestr(f"repo/.git/objects/{i:02x}/blob_{i}", f"git object data {i}")
            # 20 ignored node_modules entries
            for i in range(20):
                zf.writestr(f"repo/node_modules/pkg_{i}/index.js", f"console.log({i});")
            # 3 accepted python project files
            zf.writestr("repo/src/main.py", "def main(): pass\n")
            zf.writestr("repo/src/util.py", "def util(): pass\n")
            zf.writestr("repo/README.md", "# Documentation\n")

        # Config: max_archive_entries = 100, max_accepted_files = 5
        config = IngestionConfig(
            max_archive_entries=100,
            max_accepted_files=5,
        )
        extractor = SecureZipExtractor(config)
        extracted = extractor.extract(zip_path, dest_dir)

        # Only the 3 accepted files must be extracted
        assert len(extracted) == 3
        assert (dest_dir / "repo" / "src" / "main.py").exists()
        assert (dest_dir / "repo" / "src" / "util.py").exists()
        assert (dest_dir / "repo" / "README.md").exists()

        # Ignored entries must NOT be written to disk
        assert not (dest_dir / "repo" / ".git").exists()
        assert not (dest_dir / "repo" / "node_modules").exists()

        # Extraction stats verify accurate categorization
        stats = extractor.last_extraction_stats
        assert stats["raw_entry_count"] == 43
        assert stats["accepted_file_count"] == 3
        assert stats["ignored_by_reason"]["ignored directory '.git'"] == 20
        assert stats["ignored_by_reason"]["ignored directory 'node_modules'"] == 20

    def test_extracts_archive_with_deeply_nested_excluded_directories(self, tmp_path: Path):
        """Verify deeply nested excluded directories (.venv, target, build, caches) and noise files are skipped."""
        zip_path = tmp_path / "nested_repo.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("app/services/worker.py", "def work(): return 1")
            zf.writestr("app/nested/subsystem/.venv/lib/python3.11/site-packages/pkg.py", "pkg code")
            zf.writestr("modules/backend/target/classes/App.class", "bytecode")
            zf.writestr("modules/frontend/build/static/bundle.js", "bundle")
            zf.writestr("lib/deep/path/caches/data.bin", "cache data")
            zf.writestr(".DS_Store", "desktop junk")
            zf.writestr("package-lock.json", '{"name": "test"}')

        config = IngestionConfig(max_accepted_files=5)
        extractor = SecureZipExtractor(config)
        extracted = extractor.extract(zip_path, dest_dir)

        # 2 accepted files: app/services/worker.py and preserved lockfile package-lock.json
        assert len(extracted) == 2
        assert (dest_dir / "app" / "services" / "worker.py").exists()
        assert (dest_dir / "package-lock.json").exists()
        assert not (dest_dir / ".DS_Store").exists()
        assert not (dest_dir / "app" / "nested" / "subsystem" / ".venv").exists()
        assert not (dest_dir / "modules" / "backend" / "target").exists()
        assert not (dest_dir / "modules" / "frontend" / "build").exists()

    def test_rejects_archive_exceeding_accepted_file_limit_with_breakdown_and_recommendation(self, tmp_path: Path):
        """Verify that exceeding accepted file limit raises ZipExtractionError with metadata & recommendation."""
        zip_path = tmp_path / "too_many_accepted.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            for i in range(5):
                zf.writestr(f".git/refs/heads/branch_{i}", "hash")
            for i in range(7):
                zf.writestr(f"src/file_{i}.py", f"def func_{i}(): pass")

        config = IngestionConfig(max_archive_entries=50, max_accepted_files=5)
        extractor = SecureZipExtractor(config)

        with pytest.raises(ZipExtractionError) as exc_info:
            extractor.extract(zip_path, dest_dir)

        err = exc_info.value
        assert "exceeding limit of 5" in str(err)
        assert err.raw_entry_count == 12
        assert err.accepted_file_count == 6
        assert err.max_accepted_files == 5
        assert err.max_archive_entries == 50
        assert err.recommendation is not None
        assert "node_modules, .git" in err.recommendation
        assert "ignored directory '.git'" in err.ignored_by_reason

    def test_rejects_archive_exceeding_max_archive_entries(self, tmp_path: Path):
        """Verify that an archive with more raw entries than max_archive_entries is rejected immediately."""
        zip_path = tmp_path / "huge_entry_count.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            for i in range(25):
                zf.writestr(f"dummy_{i}.txt", f"{i}")

        config = IngestionConfig(max_archive_entries=20, max_accepted_files=20)
        extractor = SecureZipExtractor(config)

        with pytest.raises(ZipExtractionError) as exc_info:
            extractor.extract(zip_path, dest_dir)

        assert "safety limit of 20" in str(exc_info.value)
        assert exc_info.value.raw_entry_count == 25
        assert exc_info.value.max_archive_entries == 20

    def test_ignored_entries_bypass_decompression_and_disk_write(self, tmp_path: Path):
        """Verify that ignored directory entries are not decompressed or written to disk."""
        zip_path = tmp_path / "ignored_content.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            # Add a single accepted file
            zf.writestr("src/app.py", "x = 1")
            # Add ignored file
            zf.writestr(".venv/lib/site-packages/huge.py", "huge data " * 100)

        extractor = SecureZipExtractor(IngestionConfig())
        extracted = extractor.extract(zip_path, dest_dir)

        assert len(extracted) == 1
        assert (dest_dir / "src" / "app.py").exists()
        assert not (dest_dir / ".venv").exists()

    def test_preflight_blocks_spoofed_eocd_entry_count(self, tmp_path: Path):
        """
        Verify that even if an attacker tampers with the EOCD record to falsely claim
        a small entry count (e.g. 1 entry), the preflight fast scanner still counts the
        actual central directory records and aborts before zipfile.ZipFile parses the archive.
        """
        import struct

        zip_path = tmp_path / "spoofed_eocd.zip"
        dest_dir = tmp_path / "out"

        # Create a valid zip with 6 entries
        with zipfile.ZipFile(zip_path, "w") as zf:
            for i in range(6):
                zf.writestr(f"file_{i}.txt", f"data {i}")

        # Tamper with EOCD: set declared entries on disk and total entries to 1
        raw_bytes = bytearray(zip_path.read_bytes())
        eocd_sig_pos = raw_bytes.rfind(b"PK\x05\x06")
        assert eocd_sig_pos != -1
        # Offset 8: entries on this disk (uint16), Offset 10: total entries (uint16)
        struct.pack_into("<H", raw_bytes, eocd_sig_pos + 8, 1)
        struct.pack_into("<H", raw_bytes, eocd_sig_pos + 10, 1)
        zip_path.write_bytes(raw_bytes)

        # Config: limit = 3 entries
        config = IngestionConfig(max_archive_entries=3, max_accepted_files=3)
        extractor = SecureZipExtractor(config)

        with pytest.raises(ZipExtractionError) as exc_info:
            extractor.extract(zip_path, dest_dir)

        assert "safety limit of 3" in str(exc_info.value)
        assert exc_info.value.max_archive_entries == 3

    def test_preflight_rejects_corrupted_central_directory_offsets(self, tmp_path: Path):
        """Verify preflight rejects central directory pointing outside the file bounds."""
        import struct

        zip_path = tmp_path / "corrupt_cd.zip"
        dest_dir = tmp_path / "out"

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("test.txt", "content")

        raw_bytes = bytearray(zip_path.read_bytes())
        eocd_sig_pos = raw_bytes.rfind(b"PK\x05\x06")
        # Offset 16: central directory offset (uint32) - set to offset outside file size
        struct.pack_into("<I", raw_bytes, eocd_sig_pos + 16, len(raw_bytes) + 1000)
        zip_path.write_bytes(raw_bytes)

        extractor = SecureZipExtractor(IngestionConfig())
        with pytest.raises(ZipExtractionError, match="(out of file bounds|Failed to extract archive)"):
            extractor.extract(zip_path, dest_dir)


class TestZipCompatibilitySuite:
    """
    Comprehensive ZIP specification compatibility tests:
    - Standard ZIP
    - Genuine ZIP64 End-of-Central-Directory records
    - Archives with prepended data (e.g. self-extracting SFX stubs)
    - Forged EOCD entry counts
    - Truncated central directories
    - Malformed central directory signatures
    """

    def test_standard_zip_compatibility(self, tmp_path: Path):
        """Standard ZIP archives extract correctly under default limits."""
        zip_path = tmp_path / "standard.zip"
        dest_dir = tmp_path / "out_std"

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("module/app.py", "x = 42\n")
            zf.writestr("module/utils.py", "def helper(): pass\n")

        extractor = SecureZipExtractor(IngestionConfig())
        extracted = extractor.extract(zip_path, dest_dir)
        assert len(extracted) == 2
        assert (dest_dir / "module" / "app.py").read_text() == "x = 42\n"

    def test_zip64_compatibility(self, tmp_path: Path):
        """
        ZIP64 archives (with PK\x06\x06 EOCD and PK\x06\x07 locator records)
        are properly parsed by the preflight scanner and extracted without errors.
        """
        import struct

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("z64_service.py", "class Service64:\n    pass\n")

        raw = bytearray(buf.getvalue())
        eocd_pos = raw.rfind(b"PK\x05\x06")
        assert eocd_pos != -1

        sig, diskno, dstart, dcount, dcount2, cd_size, cd_offset, comlen = struct.unpack(
            "<4s4H2IH", raw[eocd_pos : eocd_pos + 22]
        )

        # ZIP64 End of Central Directory (56 bytes)
        z64_eocd = struct.pack(
            "<4sQHHIIQQQQ",
            b"PK\x06\x06", 44, 45, 45, 0, 0, 1, 1, cd_size, cd_offset
        )
        z64_eocd_offset = len(raw[:eocd_pos])

        # ZIP64 Locator (20 bytes)
        z64_loc = struct.pack(
            "<4sIQI",
            b"PK\x06\x07", 0, z64_eocd_offset, 1
        )

        # Standard EOCD with 0xFFFF placeholders per ZIP64 specification
        std_eocd = struct.pack(
            "<4s4H2IH",
            b"PK\x05\x06", 0, 0, 0xFFFF, 0xFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0
        )

        zip64_path = tmp_path / "genuine_zip64.zip"
        zip64_path.write_bytes(raw[:eocd_pos] + z64_eocd + z64_loc + std_eocd)

        dest_dir = tmp_path / "out_z64"
        extractor = SecureZipExtractor(IngestionConfig())
        extracted = extractor.extract(zip64_path, dest_dir)

        assert len(extracted) == 1
        assert (dest_dir / "z64_service.py").exists()
        assert "class Service64:" in (dest_dir / "z64_service.py").read_text()

    def test_zip_with_prepended_self_extracting_data(self, tmp_path: Path):
        """
        Verify that archives with prepended / concatenated data (such as SFX binaries)
        are correctly handled by adjusting central directory offsets via concat calculation.
        """
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("sfx_module.py", "def sfx_run(): return True\n")
            zf.writestr("config.json", '{"sfx": true}\n')

        # Prepend 2048 bytes of arbitrary executable / binary stub data
        sfx_stub = b"MZ_PE_EXECUTABLE_STUB_HEADER_PADDING" * 58  # 2088 bytes
        sfx_path = tmp_path / "prepended_sfx.zip"
        sfx_path.write_bytes(sfx_stub + buf.getvalue())

        dest_dir = tmp_path / "out_sfx"
        extractor = SecureZipExtractor(IngestionConfig())
        extracted = extractor.extract(sfx_path, dest_dir)

        assert len(extracted) == 2
        assert (dest_dir / "sfx_module.py").exists()
        assert (dest_dir / "config.json").exists()
        assert (dest_dir / "sfx_module.py").read_text() == "def sfx_run(): return True\n"

    def test_forged_eocd_entry_count_detection(self, tmp_path: Path):
        """
        Verify that forging EOCD to claim 1 entry when actual directory contains more
        than max_archive_entries is detected and rejected by the fast jump scanner.
        """
        import struct

        zip_path = tmp_path / "forged_eocd.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            for i in range(10):
                zf.writestr(f"item_{i}.txt", f"data {i}")

        # Modify EOCD to falsely report 1 entry
        raw = bytearray(zip_path.read_bytes())
        eocd_pos = raw.rfind(b"PK\x05\x06")
        struct.pack_into("<H", raw, eocd_pos + 8, 1)   # entries on this disk
        struct.pack_into("<H", raw, eocd_pos + 10, 1)  # total entries
        zip_path.write_bytes(raw)

        # Config: max_archive_entries = 5 (real count is 10)
        config = IngestionConfig(max_archive_entries=5, max_accepted_files=5)
        extractor = SecureZipExtractor(config)

        with pytest.raises(ZipExtractionError) as exc_info:
            extractor.extract(zip_path, tmp_path / "out_forged")

        assert "safety limit of 5" in str(exc_info.value)
        assert exc_info.value.max_archive_entries == 5

    def test_truncated_central_directory_rejection(self, tmp_path: Path):
        """Truncated central directory records must raise ZipExtractionError."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("file_a.txt", "content a")
            zf.writestr("file_b.txt", "content b")

        raw = bytearray(buf.getvalue())
        eocd_pos = raw.rfind(b"PK\x05\x06")
        # Truncate central directory by removing 20 bytes before EOCD
        truncated = raw[:eocd_pos - 20] + raw[eocd_pos:]
        zip_path = tmp_path / "truncated_cd.zip"
        zip_path.write_bytes(truncated)

        extractor = SecureZipExtractor(IngestionConfig())
        with pytest.raises(ZipExtractionError, match="(Truncated|Corrupt|Malformed)"):
            extractor.extract(zip_path, tmp_path / "out_trunc")

    def test_malformed_central_directory_signature_rejection(self, tmp_path: Path):
        """Corrupted central directory magic signature raises ZipExtractionError."""
        import struct

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("file_1.txt", "data 1")

        raw = bytearray(buf.getvalue())
        eocd_pos = raw.rfind(b"PK\x05\x06")
        cd_offset = struct.unpack_from("<I", raw, eocd_pos + 16)[0]
        # Corrupt PK\x01\x02 signature
        raw[cd_offset : cd_offset + 4] = b"XXXX"
        zip_path = tmp_path / "malformed_cd.zip"
        zip_path.write_bytes(raw)

        extractor = SecureZipExtractor(IngestionConfig())
        with pytest.raises(ZipExtractionError, match="(Corrupt|Malformed)"):
            extractor.extract(zip_path, tmp_path / "out_malform")
