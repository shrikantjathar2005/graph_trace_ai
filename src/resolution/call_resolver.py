"""
Call site resolution engine.

Applies conservative, deterministic rules to connect syntactic call sites to
their target functions, methods, and classes across the repository.
"""

from typing import Dict, List, Optional, Tuple
from src.parsers.models import ExtractedCallSite, ParsedFileResult
from src.resolution.import_resolver import BoundSymbol
from src.resolution.models import (
    ExtractedRelationship,
    RelationshipNature,
    RelationshipType,
    ResolutionStatus,
)
from src.resolution.symbol_index import SymbolIndex


class CallResolver:
    """
    Resolves syntactic call sites into evidence-backed CALLS relationships.

    Why:
        Creates auditable CALLS edges in the Knowledge Graph without guessing
        or inventing runtime dispatch links based merely on name matching.
    """

    def __init__(self, index: SymbolIndex, file_scopes: Dict[str, Dict[str, BoundSymbol]]):
        """
        Initializes call resolver.

        Args:
            index (SymbolIndex): Populated repository symbol index.
            file_scopes (Dict[str, Dict[str, BoundSymbol]]): Per-file imported symbols.
        """
        self.index = index
        self.file_scopes = file_scopes

    def resolve_all_calls(self) -> List[ExtractedRelationship]:
        """
        Processes call sites across all files in the repository snapshot.

        Returns:
            List[ExtractedRelationship]: Generated CALLS relationship records.
        """
        relationships: List[ExtractedRelationship] = []

        for file_res in self.index.all_files:
            rel_path = file_res.relative_path
            scope = self.file_scopes.get(rel_path, {})

            for call in file_res.call_sites:
                rel = self._resolve_single_call(call, rel_path, scope)
                relationships.append(rel)

        return relationships

    def _resolve_single_call(
        self,
        call: ExtractedCallSite,
        rel_path: str,
        scope: Dict[str, BoundSymbol]
    ) -> ExtractedRelationship:
        """Applies conservative resolution logic to an individual call site."""
        expr = call.called_expression
        caller = call.caller_qualified_name
        col_suffix = f":{call.start_column}" if call.start_column is not None else ""
        rel_id = f"rel:{self.index.snapshot_id}:calls:{rel_path}:{caller or 'module'}:{call.start_line}{col_suffix}:{expr}"

        # Determine origin source entity ID and symbol key
        source_id, source_key = self._resolve_caller_entity(rel_path, caller)

        # Check for parameter shadowing in caller scope
        is_shadowed = False
        if caller:
            caller_fn = self.index.get_function(rel_path, caller)
            if not caller_fn and "." in caller:
                class_q, m_name = caller.rsplit(".", 1)
                caller_fn = self.index.get_method(class_q, m_name)
            if caller_fn:
                param_names = {p.split(":")[0].split("=")[0].strip().lstrip("*") for p in caller_fn.parameters}
                if expr in param_names:
                    is_shadowed = True

        # 1. Handle self.method() or cls.method() within class context
        if expr.startswith(("self.", "cls.")) and caller and "." in caller:
            method_name = expr.split(".", 1)[1]
            enclosing_class_qualname = caller.rsplit(".", 1)[0]
            if ".<locals>" in enclosing_class_qualname:
                enclosing_class_qualname = enclosing_class_qualname.split(".<locals>")[0]

            # Look up method on the class directly
            target_method = self.index.get_method(enclosing_class_qualname, method_name)
            if target_method:
                return self._create_relationship(
                    rel_id=rel_id,
                    source_id=source_id,
                    target_id=target_method.entity_id,
                    source_key=source_key,
                    target_key=target_method.symbol_key,
                    call=call,
                    status=ResolutionStatus.DETERMINISTIC,
                    metadata={"call_type": "self_method", "enclosing_class": enclosing_class_qualname}
                )

            # Look up method in class inheritance hierarchy
            target_inherited = self._find_inherited_method(rel_path, enclosing_class_qualname, method_name, scope)
            if target_inherited:
                return self._create_relationship(
                    rel_id=rel_id,
                    source_id=source_id,
                    target_id=target_inherited.entity_id,
                    source_key=source_key,
                    target_key=target_inherited.symbol_key,
                    call=call,
                    status=ResolutionStatus.DETERMINISTIC,
                    metadata={"call_type": "inherited_method", "enclosing_class": enclosing_class_qualname}
                )

        # 2. Handle direct calls: func_name() or ClassName() (only if not shadowed by parameter)
        if not is_shadowed and call.call_type in ("direct", "constructor"):
            # Check local file definitions first
            local_fn = self.index.get_function(rel_path, expr)
            if local_fn:
                return self._create_relationship(
                    rel_id=rel_id,
                    source_id=source_id,
                    target_id=local_fn.entity_id,
                    source_key=source_key,
                    target_key=local_fn.symbol_key,
                    call=call,
                    status=ResolutionStatus.DETERMINISTIC,
                    metadata={"call_type": "local_function"}
                )

            local_cls = self.index.get_class(rel_path, expr)
            if local_cls:
                return self._create_relationship(
                    rel_id=rel_id,
                    source_id=source_id,
                    target_id=local_cls.entity_id,
                    source_key=source_key,
                    target_key=local_cls.symbol_key,
                    call=call,
                    status=ResolutionStatus.DETERMINISTIC,
                    metadata={"call_type": "local_class_constructor"}
                )

            # Check imported symbols (from module import func)
            if expr in scope:
                bound = scope[expr]
                if bound.target_file:
                    target_name = bound.target_symbol or expr
                    imp_fn = self.index.get_function(bound.target_file, target_name)
                    imp_cls = self.index.get_class(bound.target_file, target_name)

                    if imp_fn:
                        return self._create_relationship(
                            rel_id=rel_id,
                            source_id=source_id,
                            target_id=imp_fn.entity_id,
                            source_key=source_key,
                            target_key=imp_fn.symbol_key,
                            call=call,
                            status=ResolutionStatus.DETERMINISTIC,
                            metadata={"call_type": "imported_function", "source_module": bound.target_module}
                        )
                    elif imp_cls:
                        return self._create_relationship(
                            rel_id=rel_id,
                            source_id=source_id,
                            target_id=imp_cls.entity_id,
                            source_key=source_key,
                            target_key=imp_cls.symbol_key,
                            call=call,
                            status=ResolutionStatus.DETERMINISTIC,
                            metadata={"call_type": "imported_class_constructor", "source_module": bound.target_module}
                        )
                elif bound.is_external:
                    return self._create_relationship(
                        rel_id=rel_id,
                        source_id=source_id,
                        target_id=None,
                        source_key=source_key,
                        target_key=f"external:{bound.target_module}.{bound.target_symbol or expr}",
                        call=call,
                        status=ResolutionStatus.UNRESOLVED_EXTERNAL,
                        metadata={"call_type": "external_library_call", "module": bound.target_module}
                    )

        # 3. Handle attribute calls: module.func() (e.g. utils.add() where import utils)
        if call.call_type == "attribute" and "." in expr:
            parts = expr.split(".")
            if len(parts) == 2:
                mod_alias, member_name = parts
                if mod_alias in scope:
                    bound = scope[mod_alias]
                    if bound.target_file:
                        target_fn = self.index.get_function(bound.target_file, member_name)
                        target_cls = self.index.get_class(bound.target_file, member_name)
                        if target_fn:
                            return self._create_relationship(
                                rel_id=rel_id,
                                source_id=source_id,
                                target_id=target_fn.entity_id,
                                source_key=source_key,
                                target_key=target_fn.symbol_key,
                                call=call,
                                status=ResolutionStatus.DETERMINISTIC,
                                metadata={"call_type": "module_attribute_function"}
                            )
                        elif target_cls:
                            return self._create_relationship(
                                rel_id=rel_id,
                                source_id=source_id,
                                target_id=target_cls.entity_id,
                                source_key=source_key,
                                target_key=target_cls.symbol_key,
                                call=call,
                                status=ResolutionStatus.DETERMINISTIC,
                                metadata={"call_type": "module_attribute_constructor"}
                            )
                    elif bound.is_external:
                        return self._create_relationship(
                            rel_id=rel_id,
                            source_id=source_id,
                            target_id=None,
                            source_key=source_key,
                            target_key=f"external:{bound.target_module}.{member_name}",
                            call=call,
                            status=ResolutionStatus.UNRESOLVED_EXTERNAL,
                            metadata={"call_type": "external_attribute_call"}
                        )

        # 4. Fallback: Unresolved dynamic or ambiguous
        return self._create_relationship(
            rel_id=rel_id,
            source_id=source_id,
            target_id=None,
            source_key=source_key,
            target_key=f"unresolved:{expr}",
            call=call,
            status=ResolutionStatus.UNRESOLVED_DYNAMIC,
            metadata={"call_type": call.call_type, "raw_expr": expr, "is_shadowed": str(is_shadowed)}
        )

    def _resolve_caller_entity(self, rel_path: str, caller_qualname: Optional[str]) -> Tuple[str, str]:
        """Maps a caller scope string to its entity ID and symbol key."""
        if not caller_qualname:
            # Module-level call
            return f"file:{self.index.snapshot_id}:{rel_path}", f"file:{rel_path}"

        fn = self.index.get_function(rel_path, caller_qualname)
        if fn:
            return fn.entity_id, fn.symbol_key

        # Check if caller is a method
        if "." in caller_qualname:
            class_qual, method_name = caller_qualname.rsplit(".", 1)
            method = self.index.get_method(class_qual, method_name)
            if method:
                return method.entity_id, method.symbol_key

        return f"file:{self.index.snapshot_id}:{rel_path}", f"file:{rel_path}"

    def _find_inherited_method(
        self,
        rel_path: str,
        class_qualname: str,
        method_name: str,
        scope: Dict[str, BoundSymbol]
    ):
        """Walks base classes to find an inherited method definition."""
        cls = self.index.get_class(rel_path, class_qualname)
        if not cls:
            return None

        for parent_name in cls.parent_classes:
            # Check local file parent
            parent_cls = self.index.get_class(rel_path, parent_name)
            if not parent_cls and parent_name in scope:
                bound = scope[parent_name]
                if bound.target_file:
                    parent_cls = self.index.get_class(bound.target_file, bound.target_symbol or parent_name)

            if parent_cls:
                inherited = self.index.get_method(parent_cls.qualified_name, method_name)
                if inherited:
                    return inherited

        return None

    def _create_relationship(
        self,
        rel_id: str,
        source_id: str,
        target_id: Optional[str],
        source_key: str,
        target_key: Optional[str],
        call: ExtractedCallSite,
        status: ResolutionStatus,
        metadata: Dict[str, str]
    ) -> ExtractedRelationship:
        """Helper to instantiate an ExtractedRelationship for a call site."""
        confidence = 1.0 if status == ResolutionStatus.DETERMINISTIC else 0.5
        return ExtractedRelationship(
            relationship_id=rel_id,
            source_entity_id=source_id,
            target_entity_id=target_id,
            source_symbol_key=source_key,
            target_symbol_key=target_key,
            relationship_type=RelationshipType.CALLS,
            source_file=call.source_file,
            start_line=call.start_line,
            end_line=call.end_line,
            start_column=call.start_column,
            end_column=call.end_column,
            extraction_method="static_symbol_resolution",
            resolution_status=status,
            relationship_nature=RelationshipNature.DETERMINISTIC,
            snapshot_id=self.index.snapshot_id,
            confidence=confidence,
            metadata=metadata
        )
