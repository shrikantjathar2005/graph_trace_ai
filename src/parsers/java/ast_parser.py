"""
Tree-sitter Java AST Parser implementation for GraphTrace AI.

Parses Java source files (.java) into Tree-sitter Concrete Syntax Trees (CSTs)
and extracts structured Abstract Syntax Tree (AST) domain entities:
- Package declarations and imports (single, wildcard, static).
- Classes, interfaces, enums, records, and nested/inner types.
- Explicitly declared methods and constructors with canonical erased signatures.
- Fields and record components as structured metadata.
- Annotations with parsed literal, array, enum, and nested arguments.
- Syntactic method invocations and constructor calls (marked unresolved).
- Isolated per-file error handling with resilient 1-based source coordinates.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union
import tree_sitter
import tree_sitter_java

from src.parsers.base import LanguageParser
from src.parsers.models import (
    AnnotationArrayValue,
    AnnotationLiteralValue,
    DeclaredParameter,
    ExtractedAnnotation,
    ExtractedCallSite,
    ExtractedClass,
    ExtractedField,
    ExtractedImport,
    ExtractedMethod,
    ExtractedRecordComponent,
    ParsedFileResult,
    ParsingError,
)
from src.parsers.java.identity import (
    build_canonical_parameter_key,
    build_java_class_id,
    build_java_class_symbol_key,
    build_java_method_id,
    build_java_method_symbol_key,
    normalize_type_to_canonical,
)


def _find_first_child_of_type(node: tree_sitter.Node, type_name: str) -> Optional[tree_sitter.Node]:
    """Finds the first child matching the given node type."""
    for child in node.children:
        if child.type == type_name:
            return child
    return None


class JavaAstParser(LanguageParser):
    """
    Concrete Tree-sitter parser for Java source code.
    """

    def __init__(self):
        """Initializes the Tree-sitter Java grammar and parser instance."""
        self._language = tree_sitter.Language(tree_sitter_java.language())
        self._parser = tree_sitter.Parser(self._language)

    @property
    def language_name(self) -> str:
        """Returns the canonical language identifier."""
        return "java"

    def can_parse(self, relative_path: str) -> bool:
        """
        Determines if this parser handles the given file.

        Args:
            relative_path: Relative POSIX path within the repository.

        Returns:
            bool: True if file has a .java extension.
        """
        return relative_path.lower().endswith(".java")

    def parse_file(
        self,
        file_path: Path,
        relative_path: str,
        snapshot_id: str,
        sha256_hash: str,
    ) -> ParsedFileResult:
        """
        Parses a Java source file into structured AST entities.

        Args:
            file_path: Absolute path to the file on disk.
            relative_path: Relative path within repository snapshot.
            snapshot_id: Snapshot identifier for deterministic entity IDs.
            sha256_hash: Cryptographic SHA-256 digest from manifest.

        Returns:
            ParsedFileResult: Extracted classes, methods, imports, call sites, and errors.
        """
        if not file_path.exists() or not file_path.is_file():
            return ParsedFileResult(
                relative_path=relative_path,
                language="java",
                size_bytes=0,
                sha256_hash=sha256_hash,
                errors=(
                    ParsingError(
                        relative_path=relative_path,
                        error_type="io_error",
                        message=f"File not found on disk: {file_path}",
                    ),
                ),
            )

        try:
            raw_bytes = file_path.read_bytes()
        except OSError as exc:
            return ParsedFileResult(
                relative_path=relative_path,
                language="java",
                size_bytes=0,
                sha256_hash=sha256_hash,
                errors=(
                    ParsingError(
                        relative_path=relative_path,
                        error_type="io_error",
                        message=f"Failed to read file: {exc}",
                    ),
                ),
            )

        size_bytes = len(raw_bytes)
        if size_bytes == 0:
            return ParsedFileResult(
                relative_path=relative_path,
                language="java",
                size_bytes=0,
                sha256_hash=sha256_hash,
            )

        # Normalize encoding to UTF-8
        try:
            content_str = raw_bytes.decode("utf-8")
            content_bytes = raw_bytes
        except UnicodeDecodeError:
            content_str = raw_bytes.decode("utf-8", errors="replace")
            content_bytes = content_str.encode("utf-8")

        try:
            tree = self._parser.parse(content_bytes)
        except Exception as exc:
            return ParsedFileResult(
                relative_path=relative_path,
                language="java",
                size_bytes=size_bytes,
                sha256_hash=sha256_hash,
                errors=(
                    ParsingError(
                        relative_path=relative_path,
                        error_type="syntax_error",
                        message=f"Tree-sitter parse failure: {exc}",
                    ),
                ),
            )

        # Extract AST entities via visitor
        visitor = _JavaAstVisitor(
            snapshot_id=snapshot_id,
            relative_path=relative_path,
            source_lines=content_str.splitlines(),
        )
        visitor.visit(tree.root_node)

        return ParsedFileResult(
            relative_path=relative_path,
            language="java",
            size_bytes=size_bytes,
            sha256_hash=sha256_hash,
            classes=tuple(visitor.classes),
            functions=(),  # Java has no free functions
            methods=tuple(visitor.methods),
            imports=tuple(visitor.imports),
            call_sites=tuple(visitor.call_sites),
            errors=tuple(visitor.errors),
        )


class _JavaAstVisitor:
    """
    Internal AST visitor that traverses the Java Tree-sitter CST.
    """

    def __init__(self, snapshot_id: str, relative_path: str, source_lines: List[str]):
        self.snapshot_id = snapshot_id
        self.relative_path = relative_path
        self.source_lines = source_lines

        self.package_name: str = ""
        self.classes: List[ExtractedClass] = []
        self.methods: List[ExtractedMethod] = []
        self.imports: List[ExtractedImport] = []
        self.call_sites: List[ExtractedCallSite] = []
        self.errors: List[ParsingError] = []

        # Scope tracking
        self.class_scope_stack: List[str] = []
        self.method_scope_stack: List[str] = []
        self.type_bounds_stack: List[Dict[str, str]] = []

        # Overload signature collision tracking: (class_qualname, member_name, canonical_key) -> count
        self._erased_sig_counts: Dict[Tuple[str, str, str], int] = {}

    def visit(self, root_node: tree_sitter.Node) -> None:
        """Main entry point to walk the syntax tree."""
        self._check_node_errors(root_node)

        for child in root_node.children:
            if child.type == "package_declaration":
                self._visit_package(child)
            elif child.type == "import_declaration":
                self._visit_import(child)
            elif child.type in ("class_declaration", "interface_declaration", "enum_declaration", "record_declaration"):
                self._visit_type_declaration(child)

    def _check_node_errors(self, node: tree_sitter.Node) -> None:
        """Recursively checks for Tree-sitter ERROR nodes and non-fatal anomalies."""
        if node.type == "ERROR" or node.is_missing:
            start_row = node.start_point[0] + 1
            start_col = node.start_point[1]
            raw_text = node.text.decode("utf-8", errors="replace") if node.text else ""
            self.errors.append(
                ParsingError(
                    relative_path=self.relative_path,
                    error_type="syntax_error",
                    message=f"Java syntax error near '{raw_text[:30]}' at line {start_row}:{start_col}",
                    line_number=start_row,
                )
            )
        for child in node.children:
            self._check_node_errors(child)

    def _visit_package(self, node: tree_sitter.Node) -> None:
        """Extracts compilation-unit package declaration."""
        for child in node.children:
            if child.type in ("scoped_identifier", "identifier"):
                self.package_name = child.text.decode("utf-8")
                break

    def _visit_import(self, node: tree_sitter.Node) -> None:
        """Extracts an import declaration."""
        is_static = False
        is_wildcard = False
        import_path = ""
        imported_symbol = None

        for child in node.children:
            if child.type == "static":
                is_static = True
            elif child.type == "asterisk":
                is_wildcard = True
            elif child.type in ("scoped_identifier", "identifier"):
                import_path = child.text.decode("utf-8")

        if is_wildcard:
            imported_symbol = "*"
        elif "." in import_path:
            imported_module, imported_symbol = import_path.rsplit(".", 1)
        else:
            imported_module = import_path
            imported_symbol = None

        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1
        start_col = node.start_point[1]
        end_col = node.end_point[1]

        import_id = f"import:{self.snapshot_id}:{self.relative_path}:{start_line}:{start_col}"
        self.imports.append(
            ExtractedImport(
                entity_id=import_id,
                imported_module=import_path if is_wildcard else (import_path.rsplit(".", 1)[0] if "." in import_path else import_path),
                imported_symbol=imported_symbol,
                alias=None,
                is_from_import=False,
                start_line=start_line,
                end_line=end_line,
                start_column=start_col,
                end_column=end_col,
                is_static=is_static,
                is_wildcard=is_wildcard,
            )
        )

    def _visit_type_declaration(self, node: tree_sitter.Node) -> None:
        """Extracts a class, interface, enum, or record declaration."""
        kind_map = {
            "class_declaration": "class",
            "interface_declaration": "interface",
            "enum_declaration": "enum",
            "record_declaration": "record",
        }
        declaration_kind = kind_map.get(node.type, "class")

        name_node = node.child_by_field_name("name")
        simple_name = name_node.text.decode("utf-8") if name_node else "Anonymous"

        # Qualified name computation
        if self.class_scope_stack:
            qualified_name = f"{self.class_scope_stack[-1]}.{simple_name}"
        elif self.package_name:
            qualified_name = f"{self.package_name}.{simple_name}"
        else:
            qualified_name = simple_name

        self.class_scope_stack.append(qualified_name)

        # Modifiers & Annotations
        modifiers_node = _find_first_child_of_type(node, "modifiers")
        modifiers, annotations = self._extract_modifiers_and_annotations(modifiers_node)

        # Generic Type Parameters and Bounds
        type_params_node = _find_first_child_of_type(node, "type_parameters")
        type_params, bounds_dict = self._extract_type_parameters(type_params_node)
        # Merge bounds with parent scope bounds
        current_bounds = dict(self.type_bounds_stack[-1]) if self.type_bounds_stack else {}
        current_bounds.update(bounds_dict)
        self.type_bounds_stack.append(current_bounds)

        # Superclass & Interfaces
        parent_classes: List[str] = []
        implemented_interfaces: List[str] = []

        superclass_node = node.child_by_field_name("superclass") or _find_first_child_of_type(node, "superclass")
        if superclass_node:
            for child in superclass_node.children:
                if child.type not in ("extends", ","):
                    parent_classes.append(child.text.decode("utf-8"))

        interfaces_node = (
            node.child_by_field_name("interfaces")
            or _find_first_child_of_type(node, "super_interfaces")
            or _find_first_child_of_type(node, "extends_interfaces")
        )
        if interfaces_node:
            for child in interfaces_node.children:
                if child.type not in ("implements", "extends", ","):
                    if child.type == "type_list":
                        for tl_child in child.children:
                            if tl_child.type != ",":
                                implemented_interfaces.append(tl_child.text.decode("utf-8"))
                    else:
                        implemented_interfaces.append(child.text.decode("utf-8"))

        # Record components if record
        record_components: List[ExtractedRecordComponent] = []
        if declaration_kind == "record":
            params_node = node.child_by_field_name("parameters") or _find_first_child_of_type(node, "formal_parameters")
            if params_node:
                record_components.extend(self._extract_record_components(params_node))

        # Body inspection: fields, methods, constructors, nested classes
        body_node = node.child_by_field_name("body") or _find_first_child_of_type(
            node, "class_body"
        ) or _find_first_child_of_type(
            node, "interface_body"
        ) or _find_first_child_of_type(node, "enum_body")
        fields: List[ExtractedField] = []

        if body_node:
            for child in body_node.children:
                if child.type == "field_declaration":
                    fields.extend(self._extract_fields(child))
                elif child.type in ("method_declaration", "constructor_declaration"):
                    self._visit_method_or_constructor(child, qualified_name, simple_name)
                elif child.type in ("class_declaration", "interface_declaration", "enum_declaration", "record_declaration"):
                    self._visit_type_declaration(child)

        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1

        entity_id = build_java_class_id(self.snapshot_id, self.relative_path, qualified_name)
        symbol_key = build_java_class_symbol_key(self.relative_path, qualified_name)

        extracted_class = ExtractedClass(
            entity_id=entity_id,
            symbol_key=symbol_key,
            name=simple_name,
            qualified_name=qualified_name,
            parent_classes=tuple(parent_classes),
            decorators=(),  # Java uses annotations
            docstring=None,
            start_line=start_line,
            end_line=end_line,
            declaration_kind=declaration_kind,
            modifiers=tuple(modifiers),
            type_parameters=tuple(type_params),
            implemented_interfaces=tuple(implemented_interfaces),
            annotations=tuple(annotations),
            fields=tuple(fields),
            record_components=tuple(record_components),
        )
        self.classes.append(extracted_class)

        self.class_scope_stack.pop()
        self.type_bounds_stack.pop()

    def _visit_method_or_constructor(
        self,
        node: tree_sitter.Node,
        enclosing_class_qualname: str,
        enclosing_class_simple_name: str,
    ) -> None:
        """Extracts a method or constructor declaration."""
        is_constructor = (node.type == "constructor_declaration")
        name_node = node.child_by_field_name("name")
        member_name = name_node.text.decode("utf-8") if name_node else enclosing_class_simple_name

        # Method-level type parameters
        type_params_node = _find_first_child_of_type(node, "type_parameters")
        method_type_params, method_bounds = self._extract_type_parameters(type_params_node)
        active_bounds = dict(self.type_bounds_stack[-1]) if self.type_bounds_stack else {}
        active_bounds.update(method_bounds)

        # Modifiers and Annotations
        modifiers_node = _find_first_child_of_type(node, "modifiers")
        modifiers, annotations = self._extract_modifiers_and_annotations(modifiers_node)

        # Return type
        return_type = None
        if not is_constructor:
            type_node = node.child_by_field_name("type")
            if not type_node:
                for c in node.children:
                    if c.type in ("void_type", "type_identifier", "generic_type", "array_type", "integral_type", "boolean_type", "floating_point_type"):
                        type_node = c
                        break
            if type_node:
                return_type = type_node.text.decode("utf-8")

        # Parameters
        params_node = node.child_by_field_name("parameters") or _find_first_child_of_type(node, "formal_parameters")
        declared_params, canonical_param_types = self._extract_parameters(params_node, active_bounds)
        canonical_key = build_canonical_parameter_key(canonical_param_types)

        # Throws clause
        throws_list: List[str] = []
        throws_node = node.child_by_field_name("throws") or _find_first_child_of_type(node, "throws")
        if throws_node:
            for child in throws_node.children:
                if child.type not in ("throws", ","):
                    throws_list.append(child.text.decode("utf-8"))

        # Collision detection / disambiguation for malformed source with identical erased signatures
        sig_tuple = (enclosing_class_qualname, member_name, canonical_key)
        disambig_idx = self._erased_sig_counts.get(sig_tuple, 0)
        self._erased_sig_counts[sig_tuple] = disambig_idx + 1

        if disambig_idx > 0:
            start_row = node.start_point[0] + 1
            self.errors.append(
                ParsingError(
                    relative_path=self.relative_path,
                    error_type="syntax_error",
                    message=f"Duplicate erased method signature '{member_name}{canonical_key}' at line {start_row}",
                    line_number=start_row,
                )
            )

        entity_id = build_java_method_id(
            self.snapshot_id,
            self.relative_path,
            enclosing_class_qualname,
            member_name,
            canonical_key,
            disambiguation_index=disambig_idx if disambig_idx > 0 else None,
        )
        symbol_key = build_java_method_symbol_key(
            self.relative_path,
            enclosing_class_qualname,
            member_name,
            canonical_key,
            disambiguation_index=disambig_idx if disambig_idx > 0 else None,
        )

        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1

        method_type = "instance"
        if "static" in modifiers:
            method_type = "staticmethod"

        qualname = f"{enclosing_class_qualname}.{member_name}"

        extracted_method = ExtractedMethod(
            entity_id=entity_id,
            symbol_key=symbol_key,
            class_name=enclosing_class_simple_name,
            class_qualified_name=enclosing_class_qualname,
            name=member_name,
            qualified_name=qualname,
            parameters=tuple(f"{p.type_annotation} {p.name}" if p.type_annotation else p.name for p in declared_params),
            return_annotation=return_type,
            decorators=(),
            docstring=None,
            start_line=start_line,
            end_line=end_line,
            is_async=False,
            method_type=method_type,
            is_constructor=is_constructor,
            canonical_parameters=tuple(canonical_param_types),
            declared_parameters=tuple(declared_params),
            type_parameters=tuple(method_type_params),
            modifiers=tuple(modifiers),
            annotations=tuple(annotations),
            throws_declarations=tuple(throws_list),
            is_synthetic=False,
        )
        self.methods.append(extracted_method)

        # Inspect body for invocation sites
        self.method_scope_stack.append(qualname)
        body = node.child_by_field_name("body") or _find_first_child_of_type(
            node, "block"
        ) or _find_first_child_of_type(node, "constructor_body")
        if body:
            self._extract_invocations(body, qualname)
        self.method_scope_stack.pop()

    def _extract_parameters(
        self,
        params_node: Optional[tree_sitter.Node],
        active_bounds: Dict[str, str],
    ) -> Tuple[List[DeclaredParameter], List[str]]:
        """Extracts parameters from formal_parameters node."""
        if not params_node:
            return [], []

        declared_params: List[DeclaredParameter] = []
        canonical_types: List[str] = []

        for child in params_node.children:
            if child.type in ("formal_parameter", "spread_parameter"):
                p_mods_node = _find_first_child_of_type(child, "modifiers")
                p_mods, p_annots = self._extract_modifiers_and_annotations(p_mods_node)

                name_node = child.child_by_field_name("name")
                type_node = child.child_by_field_name("type")

                # Spread parameter (varargs) handling
                is_varargs = (child.type == "spread_parameter")
                if is_varargs and not type_node:
                    for sc in child.children:
                        if sc.type in ("type_identifier", "generic_type", "array_type", "scoped_type_identifier", "integral_type", "boolean_type", "floating_point_type"):
                            type_node = sc
                        elif sc.type == "variable_declarator":
                            name_node = sc

                if not type_node:
                    for sc in child.children:
                        if sc.type in ("integral_type", "boolean_type", "floating_point_type", "type_identifier", "generic_type", "array_type"):
                            type_node = sc
                            break

                param_name = name_node.text.decode("utf-8") if name_node else "param"
                raw_type = type_node.text.decode("utf-8") if type_node else "Object"
                if is_varargs and not raw_type.endswith("..."):
                    declared_type = f"{raw_type}..."
                else:
                    declared_type = raw_type

                canonical_type, inferred_varargs = normalize_type_to_canonical(declared_type, active_bounds)
                is_varargs_flag = is_varargs or inferred_varargs

                declared_params.append(
                    DeclaredParameter(
                        name=param_name,
                        type_annotation=declared_type,
                        canonical_type=canonical_type,
                        is_varargs=is_varargs_flag,
                        generic_bound=active_bounds.get(raw_type.rstrip(".[]")),
                        modifiers=tuple(p_mods),
                        annotations=tuple(p_annots),
                    )
                )
                canonical_types.append(canonical_type)

        return declared_params, canonical_types

    def _extract_record_components(self, params_node: tree_sitter.Node) -> List[ExtractedRecordComponent]:
        """Extracts components from record header formal_parameters."""
        components: List[ExtractedRecordComponent] = []
        for child in params_node.children:
            if child.type in ("formal_parameter", "record_component"):
                mods_node = _find_first_child_of_type(child, "modifiers")
                _, annots = self._extract_modifiers_and_annotations(mods_node)

                name_node = child.child_by_field_name("name")
                type_node = child.child_by_field_name("type")

                if not name_node or not type_node:
                    for sc in child.children:
                        if sc.type in ("integral_type", "boolean_type", "floating_point_type", "type_identifier", "generic_type", "array_type"):
                            type_node = sc
                        elif sc.type == "identifier":
                            name_node = sc

                c_name = name_node.text.decode("utf-8") if name_node else "component"
                c_type = type_node.text.decode("utf-8") if type_node else "Object"

                start_line = child.start_point[0] + 1
                end_line = child.end_point[0] + 1
                start_col = child.start_point[1]
                end_col = child.end_point[1]

                components.append(
                    ExtractedRecordComponent(
                        name=c_name,
                        type_annotation=c_type,
                        annotations=tuple(annots),
                        start_line=start_line,
                        end_line=end_line,
                        start_column=start_col,
                        end_column=end_col,
                    )
                )
        return components

    def _extract_fields(self, field_node: tree_sitter.Node) -> List[ExtractedField]:
        """Extracts fields from a field_declaration node."""
        mods_node = _find_first_child_of_type(field_node, "modifiers")
        modifiers, annotations = self._extract_modifiers_and_annotations(mods_node)

        type_node = field_node.child_by_field_name("type")
        if not type_node:
            for sc in field_node.children:
                if sc.type in ("integral_type", "boolean_type", "floating_point_type", "type_identifier", "generic_type", "array_type"):
                    type_node = sc
                    break
        declared_type = type_node.text.decode("utf-8") if type_node else None

        fields: List[ExtractedField] = []
        for child in field_node.children:
            if child.type == "variable_declarator":
                name_node = child.child_by_field_name("name")
                init_node = child.child_by_field_name("value")

                field_name = name_node.text.decode("utf-8") if name_node else "field"
                init_text = init_node.text.decode("utf-8") if init_node else None

                start_line = child.start_point[0] + 1
                end_line = child.end_point[0] + 1
                start_col = child.start_point[1]
                end_col = child.end_point[1]

                fields.append(
                    ExtractedField(
                        name=field_name,
                        type_annotation=declared_type,
                        modifiers=tuple(modifiers),
                        annotations=tuple(annotations),
                        initializer_text=init_text,
                        start_line=start_line,
                        end_line=end_line,
                        start_column=start_col,
                        end_column=end_col,
                    )
                )
        return fields

    def _extract_modifiers_and_annotations(
        self,
        modifiers_node: Optional[tree_sitter.Node],
    ) -> Tuple[List[str], List[ExtractedAnnotation]]:
        """Extracts modifiers and structured annotations from a modifiers node."""
        if not modifiers_node:
            return [], []

        modifiers: List[str] = []
        annotations: List[ExtractedAnnotation] = []

        for child in modifiers_node.children:
            if child.type in ("annotation", "marker_annotation"):
                annot = self._parse_annotation(child)
                if annot:
                    annotations.append(annot)
            elif child.type not in ("(", ")", ",", "@"):
                text = child.text.decode("utf-8")
                if text:
                    modifiers.append(text)

        return modifiers, annotations

    def _parse_annotation(self, node: tree_sitter.Node) -> Optional[ExtractedAnnotation]:
        """Parses an annotation or marker_annotation into ExtractedAnnotation."""
        name_node = node.child_by_field_name("name")
        simple_name = name_node.text.decode("utf-8") if name_node else ""
        raw_text = node.text.decode("utf-8")

        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1
        start_col = node.start_point[1]
        end_col = node.end_point[1]

        positional_args: List[Union[AnnotationLiteralValue, AnnotationArrayValue, ExtractedAnnotation]] = []
        named_args: List[Tuple[str, Union[AnnotationLiteralValue, AnnotationArrayValue, ExtractedAnnotation]]] = []

        args_node = node.child_by_field_name("arguments")
        if args_node:
            for child in args_node.children:
                if child.type == "element_value_pair":
                    key_node = child.child_by_field_name("key")
                    val_node = child.child_by_field_name("value")
                    key_str = key_node.text.decode("utf-8") if key_node else ""
                    val = self._parse_annotation_value(val_node)
                    if val is not None:
                        named_args.append((key_str, val))
                elif child.type not in ("(", ")", ","):
                    # Positional argument (e.g. @RequestMapping("/users"))
                    val = self._parse_annotation_value(child)
                    if val is not None:
                        positional_args.append(val)

        return ExtractedAnnotation(
            name=simple_name,
            qualified_name=None,  # Unresolved in M4.1.1
            resolution_status="unresolved",
            positional_arguments=tuple(positional_args),
            named_arguments=tuple(named_args),
            raw_text=raw_text,
            start_line=start_line,
            end_line=end_line,
            start_column=start_col,
            end_column=end_col,
        )

    def _parse_annotation_value(
        self,
        node: Optional[tree_sitter.Node],
    ) -> Optional[Union[AnnotationLiteralValue, AnnotationArrayValue, ExtractedAnnotation]]:
        """Parses an annotation argument value into its structured immutable model."""
        if not node:
            return None

        if node.type in ("annotation", "marker_annotation"):
            return self._parse_annotation(node)

        if node.type == "element_value_array_initializer":
            elements: List[Union[AnnotationLiteralValue, AnnotationArrayValue, ExtractedAnnotation]] = []
            for child in node.children:
                if child.type not in ("{", "}", ","):
                    elem = self._parse_annotation_value(child)
                    if elem is not None:
                        elements.append(elem)
            return AnnotationArrayValue(elements=tuple(elements))

        raw = node.text.decode("utf-8")
        if node.type == "string_literal":
            val = raw[1:-1] if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"' else raw
            return AnnotationLiteralValue(kind="string", value=val, raw_text=raw)

        if node.type in ("decimal_integer_literal", "hex_integer_literal"):
            try:
                val = int(raw.rstrip("lL"), 0)
            except ValueError:
                val = raw
            return AnnotationLiteralValue(kind="int", value=val, raw_text=raw)

        if node.type in ("decimal_floating_point_literal", "hex_floating_point_literal"):
            try:
                val = float(raw.rstrip("fFdD"))
            except ValueError:
                val = raw
            return AnnotationLiteralValue(kind="float", value=val, raw_text=raw)

        if node.type in ("true", "false"):
            return AnnotationLiteralValue(kind="boolean", value=(raw == "true"), raw_text=raw)

        if node.type == "class_literal":
            return AnnotationLiteralValue(kind="class_literal", value=raw, raw_text=raw)

        if node.type == "field_access":
            return AnnotationLiteralValue(kind="enum", value=raw, raw_text=raw)

        return AnnotationLiteralValue(kind="string", value=raw, raw_text=raw)

    def _extract_type_parameters(
        self,
        type_params_node: Optional[tree_sitter.Node],
    ) -> Tuple[List[str], Dict[str, str]]:
        """Extracts generic type parameters and bounds mapping."""
        if not type_params_node:
            return [], {}

        params: List[str] = []
        bounds: Dict[str, str] = {}

        for child in type_params_node.children:
            if child.type == "type_parameter":
                param_text = child.text.decode("utf-8")
                params.append(param_text)

                name_node = child.child_by_field_name("name")
                if not name_node:
                    for sc in child.children:
                        if sc.type in ("type_identifier", "identifier"):
                            name_node = sc
                            break

                param_name = name_node.text.decode("utf-8") if name_node else child.children[0].text.decode("utf-8")

                bound_node = child.child_by_field_name("bound") or _find_first_child_of_type(child, "type_bound")
                if bound_node:
                    for bc in bound_node.children:
                        if bc.type not in ("extends", "&", ","):
                            bounds[param_name] = bc.text.decode("utf-8")
                            break

        return params, bounds

    def _extract_invocations(self, block_node: tree_sitter.Node, caller_scope: str) -> None:
        """Recursively walks a block to extract syntactic method invocations and constructor calls."""
        for child in block_node.children:
            if child.type == "method_invocation":
                self._record_method_invocation(child, caller_scope)
            elif child.type == "object_creation_expression":
                self._record_object_creation(child, caller_scope)
            elif child.type not in ("class_declaration", "interface_declaration", "enum_declaration", "record_declaration"):
                self._extract_invocations(child, caller_scope)

    def _record_method_invocation(self, node: tree_sitter.Node, caller_scope: str) -> None:
        """Records a method_invocation as an ExtractedCallSite."""
        name_node = node.child_by_field_name("name")
        object_node = node.child_by_field_name("object")
        args_node = node.child_by_field_name("arguments") or _find_first_child_of_type(node, "argument_list")

        method_name = name_node.text.decode("utf-8") if name_node else "unknown"
        receiver_expr = object_node.text.decode("utf-8") if object_node else None

        arg_count = 0
        if args_node:
            arg_count = len([c for c in args_node.children if c.type not in ("(", ")", ",")])

        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1
        start_col = node.start_point[1]
        end_col = node.end_point[1]

        call_id = f"call:{self.snapshot_id}:{self.relative_path}:{start_line}:{start_col}"
        self.call_sites.append(
            ExtractedCallSite(
                entity_id=call_id,
                caller_qualified_name=caller_scope,
                called_expression=node.text.decode("utf-8"),
                call_type="attribute" if receiver_expr else "direct",
                source_file=self.relative_path,
                start_line=start_line,
                end_line=end_line,
                start_column=start_col,
                end_column=end_col,
                resolution_status="unresolved",
                resolved_target=None,
                method_name=method_name,
                receiver_expression=receiver_expr,
                argument_count=arg_count,
            )
        )

    def _record_object_creation(self, node: tree_sitter.Node, caller_scope: str) -> None:
        """Records an object_creation_expression as an ExtractedCallSite."""
        type_node = node.child_by_field_name("type")
        args_node = node.child_by_field_name("arguments") or _find_first_child_of_type(node, "argument_list")

        class_name = type_node.text.decode("utf-8") if type_node else "unknown"

        arg_count = 0
        if args_node:
            arg_count = len([c for c in args_node.children if c.type not in ("(", ")", ",")])

        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1
        start_col = node.start_point[1]
        end_col = node.end_point[1]

        call_id = f"call:{self.snapshot_id}:{self.relative_path}:{start_line}:{start_col}"
        self.call_sites.append(
            ExtractedCallSite(
                entity_id=call_id,
                caller_qualified_name=caller_scope,
                called_expression=node.text.decode("utf-8"),
                call_type="constructor",
                source_file=self.relative_path,
                start_line=start_line,
                end_line=end_line,
                start_column=start_col,
                end_column=end_col,
                resolution_status="unresolved",
                resolved_target=None,
                method_name=class_name,
                receiver_expression=None,
                argument_count=arg_count,
            )
        )
