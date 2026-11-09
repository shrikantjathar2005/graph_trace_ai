"""
Class inheritance resolver.

Resolves class inheritance hierarchies (EXTENDS relationships) across local files
and imported base classes with strict provenance.
"""

from typing import Dict, List, Optional
from src.resolution.import_resolver import BoundSymbol
from src.resolution.models import (
    ExtractedRelationship,
    RelationshipNature,
    RelationshipType,
    ResolutionStatus,
)
from src.resolution.symbol_index import SymbolIndex


class InheritanceResolver:
    """
    Resolves class inheritance hierarchies across repository modules.

    Why:
        Creates deterministic EXTENDS edges in the Knowledge Graph connecting child
        classes to parent classes, supporting polymorphism and hierarchy analysis.
    """

    def __init__(self, index: SymbolIndex, file_scopes: Dict[str, Dict[str, BoundSymbol]]):
        """
        Initializes inheritance resolver.

        Args:
            index (SymbolIndex): Populated repository symbol index.
            file_scopes (Dict[str, Dict[str, BoundSymbol]]): Per-file imported symbols.
        """
        self.index = index
        self.file_scopes = file_scopes

    def resolve_all_inheritance(self) -> List[ExtractedRelationship]:
        """
        Resolves inheritance for all classes across all files in the snapshot.

        Returns:
            List[ExtractedRelationship]: Generated EXTENDS relationships.
        """
        relationships: List[ExtractedRelationship] = []

        for file_res in self.index.all_files:
            rel_path = file_res.relative_path
            scope = self.file_scopes.get(rel_path, {})

            for cls in file_res.classes:
                for parent_name in cls.parent_classes:
                    rel = self._resolve_single_inheritance(cls, parent_name, rel_path, scope)
                    relationships.append(rel)

        return relationships

    def _resolve_single_inheritance(
        self,
        cls,
        parent_name: str,
        rel_path: str,
        scope: Dict[str, BoundSymbol]
    ) -> ExtractedRelationship:
        """Resolves an individual class inheritance relationship."""
        rel_id = f"rel:{self.index.snapshot_id}:extends:{cls.name}:{parent_name}:{cls.start_line}"

        # 1. Check local file definitions
        local_target = self.index.get_class(rel_path, parent_name)
        if local_target:
            return ExtractedRelationship(
                relationship_id=rel_id,
                source_entity_id=cls.entity_id,
                target_entity_id=local_target.entity_id,
                source_symbol_key=cls.symbol_key,
                target_symbol_key=local_target.symbol_key,
                relationship_type=RelationshipType.EXTENDS,
                source_file=rel_path,
                start_line=cls.start_line,
                end_line=cls.end_line,
                extraction_method="tree_sitter_ast",
                resolution_status=ResolutionStatus.DETERMINISTIC,
                relationship_nature=RelationshipNature.DETERMINISTIC,
                snapshot_id=self.index.snapshot_id,
                confidence=1.0,
                metadata={"parent_name": parent_name, "resolution_type": "local_class"}
            )

        # 2. Check direct imported symbol (from module import ParentClass)
        if parent_name in scope:
            bound = scope[parent_name]
            if bound.target_file and bound.target_entity_id:
                return ExtractedRelationship(
                    relationship_id=rel_id,
                    source_entity_id=cls.entity_id,
                    target_entity_id=bound.target_entity_id,
                    source_symbol_key=cls.symbol_key,
                    target_symbol_key=bound.target_symbol_key,
                    relationship_type=RelationshipType.EXTENDS,
                    source_file=rel_path,
                    start_line=cls.start_line,
                    end_line=cls.end_line,
                    extraction_method="static_symbol_resolution",
                    resolution_status=ResolutionStatus.DETERMINISTIC,
                    relationship_nature=RelationshipNature.DETERMINISTIC,
                    snapshot_id=self.index.snapshot_id,
                    confidence=1.0,
                    metadata={"parent_name": parent_name, "resolution_type": "imported_symbol"}
                )
            elif bound.is_external:
                return ExtractedRelationship(
                    relationship_id=rel_id,
                    source_entity_id=cls.entity_id,
                    target_entity_id=None,
                    source_symbol_key=cls.symbol_key,
                    target_symbol_key=f"external:{bound.target_module}:{bound.target_symbol or parent_name}",
                    relationship_type=RelationshipType.EXTENDS,
                    source_file=rel_path,
                    start_line=cls.start_line,
                    end_line=cls.end_line,
                    extraction_method="static_symbol_resolution",
                    resolution_status=ResolutionStatus.UNRESOLVED_EXTERNAL,
                    relationship_nature=RelationshipNature.DETERMINISTIC,
                    snapshot_id=self.index.snapshot_id,
                    confidence=1.0,
                    metadata={"parent_name": parent_name, "resolution_type": "external_library"}
                )

        # 3. Check dotted imported module (e.g. models.BaseClass where import models)
        if "." in parent_name:
            mod_prefix, class_suffix = parent_name.split(".", 1)
            if mod_prefix in scope:
                bound = scope[mod_prefix]
                if bound.target_file:
                    target = self.index.get_class(bound.target_file, class_suffix)
                    if target:
                        return ExtractedRelationship(
                            relationship_id=rel_id,
                            source_entity_id=cls.entity_id,
                            target_entity_id=target.entity_id,
                            source_symbol_key=cls.symbol_key,
                            target_symbol_key=target.symbol_key,
                            relationship_type=RelationshipType.EXTENDS,
                            source_file=rel_path,
                            start_line=cls.start_line,
                            end_line=cls.end_line,
                            extraction_method="static_symbol_resolution",
                            resolution_status=ResolutionStatus.DETERMINISTIC,
                            relationship_nature=RelationshipNature.DETERMINISTIC,
                            snapshot_id=self.index.snapshot_id,
                            confidence=1.0,
                            metadata={"parent_name": parent_name, "resolution_type": "dotted_imported_class"}
                        )

        # 4. Fallback: unresolved external or unknown base class
        return ExtractedRelationship(
            relationship_id=rel_id,
            source_entity_id=cls.entity_id,
            target_entity_id=None,
            source_symbol_key=cls.symbol_key,
            target_symbol_key=f"unresolved:{parent_name}",
            relationship_type=RelationshipType.EXTENDS,
            source_file=rel_path,
            start_line=cls.start_line,
            end_line=cls.end_line,
            extraction_method="static_symbol_resolution",
            resolution_status=ResolutionStatus.UNRESOLVED_EXTERNAL,
            relationship_nature=RelationshipNature.DETERMINISTIC,
            snapshot_id=self.index.snapshot_id,
            confidence=0.5,
            metadata={"parent_name": parent_name, "resolution_type": "unresolved_base_class"}
        )
