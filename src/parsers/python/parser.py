"""
Tree-sitter Python AST Parser implementation.

Parses Python source files into structured AST entities adhering to LanguageParser contract.
"""

from pathlib import Path
from typing import Optional
import tree_sitter
import tree_sitter_python

from src.parsers.base import LanguageParser
from src.parsers.models import ParsedFileResult, ParsingError
from src.parsers.python.visitors import PythonAstVisitor


class PythonAstParser(LanguageParser):
    """
    Concrete Tree-sitter AST parser for Python source code.

    Why:
        Fulfills Milestone 1 Task 2 by extracting structural code entities
        (classes, functions, methods, imports, call sites) with exact 1-indexed coordinates.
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
            content_bytes = file_path.read_bytes()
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

        size_bytes = len(content_bytes)

        # Empty file handling
        if size_bytes == 0:
            return ParsedFileResult(
                relative_path=relative_path,
                language="python",
                size_bytes=0,
                sha256_hash=sha256_hash
            )

        try:
            # Parse source bytes into Tree-sitter concrete syntax tree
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

        # Walk the syntax tree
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
