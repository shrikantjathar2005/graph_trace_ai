"""
AST entity attribute extractors for Python source code.

Extracts docstrings, decorators, parameters, return annotations,
and call types from Tree-sitter AST nodes.
"""

from typing import Optional, Tuple
from tree_sitter import Node


class PythonAttributeExtractor:
    """
    Utility helpers to extract granular attributes from Tree-sitter Python nodes.

    Why:
        Isolates node traversal heuristics and text decoding from higher-level visitors.
    """

    @staticmethod
    def extract_docstring(body_node: Optional[Node]) -> Optional[str]:
        """
        Extracts documentation string from the leading statement of a block.

        Args:
            body_node (Optional[Node]): The 'body' or 'block' node of a class or function.

        Returns:
            Optional[str]: Cleaned docstring content or None if not present.
        """
        if not body_node or body_node.named_child_count == 0:
            return None

        first_stmt = body_node.named_children[0]
        # In Python grammar, a docstring is an expression_statement containing a string
        if first_stmt.type == "expression_statement" and first_stmt.named_child_count > 0:
            child = first_stmt.named_children[0]
            if child.type == "string":
                raw = child.text.decode("utf-8", errors="replace")
                # Strip triple quotes (''' or """) or single quotes
                if raw.startswith(('"""', "'''")) and raw.endswith(('"""', "'''")) and len(raw) >= 6:
                    return raw[3:-3].strip()
                elif raw.startswith(('"', "'")) and raw.endswith(('"', "'")) and len(raw) >= 2:
                    return raw[1:-1].strip()
                return raw.strip()

        return None

    @staticmethod
    def extract_decorators(parent_or_decorated_node: Node) -> Tuple[str, ...]:
        """
        Extracts decorator strings preceding a class or function definition.

        Args:
            parent_or_decorated_node (Node): Either a 'decorated_definition' node or child.

        Returns:
            Tuple[str, ...]: Extracted decorator strings (e.g. ('@staticmethod', '@app.get("/items")')).
        """
        decorators = []
        if parent_or_decorated_node.type == "decorated_definition":
            for child in parent_or_decorated_node.named_children:
                if child.type == "decorator":
                    decorators.append(child.text.decode("utf-8", errors="replace").strip())
        return tuple(decorators)

    @staticmethod
    def extract_parameters(params_node: Optional[Node]) -> Tuple[str, ...]:
        """
        Extracts formatted parameter signatures from a parameters node.

        Args:
            params_node (Optional[Node]): The 'parameters' node of a function/method.

        Returns:
            Tuple[str, ...]: Parameter strings (e.g. ('self', 'url: str', 'timeout: int = 5')).
        """
        if not params_node:
            return tuple()

        params = []
        for child in params_node.named_children:
            # child types include: identifier, typed_parameter, default_parameter,
            # typed_default_parameter, list_splat_pattern (*args), dictionary_splat_pattern (**kwargs)
            if child.type not in (",", "(", ")"):
                param_text = child.text.decode("utf-8", errors="replace").strip()
                if param_text:
                    params.append(param_text)
        return tuple(params)

    @staticmethod
    def extract_return_annotation(fn_node: Node) -> Optional[str]:
        """
        Extracts the explicit return type annotation string from a function definition.

        Args:
            fn_node (Node): The 'function_definition' node.

        Returns:
            Optional[str]: Return type string or None if unannotated.
        """
        return_node = fn_node.child_by_field_name("return_type")
        if return_node:
            return return_node.text.decode("utf-8", errors="replace").strip()
        return None

    @staticmethod
    def classify_method_type(decorators: Tuple[str, ...], name: str) -> str:
        """
        Classifies method as instance, classmethod, staticmethod, or property.

        Args:
            decorators (Tuple[str, ...]): Applied decorators.
            name (str): Method name.

        Returns:
            str: "staticmethod", "classmethod", "property", or "instance".
        """
        deco_names = [d.lstrip("@").split("(")[0].strip() for d in decorators]
        if "staticmethod" in deco_names:
            return "staticmethod"
        if "classmethod" in deco_names:
            return "classmethod"
        if "property" in deco_names or any(d.endswith(".setter") or d.endswith(".deleter") for d in deco_names):
            return "property"
        return "instance"

    @staticmethod
    def classify_call_type(callee_node: Node) -> str:
        """
        Determines the syntactic nature of a call expression.

        Args:
            callee_node (Node): The node representing the callable being invoked.

        Returns:
            str: "direct", "attribute", "constructor", "nested", or "unknown".
        """
        if callee_node.type == "identifier":
            name = callee_node.text.decode("utf-8", errors="replace")
            # PascalCase heuristic for class constructors (e.g. MyClass(), User())
            if name and name[0].isupper() and not name.isupper():
                return "constructor"
            return "direct"

        if callee_node.type == "attribute":
            return "attribute"

        if callee_node.type == "call":
            return "nested"

        return "unknown"
