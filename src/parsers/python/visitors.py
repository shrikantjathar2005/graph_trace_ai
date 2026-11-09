"""
CST Visitor for Python source trees using Tree-sitter.

Traverses concrete syntax tree (CST) nodes, tracks lexical scope hierarchies,
and constructs domain AST entities for classes, functions, methods, imports,
and syntactic call sites.
"""

from typing import Dict, List, Optional, Set, Tuple
from tree_sitter import Node

from src.parsers.models import (
    ExtractedCallSite,
    ExtractedClass,
    ExtractedFunction,
    ExtractedImport,
    ExtractedMethod,
    ParsingError,
)
from src.parsers.python.extractors import PythonAttributeExtractor


class PythonAstVisitor:
    """
    Stateful syntax tree visitor for Python AST entity extraction from Tree-sitter CSTs.

    Why:
        Encapsulates lexical scope resolution, accurate 1-indexed inclusive coordinate
        conversion, and deterministic entity identification distinguishing snapshot-specific
        IDs from stable logical symbol keys.
    """

    def __init__(self, snapshot_id: str, relative_path: str):
        """
        Initializes visitor for a specific source file snapshot.

        Args:
            snapshot_id (str): Unique repository snapshot identifier.
            relative_path (str): Relative POSIX file path.
        """
        self.snapshot_id = snapshot_id
        self.relative_path = relative_path

        # Extracted entity collections
        self.classes: List[ExtractedClass] = []
        self.functions: List[ExtractedFunction] = []
        self.methods: List[ExtractedMethod] = []
        self.imports: List[ExtractedImport] = []
        self.call_sites: List[ExtractedCallSite] = []
        self.errors: List[ParsingError] = []

        # Scope stack: entries are (scope_kind, scope_name)
        # where scope_kind is 'class', 'method', or 'function'
        self._scope_stack: List[Tuple[str, str]] = []
        self._class_stack: List[str] = []

        # Parameter shadowing tracking: caller_qualname -> set of parameter names
        self._caller_parameters: Dict[str, Set[str]] = {}
        self._local_symbol_ids: Set[str] = set()

    def visit(self, root_node: Node) -> None:
        """
        Starts recursive traversal of the Tree-sitter CST from the root node.

        Args:
            root_node (Node): Tree-sitter root 'module' node.
        """
        self._traverse(root_node)
        self._resolve_local_calls()

    def _traverse(self, node: Node) -> None:
        """Recursively walks CST nodes, dispatching to specific semantic handlers."""
        # Check for syntax errors reported by Tree-sitter CST
        if node.is_error or node.type == "ERROR":
            self.errors.append(
                ParsingError(
                    relative_path=self.relative_path,
                    error_type="syntax_error",
                    message=f"Tree-sitter detected syntax error: '{node.text.decode('utf-8', errors='replace')[:80]}'",
                    line_number=node.start_point.row + 1
                )
            )

        if node.type == "decorated_definition":
            self._handle_decorated_definition(node)
            return

        elif node.type == "class_definition":
            self._handle_class_definition(node, decorators=())
            return

        elif node.type == "function_definition":
            self._handle_function_definition(node, decorators=())
            return

        elif node.type == "import_statement":
            self._handle_import_statement(node)

        elif node.type == "import_from_statement":
            self._handle_import_from_statement(node)

        elif node.type == "call":
            self._handle_call(node)

        # Continue traversing child nodes
        for child in node.children:
            self._traverse(child)

    def _calculate_line_span(self, node: Node, start_line_override: Optional[int] = None) -> Tuple[int, int]:
        """
        Converts Tree-sitter 0-indexed row coordinates into accurate 1-indexed inclusive line ranges.

        Why:
            If a node ends at column 0 of a newline, the actual content ended on the preceding row.
        """
        start_line = start_line_override if start_line_override is not None else (node.start_point.row + 1)
        end_row = node.end_point.row
        end_col = node.end_point.column

        if end_col == 0 and end_row > node.start_point.row:
            end_line = end_row
        else:
            end_line = end_row + 1

        return start_line, max(start_line, end_line)

    def _handle_decorated_definition(self, node: Node) -> None:
        """Handles decorated_definition wrapper by extracting decorators and routing to inner definition."""
        decorators = PythonAttributeExtractor.extract_decorators(node)
        span_start_line = node.start_point.row + 1

        for child in node.named_children:
            if child.type == "class_definition":
                self._handle_class_definition(child, decorators=decorators, start_line=span_start_line)
                return
            elif child.type == "function_definition":
                self._handle_function_definition(child, decorators=decorators, start_line=span_start_line)
                return

        for child in node.children:
            self._traverse(child)

    def _handle_class_definition(
        self,
        node: Node,
        decorators: Tuple[str, ...],
        start_line: Optional[int] = None
    ) -> None:
        """Extracts class metadata, calculates qualified name, pushes scope, and traverses body."""
        name_node = node.child_by_field_name("name")
        if not name_node:
            return

        class_name = name_node.text.decode("utf-8", errors="replace").strip()

        # Build qualified name considering enclosing classes or functions
        if self._scope_stack:
            parent_kind, parent_name = self._scope_stack[-1]
            parent_qualname = self._current_scope_qualname()
            if parent_kind in ("function", "method"):
                qualified_name = f"{parent_qualname}.<locals>.{class_name}"
            else:
                qualified_name = f"{parent_qualname}.{class_name}"
        else:
            qualified_name = class_name

        # Extract superclasses (inheritance)
        parent_classes = []
        superclasses_node = node.child_by_field_name("superclasses")
        if superclasses_node:
            for child in superclasses_node.named_children:
                if child.type not in (",", "(", ")"):
                    parent_classes.append(child.text.decode("utf-8", errors="replace").strip())

        # Extract docstring
        body_node = node.child_by_field_name("body")
        docstring = PythonAttributeExtractor.extract_docstring(body_node)

        final_start_line, end_line = self._calculate_line_span(node, start_line)

        # Snapshot-specific ID vs stable logical symbol key
        entity_id = f"class:{self.snapshot_id}:{self.relative_path}:{qualified_name}"
        symbol_key = f"class:{self.relative_path}:{qualified_name}"
        self._local_symbol_ids.add(qualified_name)
        self._local_symbol_ids.add(class_name)

        extracted_class = ExtractedClass(
            entity_id=entity_id,
            symbol_key=symbol_key,
            name=class_name,
            qualified_name=qualified_name,
            parent_classes=tuple(parent_classes),
            decorators=decorators,
            docstring=docstring,
            start_line=final_start_line,
            end_line=end_line
        )
        self.classes.append(extracted_class)

        # Push scope
        self._class_stack.append(class_name)
        self._scope_stack.append(("class", class_name))

        if body_node:
            for child in body_node.children:
                self._traverse(child)

        self._scope_stack.pop()
        self._class_stack.pop()

    def _handle_function_definition(
        self,
        node: Node,
        decorators: Tuple[str, ...],
        start_line: Optional[int] = None
    ) -> None:
        """
        Extracts function or class method metadata.

        Crucial distinction:
            Only functions whose immediate enclosing scope is a class are ExtractedMethods.
            Functions nested inside a method or function are ExtractedFunctions with is_nested=True.
        """
        name_node = node.child_by_field_name("name")
        if not name_node:
            return

        func_name = name_node.text.decode("utf-8", errors="replace").strip()
        is_async = any(c.type == "async" for c in node.children)

        # Extract parameters and return annotation
        params_node = node.child_by_field_name("parameters")
        parameters = PythonAttributeExtractor.extract_parameters(params_node)
        return_annotation = PythonAttributeExtractor.extract_return_annotation(node)

        # Extract docstring
        body_node = node.child_by_field_name("body")
        docstring = PythonAttributeExtractor.extract_docstring(body_node)

        final_start_line, end_line = self._calculate_line_span(node, start_line)

        # Determine if immediately enclosed by a class
        immediate_parent_is_class = bool(self._scope_stack and self._scope_stack[-1][0] == "class")

        if immediate_parent_is_class:
            # Direct class method
            class_name = self._class_stack[-1]
            class_qualname = self._current_class_qualname()
            qualified_name = f"{class_qualname}.{func_name}"
            method_type = PythonAttributeExtractor.classify_method_type(decorators, func_name)

            entity_id = f"method:{self.snapshot_id}:{self.relative_path}:{class_qualname}:{func_name}"
            symbol_key = f"method:{self.relative_path}:{class_qualname}:{func_name}"
            self._local_symbol_ids.add(qualified_name)
            self._local_symbol_ids.add(func_name)

            extracted_method = ExtractedMethod(
                entity_id=entity_id,
                symbol_key=symbol_key,
                class_name=class_name,
                class_qualified_name=class_qualname,
                name=func_name,
                qualified_name=qualified_name,
                parameters=parameters,
                return_annotation=return_annotation,
                decorators=decorators,
                docstring=docstring,
                start_line=final_start_line,
                end_line=end_line,
                is_async=is_async,
                method_type=method_type
            )
            self.methods.append(extracted_method)
            scope_entry = ("method", func_name)

        else:
            # Standalone function or nested function inside a method/function
            is_nested = len(self._scope_stack) > 0
            if is_nested:
                parent_qualname = self._current_scope_qualname()
                qualified_name = f"{parent_qualname}.<locals>.{func_name}"
            else:
                qualified_name = func_name

            entity_id = f"func:{self.snapshot_id}:{self.relative_path}:{qualified_name}"
            symbol_key = f"func:{self.relative_path}:{qualified_name}"
            self._local_symbol_ids.add(qualified_name)
            self._local_symbol_ids.add(func_name)

            extracted_function = ExtractedFunction(
                entity_id=entity_id,
                symbol_key=symbol_key,
                name=func_name,
                qualified_name=qualified_name,
                parameters=parameters,
                return_annotation=return_annotation,
                decorators=decorators,
                docstring=docstring,
                start_line=final_start_line,
                end_line=end_line,
                is_async=is_async,
                is_nested=is_nested
            )
            self.functions.append(extracted_function)
            scope_entry = ("function", func_name)

        # Track parameter names for shadow resolution checks
        raw_param_names = {p.split(":")[0].split("=")[0].strip().lstrip("*") for p in parameters if p}
        self._caller_parameters[qualified_name] = raw_param_names

        # Push scope and traverse body
        self._scope_stack.append(scope_entry)
        if body_node:
            for child in body_node.children:
                self._traverse(child)
        self._scope_stack.pop()

    def _handle_import_statement(self, node: Node) -> None:
        """Extracts standard 'import a, b as c' statements."""
        start_line, end_line = self._calculate_line_span(node)

        for child in node.named_children:
            if child.type == "dotted_name":
                mod_name = child.text.decode("utf-8", errors="replace").strip()
                entity_id = f"import:{self.snapshot_id}:{self.relative_path}:{start_line}:{mod_name}"
                self.imports.append(
                    ExtractedImport(
                        entity_id=entity_id,
                        imported_module=mod_name,
                        imported_symbol=None,
                        alias=None,
                        is_from_import=False,
                        start_line=start_line,
                        end_line=end_line
                    )
                )
            elif child.type == "aliased_import":
                name_node = child.child_by_field_name("name")
                alias_node = child.child_by_field_name("alias")
                if name_node and alias_node:
                    mod_name = name_node.text.decode("utf-8", errors="replace").strip()
                    alias = alias_node.text.decode("utf-8", errors="replace").strip()
                    entity_id = f"import:{self.snapshot_id}:{self.relative_path}:{start_line}:{mod_name}:{alias}"
                    self.imports.append(
                        ExtractedImport(
                            entity_id=entity_id,
                            imported_module=mod_name,
                            imported_symbol=None,
                            alias=alias,
                            is_from_import=False,
                            start_line=start_line,
                            end_line=end_line
                        )
                    )

    def _handle_import_from_statement(self, node: Node) -> None:
        """Extracts 'from module import symbol as alias' statements."""
        start_line, end_line = self._calculate_line_span(node)

        module_name_node = node.child_by_field_name("module_name")
        module_name = module_name_node.text.decode("utf-8", errors="replace").strip() if module_name_node else "."

        for child in node.named_children:
            if child == module_name_node:
                continue

            if child.type == "dotted_name":
                sym_name = child.text.decode("utf-8", errors="replace").strip()
                entity_id = f"import:{self.snapshot_id}:{self.relative_path}:{start_line}:{module_name}:{sym_name}"
                self.imports.append(
                    ExtractedImport(
                        entity_id=entity_id,
                        imported_module=module_name,
                        imported_symbol=sym_name,
                        alias=None,
                        is_from_import=True,
                        start_line=start_line,
                        end_line=end_line
                    )
                )
            elif child.type == "aliased_import":
                name_node = child.child_by_field_name("name")
                alias_node = child.child_by_field_name("alias")
                if name_node and alias_node:
                    sym_name = name_node.text.decode("utf-8", errors="replace").strip()
                    alias = alias_node.text.decode("utf-8", errors="replace").strip()
                    entity_id = f"import:{self.snapshot_id}:{self.relative_path}:{start_line}:{module_name}:{sym_name}:{alias}"
                    self.imports.append(
                        ExtractedImport(
                            entity_id=entity_id,
                            imported_module=module_name,
                            imported_symbol=sym_name,
                            alias=alias,
                            is_from_import=True,
                            start_line=start_line,
                            end_line=end_line
                        )
                    )

    def _handle_call(self, node: Node) -> None:
        """Extracts syntactic invocation / call site expression."""
        function_node = node.child_by_field_name("function")
        if not function_node:
            return

        called_expr = function_node.text.decode("utf-8", errors="replace").strip()
        call_type = PythonAttributeExtractor.classify_call_type(function_node)
        start_line, end_line = self._calculate_line_span(node)
        start_col = node.start_point.column
        end_col = node.end_point.column

        caller_qualname = self._current_scope_qualname() if self._scope_stack else None
        caller_str = caller_qualname or "<module>"

        entity_id = f"call:{self.snapshot_id}:{self.relative_path}:{caller_str}:{start_line}:{start_col}:{called_expr}"

        call_site = ExtractedCallSite(
            entity_id=entity_id,
            caller_qualified_name=caller_qualname,
            called_expression=called_expr,
            call_type=call_type,
            source_file=self.relative_path,
            start_line=start_line,
            end_line=end_line,
            start_column=start_col,
            end_column=end_col,
            resolution_status="unresolved",
            resolved_target=None
        )
        self.call_sites.append(call_site)

    def _current_scope_qualname(self) -> str:
        """Reconstructs the current qualified scope string from the scope stack."""
        parts = []
        for kind, name in self._scope_stack:
            if kind in ("function", "method") and parts and parts[-1] != "<locals>":
                # Check if immediately preceded by another function/method
                parts.append(name)
            else:
                parts.append(name)
        return ".".join(parts)

    def _current_class_qualname(self) -> str:
        """Reconstructs the qualified name of the enclosing class hierarchy."""
        return ".".join(self._class_stack)

    def _resolve_local_calls(self) -> None:
        """
        Attempts local syntactic symbol resolution for call sites in the same file.

        Why:
            Where a target can be resolved confidently using available local symbol definitions
            in the file, record it.
            Guards against parameter shadowing: if the called expression matches a parameter
            in the caller's scope, it is NOT resolved to a module symbol.
        """
        resolved_list = []
        for call in self.call_sites:
            expr = call.called_expression
            caller = call.caller_qualified_name

            # Check for parameter shadowing
            caller_params = self._caller_parameters.get(caller or "", set())
            is_shadowed = expr in caller_params

            if not is_shadowed and expr in self._local_symbol_ids and call.call_type in ("direct", "constructor"):
                resolved_call = call.model_copy(
                    update={
                        "resolution_status": "resolved_local",
                        "resolved_target": f"symbol:{self.snapshot_id}:{self.relative_path}:{expr}"
                    }
                )
                resolved_list.append(resolved_call)
            else:
                resolved_list.append(call)

        self.call_sites = resolved_list
