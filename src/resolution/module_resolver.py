"""
Module path and relative import resolver.

Handles Python module resolution, converting relative import dots into canonical
dotted module paths and identifying internal vs external module targets.
"""

from pathlib import Path
from typing import Optional, Tuple
from src.resolution.symbol_index import SymbolIndex


class ModuleResolver:
    """
    Resolves Python import paths to internal repository modules or external libraries.

    Why:
        Accurately connects cross-file imports to their defining files,
        supporting relative imports (e.g. from .utils import x) and packages.
    """

    def __init__(self, index: SymbolIndex):
        """
        Initializes resolver with the repository symbol index.

        Args:
            index (SymbolIndex): Populated symbol index.
        """
        self.index = index

    def resolve_import_module(self, current_file: str, imported_module_str: str) -> Tuple[Optional[str], bool]:
        """
        Resolves an imported module string into a canonical dotted module path.

        Args:
            current_file (str): Relative POSIX path of file containing the import statement.
            imported_module_str (str): Module text as written in source (e.g. 'auth.jwt', '.utils', '..core').

        Returns:
            Tuple[Optional[str], bool]: (canonical_module_name, is_local_repository_module)
        """
        current_module = self.index.file_to_module.get(current_file, "")

        # Check if relative import (starts with one or more dots)
        if imported_module_str.startswith("."):
            canonical_mod = self._resolve_relative_import(current_module, current_file, imported_module_str)
            if not canonical_mod:
                return None, False
            # Relative imports are always intended to be local
            is_local = canonical_mod in self.index.module_to_file
            return canonical_mod, is_local

        # Absolute import (e.g. 'auth.jwt' or 'os')
        is_local = imported_module_str in self.index.module_to_file
        return imported_module_str, is_local

    def _resolve_relative_import(
        self,
        current_module: str,
        current_file: str,
        relative_import_str: str
    ) -> Optional[str]:
        """
        Calculates canonical module path for a relative import.

        Args:
            current_module (str): Module name of importing file.
            current_file (str): Filepath of importing file.
            relative_import_str (str): Relative import string (e.g. '.helper', '..utils.tools').

        Returns:
            Optional[str]: Canonical dotted module name, or None if escaping root.
        """
        # Count leading dots
        leading_dots = 0
        for char in relative_import_str:
            if char == ".":
                leading_dots += 1
            else:
                break

        sub_module = relative_import_str[leading_dots:].strip()

        # Determine the base package of current file
        # If current_file is pkg/__init__.py, its module is 'pkg', so base package is 'pkg'
        # If current_file is pkg/worker.py, its module is 'pkg.worker', so base package is 'pkg'
        is_init = Path(current_file).name == "__init__.py"
        parts = current_module.split(".") if current_module else []

        if not is_init and parts:
            parts.pop()  # Step up to package containing the file

        # For leading_dots > 1, step up (leading_dots - 1) additional package levels
        steps_up = leading_dots - 1
        if steps_up > len(parts):
            # Attempting to import beyond repository root
            return None

        for _ in range(steps_up):
            if parts:
                parts.pop()

        base_pkg = ".".join(parts)
        if base_pkg and sub_module:
            return f"{base_pkg}.{sub_module}"
        elif base_pkg:
            return base_pkg
        elif sub_module:
            return sub_module

        return None
