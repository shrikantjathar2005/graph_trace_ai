"""
Snapshot-wide relationship builder orchestrator.

Integrates SymbolIndex, ImportResolver, InheritanceResolver, and CallResolver
to produce the complete, evidence-backed software relationship graph for a snapshot.
"""

from typing import List, Tuple
from src.parsers.models import RepositoryExtractionResult
from src.resolution.call_resolver import CallResolver
from src.resolution.import_resolver import ImportResolver
from src.resolution.inheritance_resolver import InheritanceResolver
from src.resolution.models import (
    ExtractedRelationship,
    RelationshipNature,
    RelationshipType,
    ResolutionStatus,
    ResolvedSnapshotGraph,
)
from src.resolution.symbol_index import SymbolIndex


class RelationshipBuilder:
    """
    Coordinates repository-wide entity resolution and synthesizes the resolved graph dataset.

    Why:
        Serves as the bridge between Member 1 (Artifact Intelligence) and Member 2 (Knowledge Graph Engine),
        converting parsed AST symbols into structured, typed, evidence-backed relationships.
    """

    def build_snapshot_graph(self, extraction: RepositoryExtractionResult) -> ResolvedSnapshotGraph:
        """
        Builds the complete relationship graph across an entire repository snapshot.

        Args:
            extraction (RepositoryExtractionResult): Raw AST extraction output from ParsingOrchestrator.

        Returns:
            ResolvedSnapshotGraph: Complete resolved relationships and symbol tables.
        """
        # 1. Build the repository-wide symbol index
        index = SymbolIndex(extraction)

        all_relationships: List[ExtractedRelationship] = []

        # 2. Synthesize structural relationships (CONTAINS, DEFINES, CONTAINS_METHOD)
        structural_rels = self._build_structural_relationships(index, extraction)
        all_relationships.extend(structural_rels)

        # 3. Resolve imports and build file scopes
        import_resolver = ImportResolver(index)
        import_rels, file_scopes = import_resolver.resolve_all_imports()
        all_relationships.extend(import_rels)

        # 4. Resolve class inheritance hierarchies (EXTENDS)
        inheritance_resolver = InheritanceResolver(index, file_scopes)
        extends_rels = inheritance_resolver.resolve_all_inheritance()
        all_relationships.extend(extends_rels)

        # 5. Resolve function/method call sites (CALLS)
        call_resolver = CallResolver(index, file_scopes)
        call_rels = call_resolver.resolve_all_calls()
        all_relationships.extend(call_rels)

        # Calculate counts
        deterministic_count = sum(
            1 for r in all_relationships if r.resolution_status == ResolutionStatus.DETERMINISTIC
        )
        unresolved_count = len(all_relationships) - deterministic_count

        total_nodes = (
            len(extraction.files)
            + extraction.total_classes
            + extraction.total_functions
            + extraction.total_methods
        )

        return ResolvedSnapshotGraph(
            snapshot_id=extraction.snapshot_id,
            repository_name=extraction.repository_name,
            total_nodes=total_nodes,
            total_relationships=len(all_relationships),
            deterministic_relationships_count=deterministic_count,
            unresolved_relationships_count=unresolved_count,
            relationships=tuple(all_relationships),
            symbol_table=index.symbol_table,
            extraction_result=extraction,
        )

    def _build_structural_relationships(
        self,
        index: SymbolIndex,
        extraction: RepositoryExtractionResult
    ) -> List[ExtractedRelationship]:
        """Synthesizes deterministic CONTAINS, DEFINES, and CONTAINS_METHOD edges."""
        rels: List[ExtractedRelationship] = []
        snapshot_id = extraction.snapshot_id
        snapshot_entity_id = f"snapshot:{snapshot_id}"
        snapshot_symbol_key = f"snapshot:{snapshot_id}"

        for file_res in extraction.files:
            rel_path = file_res.relative_path
            file_id = f"file:{snapshot_id}:{rel_path}"
            file_key = f"file:{rel_path}"

            # CONTAINS: Snapshot -> SourceFile
            rels.append(
                ExtractedRelationship(
                    relationship_id=f"rel:{snapshot_id}:contains:snapshot:{rel_path}",
                    source_entity_id=snapshot_entity_id,
                    target_entity_id=file_id,
                    source_symbol_key=snapshot_symbol_key,
                    target_symbol_key=file_key,
                    relationship_type=RelationshipType.CONTAINS,
                    source_file=rel_path,
                    start_line=1,
                    end_line=1,
                    extraction_method="ingestion_manifest",
                    resolution_status=ResolutionStatus.DETERMINISTIC,
                    relationship_nature=RelationshipNature.DETERMINISTIC,
                    snapshot_id=snapshot_id,
                    confidence=1.0,
                    metadata={"description": f"Snapshot contains file {rel_path}"}
                )
            )

            # DEFINES: SourceFile -> Class
            for cls in file_res.classes:
                rels.append(
                    ExtractedRelationship(
                        relationship_id=f"rel:{snapshot_id}:defines:{rel_path}:{cls.name}:{cls.start_line}",
                        source_entity_id=file_id,
                        target_entity_id=cls.entity_id,
                        source_symbol_key=file_key,
                        target_symbol_key=cls.symbol_key,
                        relationship_type=RelationshipType.DEFINES,
                        source_file=rel_path,
                        start_line=cls.start_line,
                        end_line=cls.end_line,
                        extraction_method="tree_sitter_ast",
                        resolution_status=ResolutionStatus.DETERMINISTIC,
                        relationship_nature=RelationshipNature.DETERMINISTIC,
                        snapshot_id=snapshot_id,
                        confidence=1.0,
                        metadata={"class_name": cls.name}
                    )
                )

            # DEFINES: SourceFile -> Function (standalone or nested)
            for fn in file_res.functions:
                rels.append(
                    ExtractedRelationship(
                        relationship_id=f"rel:{snapshot_id}:defines:{rel_path}:{fn.name}:{fn.start_line}",
                        source_entity_id=file_id,
                        target_entity_id=fn.entity_id,
                        source_symbol_key=file_key,
                        target_symbol_key=fn.symbol_key,
                        relationship_type=RelationshipType.DEFINES,
                        source_file=rel_path,
                        start_line=fn.start_line,
                        end_line=fn.end_line,
                        extraction_method="tree_sitter_ast",
                        resolution_status=ResolutionStatus.DETERMINISTIC,
                        relationship_nature=RelationshipNature.DETERMINISTIC,
                        snapshot_id=snapshot_id,
                        confidence=1.0,
                        metadata={"function_name": fn.name, "is_nested": str(fn.is_nested)}
                    )
                )

            # CONTAINS_METHOD: Class -> Method
            for method in file_res.methods:
                # Find enclosing class entity ID
                cls_entity = index.get_class(rel_path, method.class_qualified_name)
                if cls_entity:
                    rels.append(
                        ExtractedRelationship(
                            relationship_id=f"rel:{snapshot_id}:contains_method:{cls_entity.name}:{method.name}:{method.start_line}",
                            source_entity_id=cls_entity.entity_id,
                            target_entity_id=method.entity_id,
                            source_symbol_key=cls_entity.symbol_key,
                            target_symbol_key=method.symbol_key,
                            relationship_type=RelationshipType.CONTAINS_METHOD,
                            source_file=rel_path,
                            start_line=method.start_line,
                            end_line=method.end_line,
                            extraction_method="tree_sitter_ast",
                            resolution_status=ResolutionStatus.DETERMINISTIC,
                            relationship_nature=RelationshipNature.DETERMINISTIC,
                            snapshot_id=snapshot_id,
                            confidence=1.0,
                            metadata={"method_type": method.method_type}
                        )
                    )

        return rels
