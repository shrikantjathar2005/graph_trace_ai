"""
Java language parser package.
"""

from src.parsers.java.ast_parser import JavaAstParser
from src.parsers.java.identity import (
    build_canonical_parameter_key,
    build_java_class_id,
    build_java_class_symbol_key,
    build_java_method_id,
    build_java_method_symbol_key,
    normalize_type_to_canonical,
)

__all__ = [
    "JavaAstParser",
    "normalize_type_to_canonical",
    "build_canonical_parameter_key",
    "build_java_class_id",
    "build_java_class_symbol_key",
    "build_java_method_id",
    "build_java_method_symbol_key",
]
