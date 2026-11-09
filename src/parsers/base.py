"""
Base abstractions and orchestrator for language AST parsers.

Defines the abstract LanguageParser contract and the ParsingOrchestrator
responsible for processing snapshot manifests without re-scanning disk.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List, Optional

from src.domain.models import FileClassification, FileStatus, SnapshotManifest
from src.parsers.models import (
    ParsedFileResult,
    ParsingError,
    RepositoryExtractionResult,
)


class LanguageParser(ABC):
    """
    Abstract interface for language-specific AST parsers.

    Why:
        Allows GraphTrace AI to support new languages (e.g. TypeScript, Java, Go)
        by implementing this contract without modifying ingestion or graph logic.
    """

    @property
    @abstractmethod
    def language_name(self) -> str:
        """Returns the canonical language identifier (e.g. 'python')."""
        pass

    @abstractmethod
    def can_parse(self, relative_path: str) -> bool:
        """
        Determines if this parser handles the given file based on path/extension.

        Args:
            relative_path (str): Relative POSIX path of candidate file.

        Returns:
            bool: True if parser can process this file.
        """
        pass

    @abstractmethod
    def parse_file(
        self,
        file_path: Path,
        relative_path: str,
        snapshot_id: str,
        sha256_hash: str
    ) -> ParsedFileResult:
        """
        Parses a source file into structured AST entities.

        Args:
            file_path (Path): Absolute path to file on disk.
            relative_path (str): Relative path within repository snapshot.
            snapshot_id (str): Snapshot identifier for deterministic entity IDs.
            sha256_hash (str): Cryptographic digest from manifest.

        Returns:
            ParsedFileResult: Extracted classes, functions, methods, imports, and call sites.

        Raises:
            None: Individual errors should be captured inside ParsedFileResult.errors.
        """
        pass


class ParsingOrchestrator:
    """
    Coordinates multi-language AST extraction across an ingested repository snapshot.

    Why:
        Enforces clean separation: relies strictly on SnapshotManifest as the input
        boundary and routes files to appropriate parsers without re-scanning the disk.
    """

    def __init__(self, parsers: Optional[List[LanguageParser]] = None):
        """
        Initializes orchestrator with a list of language parsers.

        Args:
            parsers (Optional[List[LanguageParser]]): Parsers to register.
        """
        self._parsers: List[LanguageParser] = parsers or []

    def register_parser(self, parser: LanguageParser) -> None:
        """
        Registers an additional language parser.

        Args:
            parser (LanguageParser): Parser instance to add.
        """
        self._parsers.append(parser)

    def parse_snapshot(
        self,
        manifest: SnapshotManifest,
        repo_root: Path
    ) -> RepositoryExtractionResult:
        """
        Processes all indexed source and test files in a snapshot manifest.

        Args:
            manifest (SnapshotManifest): Audited manifest produced by IngestionService.
            repo_root (Path): Root directory containing the extracted repository snapshot.

        Returns:
            RepositoryExtractionResult: Aggregated AST entities and parsing statistics.

        Side Effects:
            Reads source code files from repo_root.
        """
        file_results: List[ParsedFileResult] = []
        all_errors: List[ParsingError] = []

        total_classes = 0
        total_functions = 0
        total_methods = 0
        total_imports = 0
        total_calls = 0

        # Filter manifest entries: only process indexed source and test files
        target_files = [
            f for f in manifest.files
            if f.status == FileStatus.INDEXED
            and f.classification in (FileClassification.SOURCE_CODE, FileClassification.TEST)
        ]

        for file_entry in target_files:
            file_path = repo_root / file_entry.relative_path
            parser = self._find_parser_for_file(file_entry.relative_path)

            if not parser:
                # No parser registered for this extension; skip gracefully
                continue

            try:
                res = parser.parse_file(
                    file_path=file_path,
                    relative_path=file_entry.relative_path,
                    snapshot_id=manifest.snapshot_id,
                    sha256_hash=file_entry.sha256_hash or ""
                )
                file_results.append(res)

                total_classes += len(res.classes)
                total_functions += len(res.functions)
                total_methods += len(res.methods)
                total_imports += len(res.imports)
                total_calls += len(res.call_sites)
                all_errors.extend(res.errors)

            except Exception as exc:
                # Fail-safe: a catastrophic crash on one file must not crash the entire run
                error = ParsingError(
                    relative_path=file_entry.relative_path,
                    error_type="unhandled_parser_exception",
                    message=f"Parser raised unexpected exception: {exc}"
                )
                all_errors.append(error)

        return RepositoryExtractionResult(
            snapshot_id=manifest.snapshot_id,
            repository_name=manifest.repository_name,
            total_files_parsed=len(file_results),
            total_classes=total_classes,
            total_functions=total_functions,
            total_methods=total_methods,
            total_imports=total_imports,
            total_calls=total_calls,
            files=tuple(file_results),
            parsing_errors=tuple(all_errors)
        )

    def _find_parser_for_file(self, relative_path: str) -> Optional[LanguageParser]:
        """Finds the first registered parser capable of handling the file."""
        for parser in self._parsers:
            if parser.can_parse(relative_path):
                return parser
        return None
