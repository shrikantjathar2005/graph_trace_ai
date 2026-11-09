"""
Repository-wide symbol indexer.

Constructs indexed lookup structures across all parsed files in a repository snapshot,
enabling fast cross-file symbol and module resolution without re-parsing.
"""

from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from src.parsers.models import (
    ExtractedClass,
    ExtractedFunction,
    ExtractedMethod,
    ParsedFileResult,
    RepositoryExtractionResult,
)


class SymbolIndex:
    """
    In-memory symbol table and module directory for an entire repository snapshot.

    Why:
        Enables multi-file entity resolution (Member 1/2) by providing fast lookups
        for classes, functions, methods, and package modules.
    """

    def __init__(self, extraction: RepositoryExtractionResult):
        """
        Builds the repository-wide symbol index from parser extraction results.

        Args:
            extraction (RepositoryExtractionResult): Extracted entities across the repository.
        """
        self.snapshot_id = extraction.snapshot_id
        self.repository_name = extraction.repository_name

        # Mappings between relative POSIX file paths and Python dotted module names
        self.file_to_module: Dict[str, str] = {}
        self.module_to_file: Dict[str, str] = {}

        # Per-file symbol maps: relative_path -> {name/qualname: entity}
        self.classes_by_file: Dict[str, Dict[str, ExtractedClass]] = defaultdict(dict)
        self.functions_by_file: Dict[str, Dict[str, ExtractedFunction]] = defaultdict(dict)
        self.methods_by_class: Dict[str, Dict[str, ExtractedMethod]] = defaultdict(dict)

        # Global lookup lists to detect duplicates and ambiguous symbols
        self.classes_by_name: Dict[str, List[ExtractedClass]] = defaultdict(list)
        self.functions_by_name: Dict[str, List[ExtractedFunction]] = defaultdict(list)

        # Flat symbol table: symbol_key -> entity_id
        self.symbol_table: Dict[str, str] = {}
        self.all_files: List[ParsedFileResult] = list(extraction.files)

        self._build_index(extraction.files)

    def _build_index(self, files: Tuple[ParsedFileResult, ...]) -> None:
        """Populates module directories and symbol tables."""
        for file_res in files:
            rel_path = file_res.relative_path
            module_name = self._path_to_module(rel_path)

            self.file_to_module[rel_path] = module_name
            self.module_to_file[module_name] = rel_path

            # Index Classes
            for cls in file_res.classes:
                self.classes_by_file[rel_path][cls.name] = cls
                self.classes_by_file[rel_path][cls.qualified_name] = cls
                self.classes_by_name[cls.name].append(cls)
                self.symbol_table[cls.symbol_key] = cls.entity_id

            # Index Functions
            for fn in file_res.functions:
                self.functions_by_file[rel_path][fn.name] = fn
                self.functions_by_file[rel_path][fn.qualified_name] = fn
                self.functions_by_name[fn.name].append(fn)
                self.symbol_table[fn.symbol_key] = fn.entity_id

            # Index Methods
            for m in file_res.methods:
                self.methods_by_class[m.class_qualified_name][m.name] = m
                self.symbol_table[m.symbol_key] = m.entity_id

    @staticmethod
    def _path_to_module(rel_path: str) -> str:
        """
        Converts a relative POSIX file path to a Python dotted module path.

        Examples:
            'auth/jwt.py' -> 'auth.jwt'
            'pkg/__init__.py' -> 'pkg'
            'main.py' -> 'main'
        """
        p = Path(rel_path)
        parts = list(p.parts)
        if parts[-1].endswith(".py"):
            parts[-1] = parts[-1][:-3]
        if parts and parts[-1] == "__init__":
            parts.pop()
        return ".".join(parts)

    def get_class(self, rel_path: str, name_or_qualname: str) -> Optional[ExtractedClass]:
        """Finds a class defined within a specific file."""
        return self.classes_by_file.get(rel_path, {}).get(name_or_qualname)

    def get_function(self, rel_path: str, name_or_qualname: str) -> Optional[ExtractedFunction]:
        """Finds a function defined within a specific file."""
        return self.functions_by_file.get(rel_path, {}).get(name_or_qualname)

    def get_method(self, class_qualname: str, method_name: str) -> Optional[ExtractedMethod]:
        """Finds a method on a specified class."""
        return self.methods_by_class.get(class_qualname, {}).get(method_name)

    def resolve_module_file(self, module_name: str) -> Optional[str]:
        """
        Maps a dotted module path to a relative POSIX path in the repository.

        Returns:
            Optional[str]: Relative path (e.g. 'auth/jwt.py') or None if external/unresolved.
        """
        return self.module_to_file.get(module_name)
