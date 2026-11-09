"""
Import statement resolution and symbol binding.

Tracks imports on a per-file basis, maps imported symbols and aliases to their
defining files and entity IDs, and emits IMPORTS relationship records.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from src.parsers.models import ExtractedImport, ParsedFileResult
from src.resolution.models import (
    ExtractedRelationship,
    RelationshipNature,
    RelationshipType,
    ResolutionStatus,
)
from src.resolution.module_resolver import ModuleResolver
from src.resolution.symbol_index import SymbolIndex


@dataclass(frozen=True)
class BoundSymbol:
    """Represents a symbol imported into a file's local namespace."""
    local_name: str
    target_module: str
    target_symbol: Optional[str]
    target_file: Optional[str]
    target_entity_id: Optional[str]
    target_symbol_key: Optional[str]
    is_external: bool


class ImportResolver:
    """
    Resolves import statements across files and produces IMPORTS relationships.

    Why:
        Creates evidence-backed connections showing which files depend on other
        internal modules or external third-party libraries.
    """

    def __init__(self, index: SymbolIndex):
        """
        Initializes resolver with symbol index and module resolver.

        Args:
            index (SymbolIndex): Populated symbol index.
        """
        self.index = index
        self.module_resolver = ModuleResolver(index)
        # file_path -> {local_name: BoundSymbol}
        self.file_scopes: Dict[str, Dict[str, BoundSymbol]] = {}

    def resolve_all_imports(self) -> Tuple[List[ExtractedRelationship], Dict[str, Dict[str, BoundSymbol]]]:
        """
        Processes all import statements across all files in the snapshot.

        Returns:
            Tuple: (list_of_IMPORTS_relationships, file_scopes_map)
        """
        relationships: List[ExtractedRelationship] = []

        for file_res in self.index.all_files:
            rel_path = file_res.relative_path
            scope = self._resolve_file_imports(file_res, relationships)
            self.file_scopes[rel_path] = scope

        return relationships, self.file_scopes

    def _resolve_file_imports(
        self,
        file_res: ParsedFileResult,
        relationships: List[ExtractedRelationship]
    ) -> Dict[str, BoundSymbol]:
        """Resolves all imports for a single file and records IMPORTS edges."""
        scope: Dict[str, BoundSymbol] = {}
        source_file = file_res.relative_path
        source_file_id = f"file:{self.index.snapshot_id}:{source_file}"
        source_file_key = f"file:{source_file}"

        for imp in file_res.imports:
            canon_mod, is_local = self.module_resolver.resolve_import_module(source_file, imp.imported_module)
            canon_mod_str = canon_mod or imp.imported_module

            target_file = self.index.resolve_module_file(canon_mod_str) if is_local else None
            target_entity_id: Optional[str] = None
            target_symbol_key: Optional[str] = None

            if is_local and target_file:
                if imp.imported_symbol:
                    # from module import symbol
                    cls_target = self.index.get_class(target_file, imp.imported_symbol)
                    fn_target = self.index.get_function(target_file, imp.imported_symbol)

                    if cls_target:
                        target_entity_id = cls_target.entity_id
                        target_symbol_key = cls_target.symbol_key
                    elif fn_target:
                        target_entity_id = fn_target.entity_id
                        target_symbol_key = fn_target.symbol_key
                    else:
                        # Could be a submodule inside a package
                        submod_name = f"{canon_mod_str}.{imp.imported_symbol}"
                        submod_file = self.index.resolve_module_file(submod_name)
                        if submod_file:
                            target_entity_id = f"file:{self.index.snapshot_id}:{submod_file}"
                            target_symbol_key = f"file:{submod_file}"
                else:
                    # import module
                    target_entity_id = f"file:{self.index.snapshot_id}:{target_file}"
                    target_symbol_key = f"file:{target_file}"

            is_external = not is_local

            # Determine local bound name
            if imp.alias:
                bound_name = imp.alias
            elif imp.imported_symbol:
                bound_name = imp.imported_symbol
            else:
                # import a.b.c without alias binds the top-level name 'a' in python
                bound_name = imp.imported_module.split(".")[0]

            bound = BoundSymbol(
                local_name=bound_name,
                target_module=canon_mod_str,
                target_symbol=imp.imported_symbol,
                target_file=target_file,
                target_entity_id=target_entity_id,
                target_symbol_key=target_symbol_key or (f"external:{canon_mod_str}" if is_external else None),
                is_external=is_external
            )
            scope[bound_name] = bound

            # Synthesize IMPORTS relationship record
            rel_id = f"rel:{self.index.snapshot_id}:imports:{source_file}:{imp.start_line}:{bound_name}"
            status = ResolutionStatus.DETERMINISTIC if is_local else ResolutionStatus.UNRESOLVED_EXTERNAL

            rel = ExtractedRelationship(
                relationship_id=rel_id,
                source_entity_id=source_file_id,
                target_entity_id=target_entity_id,
                source_symbol_key=source_file_key,
                target_symbol_key=target_symbol_key or f"external:{canon_mod_str}",
                relationship_type=RelationshipType.IMPORTS,
                source_file=source_file,
                start_line=imp.start_line,
                end_line=imp.end_line,
                extraction_method="tree_sitter_ast",
                resolution_status=status,
                relationship_nature=RelationshipNature.DETERMINISTIC,
                snapshot_id=self.index.snapshot_id,
                confidence=1.0,
                metadata={
                    "imported_module": imp.imported_module,
                    "canonical_module": canon_mod_str,
                    "imported_symbol": imp.imported_symbol or "",
                    "alias": imp.alias or "",
                    "is_external": str(is_external)
                }
            )
            relationships.append(rel)

        return scope
