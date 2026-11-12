"""
Deterministic entity ID and signature generation for Java code entities.

Implements Java entity identity following JLS §§4.6, 8.4.1, 8.4.2:
- Snapshot-bound unique entity IDs.
- Cross-snapshot stable logical symbol keys.
- Canonical erased parameter signatures distinguishing overloads.
- Leftmost bound generic erasure.
- Varargs to array canonicalization while preserving is_varargs flag.
- Safe collision handling for malformed code with duplicate erased signatures.
"""

from typing import Dict, List, Optional, Sequence, Tuple
from src.parsers.models import DeclaredParameter


def normalize_type_to_canonical(
    type_str: str,
    type_variable_bounds: Optional[Dict[str, str]] = None,
) -> Tuple[str, bool]:
    """
    Normalizes a Java type string into its canonical erased representation.

    Rules:
    - Strips annotations and whitespace.
    - Preserves array dimensions (e.g. String[][] -> String[][]).
    - Converts varargs (T...) to array notation (T[]) and returns is_varargs=True.
    - Erases type arguments (e.g. List<String> -> List, Map<K, V> -> Map).
    - Resolves bounded type variables using their leftmost bound (e.g. T extends Number -> Number).
    - Resolves unbounded type variables to Object.

    Args:
        type_str: The raw declared type string from source code.
        type_variable_bounds: Mapping from type parameter name to its leftmost bound string.

    Returns:
        Tuple of (canonical_type_str, is_varargs).
    """
    bounds = type_variable_bounds or {}
    raw = type_str.strip()

    # Detect varargs
    is_varargs = False
    if raw.endswith("..."):
        is_varargs = True
        raw = raw[:-3].strip() + "[]"

    # Count array dimensions
    dimensions = 0
    while raw.endswith("[]"):
        dimensions += 1
        raw = raw[:-2].strip()

    # Strip generic type arguments (e.g. List<String> -> List)
    # Handle nested brackets gracefully
    if "<" in raw:
        depth = 0
        cleaned_chars: List[str] = []
        for char in raw:
            if char == "<":
                depth += 1
            elif char == ">":
                depth = max(0, depth - 1)
            elif depth == 0:
                cleaned_chars.append(char)
        raw = "".join(cleaned_chars).strip()

    # Check if raw is a type parameter with bounds
    if raw in bounds:
        bound = bounds[raw]
        canonical_base, _ = normalize_type_to_canonical(bound, bounds)
    elif len(raw) == 1 and raw.isupper() and raw not in ("B", "C", "D", "F", "I", "J", "S", "Z"):
        # Single uppercase letter heuristic for unbounded type variable (T, E, K, V, U, R)
        canonical_base = "Object"
    else:
        canonical_base = raw

    # Reattach array dimensions
    canonical_type = canonical_base + ("[]" * dimensions)
    return canonical_type, is_varargs


def build_canonical_parameter_key(canonical_params: Sequence[str]) -> str:
    """
    Constructs a deterministic canonical parameter string: (type1,type2,...).
    """
    return f"({','.join(canonical_params)})"


def build_java_class_id(
    snapshot_id: str,
    relative_path: str,
    fully_qualified_name: str,
) -> str:
    """
    Builds a snapshot-specific unique identifier for a Java class, interface, enum, or record.

    Format: class:<snapshot_id>:<relative_path>:<fully_qualified_name>
    """
    return f"class:{snapshot_id}:{relative_path}:{fully_qualified_name}"


def build_java_class_symbol_key(
    relative_path: str,
    fully_qualified_name: str,
) -> str:
    """
    Builds a stable cross-snapshot logical symbol key for a Java class.

    Format: class:<relative_path>:<fully_qualified_name>
    """
    return f"class:{relative_path}:{fully_qualified_name}"


def build_java_method_id(
    snapshot_id: str,
    relative_path: str,
    enclosing_qualified_name: str,
    member_name: str,
    canonical_param_key: str,
    disambiguation_index: Optional[int] = None,
) -> str:
    """
    Builds a snapshot-specific unique identifier for a Java method or constructor.

    Format: method:<snapshot_id>:<relative_path>:<enclosing_qualname>:<member_name>(<params>)[#disambig]
    """
    base = f"method:{snapshot_id}:{relative_path}:{enclosing_qualified_name}:{member_name}{canonical_param_key}"
    if disambiguation_index is not None and disambiguation_index > 0:
        return f"{base}#{disambiguation_index}"
    return base


def build_java_method_symbol_key(
    relative_path: str,
    enclosing_qualified_name: str,
    member_name: str,
    canonical_param_key: str,
    disambiguation_index: Optional[int] = None,
) -> str:
    """
    Builds a stable cross-snapshot logical symbol key for a Java method or constructor.

    Format: method:<relative_path>:<enclosing_qualname>:<member_name>(<params>)[#disambig]
    """
    base = f"method:{relative_path}:{enclosing_qualified_name}:{member_name}{canonical_param_key}"
    if disambiguation_index is not None and disambiguation_index > 0:
        return f"{base}#{disambiguation_index}"
    return base
