"""
Unit tests for Java entity identity and canonical parameter normalization.
"""

from src.parsers.java.identity import (
    build_canonical_parameter_key,
    build_java_class_id,
    build_java_class_symbol_key,
    build_java_method_id,
    build_java_method_symbol_key,
    normalize_type_to_canonical,
)


def test_primitive_types_normalization():
    canon, is_v = normalize_type_to_canonical("int")
    assert canon == "int"
    assert is_v is False

    canon, is_v = normalize_type_to_canonical("boolean")
    assert canon == "boolean"
    assert is_v is False


def test_varargs_normalization_to_array():
    canon, is_v = normalize_type_to_canonical("String...")
    assert canon == "String[]"
    assert is_v is True

    canon, is_v = normalize_type_to_canonical("int...")
    assert canon == "int[]"
    assert is_v is True


def test_arrays_and_multidimensional_arrays():
    canon, is_v = normalize_type_to_canonical("String[]")
    assert canon == "String[]"
    assert is_v is False

    canon, is_v = normalize_type_to_canonical("int[][]")
    assert canon == "int[][]"
    assert is_v is False


def test_generic_type_erasure():
    canon, is_v = normalize_type_to_canonical("List<String>")
    assert canon == "List"
    assert is_v is False

    canon, is_v = normalize_type_to_canonical("Map<String, List<Integer>>")
    assert canon == "Map"
    assert is_v is False


def test_generic_type_variables_and_bounds():
    # Unbounded T erases to Object
    canon, is_v = normalize_type_to_canonical("T")
    assert canon == "Object"
    assert is_v is False

    # Bounded T extends Number erases to Number
    bounds = {"T": "Number"}
    canon, is_v = normalize_type_to_canonical("T", bounds)
    assert canon == "Number"
    assert is_v is False

    # Bounded array T[] extends Number[]
    canon, is_v = normalize_type_to_canonical("T[]", bounds)
    assert canon == "Number[]"
    assert is_v is False


def test_method_and_constructor_identities():
    snap = "snap-123"
    path = "src/main/java/com/app/Service.java"
    qualname = "com.app.Service"

    # Constructor
    param_key = build_canonical_parameter_key(["Context"])
    c_id = build_java_method_id(snap, path, qualname, "Service", param_key)
    c_sym = build_java_method_symbol_key(path, qualname, "Service", param_key)
    assert c_id == f"method:{snap}:{path}:{qualname}:Service(Context)"
    assert c_sym == f"method:{path}:{qualname}:Service(Context)"

    # Overloaded methods
    m1_key = build_canonical_parameter_key(["int"])
    m1_id = build_java_method_id(snap, path, qualname, "process", m1_key)

    m2_key = build_canonical_parameter_key(["String"])
    m2_id = build_java_method_id(snap, path, qualname, "process", m2_key)

    assert m1_id != m2_id
    assert m1_id == f"method:{snap}:{path}:{qualname}:process(int)"
    assert m2_id == f"method:{snap}:{path}:{qualname}:process(String)"


def test_duplicate_signature_collision_disambiguation():
    snap = "snap-1"
    path = "A.java"
    qualname = "A"
    param_key = "(int)"

    id0 = build_java_method_id(snap, path, qualname, "calc", param_key, disambiguation_index=None)
    id1 = build_java_method_id(snap, path, qualname, "calc", param_key, disambiguation_index=1)

    assert id0 == f"method:{snap}:{path}:{qualname}:calc(int)"
    assert id1 == f"method:{snap}:{path}:{qualname}:calc(int)#1"


def test_nested_class_identity():
    snap = "s1"
    path = "com/app/Outer.java"
    qualname = "com.app.Outer.Inner"

    cls_id = build_java_class_id(snap, path, qualname)
    sym_key = build_java_class_symbol_key(path, qualname)

    assert cls_id == f"class:{snap}:{path}:{qualname}"
    assert sym_key == f"class:{path}:{qualname}"
