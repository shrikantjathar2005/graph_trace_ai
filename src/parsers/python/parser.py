"""
Tree-sitter Python CST-to-AST Parser implementation.

Parses Python source files into a Tree-sitter Concrete Syntax Tree (CST),
handles PEP 263 character encoding declarations, and traverses the CST
to produce structured domain AST entities.
"""

import io
from pathlib import Path
from typing import Optional
import tokenize
import tree_sitter
import tree_sitter_python

from src.parsers.base import LanguageParser
from src.parsers.models import ParsedFileResult, ParsingError
from src.parsers.python.visitors import PythonAstVisitor


class PythonAstParser(LanguageParser):
    """
    Concrete Tree-sitter parser for Python source code.

    Why:
        Fulfills Milestone 1 Task 2 by converting raw source files into Tree-sitter
        Concrete Syntax Trees (CSTs) and extracting structured Abstract Syntax Tree (AST)
        domain entities (classes, functions, methods, imports, call sites) with exact
        inclusive line ranges and deterministic entity IDs.
    """

    def __init__(self):
        """Initializes the Tree-sitter Python parser and language grammar."""
        self._language = tree_sitter.Language(tree_sitter_python.language())
        self._parser = tree_sitter.Parser(self._language)

    @property
    def language_name(self) -> str:
        """Returns the canonical language identifier."""
        return "python"

    def can_parse(self, relative_path: str) -> bool:
        """
        Determines if this parser handles the given file.

        Args:
            relative_path (str): Relative POSIX path of candidate file.

        Returns:
            bool: True if file has a .py extension.
        """
        return relative_path.lower().endswith(".py")

    def parse_file(
        self,
        file_path: Path,
        relative_path: str,
        snapshot_id: str,
        sha256_hash: str
    ) -> ParsedFileResult:
        """
        Parses a Python source file into structured AST entities.

        Args:
            file_path (Path): Absolute path to file on disk.
            relative_path (str): Relative path within repository snapshot.
            snapshot_id (str): Snapshot identifier for deterministic entity IDs.
            sha256_hash (str): Cryptographic digest from manifest.

        Returns:
            ParsedFileResult: Extracted classes, functions, methods, imports, and call sites.
        """
        if not file_path.exists() or not file_path.is_file():
            return ParsedFileResult(
                relative_path=relative_path,
                language="python",
                size_bytes=0,
                sha256_hash=sha256_hash,
                errors=(
                    ParsingError(
                        relative_path=relative_path,
                        error_type="io_error",
                        message=f"File not found on disk: {file_path}"
                    ),
                )
            )

        try:
            raw_bytes = file_path.read_bytes()
        except OSError as exc:
            return ParsedFileResult(
                relative_path=relative_path,
                language="python",
                size_bytes=0,
                sha256_hash=sha256_hash,
                errors=(
                    ParsingError(
                        relative_path=relative_path,
                        error_type="io_error",
                        message=f"Failed to read file: {exc}"
                    ),
                )
            )

        size_bytes = len(raw_bytes)

        # Empty file handling
        if size_bytes == 0:
            return ParsedFileResult(
                relative_path=relative_path,
                language="python",
                size_bytes=0,
                sha256_hash=sha256_hash
            )

        # Handle Python PEP 263 source code encoding declaration
        content_bytes = self._normalize_encoding(raw_bytes)

        try:
            # Parse source bytes into Tree-sitter Concrete Syntax Tree (CST)
            tree = self._parser.parse(content_bytes)
        except Exception as exc:
            return ParsedFileResult(
                relative_path=relative_path,
                language="python",
                size_bytes=size_bytes,
                sha256_hash=sha256_hash,
                errors=(
                    ParsingError(
                        relative_path=relative_path,
                        error_type="syntax_error",
                        message=f"Tree-sitter parse failure: {exc}"
                    ),
                )
            )

        # Walk the syntax tree to extract AST domain entities
        visitor = PythonAstVisitor(snapshot_id=snapshot_id, relative_path=relative_path)
        visitor.visit(tree.root_node)

        return ParsedFileResult(
            relative_path=relative_path,
            language="python",
            size_bytes=size_bytes,
            sha256_hash=sha256_hash,
            classes=tuple(visitor.classes),
            functions=tuple(visitor.functions),
            methods=tuple(visitor.methods),
            imports=tuple(visitor.imports),
            call_sites=tuple(visitor.call_sites),
            errors=tuple(visitor.errors)
        )

    @staticmethod
    def _normalize_encoding(raw_bytes: bytes) -> bytes:
        """
        Detects PEP 263 encoding comments and normalizes source bytes to valid UTF-8.

        Why:
            Tree-sitter expects UTF-8 input. If source code uses a declared non-UTF-8
            encoding (e.g. latin-1), converting it prevents garbled syntax tokens.
        """
        try:
            detected_encoding, _ = tokenize.detect_encoding(io.BytesIO(raw_bytes).readline)
        except (SyntaxError, UnicodeDecodeError):
            detected_encoding = "utf-8"

        if detected_encoding.lower() not in ("utf-8", "utf8", "ascii"):
            try:
                decoded_str = raw_bytes.decode(detected_encoding, errors="replace")
                return decoded_str.encode("utf-8")
            except Exception:
                return raw_bytes

        return raw_bytes
