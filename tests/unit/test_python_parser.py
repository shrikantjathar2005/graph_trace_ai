"""
Unit tests for Tree-sitter Python AST Parser.

Verifies extraction accuracy for classes, inheritance, method types,
async functions, nested functions, decorators, parameters, type annotations,
imports, call sites, coordinates, unicode support, and syntax error resilience.
"""

from pathlib import Path
import pytest

from src.parsers.python.parser import PythonAstParser


@pytest.fixture
def parser() -> PythonAstParser:
    return PythonAstParser()


class TestPythonAstParser:
    """Verifies granular Python AST extraction against language features."""

    def test_basic_class_and_docstring(self, parser: PythonAstParser, tmp_path: Path):
        code = '''"""Module docstring."""

class UserService:
    """Service handling user operations."""
    def __init__(self, db_url: str):
        self.db_url = db_url
'''
        file_path = tmp_path / "user_service.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "user_service.py", "snap1", "hash1")

        assert len(result.classes) == 1
        cls = result.classes[0]
        assert cls.name == "UserService"
        assert cls.qualified_name == "UserService"
        assert cls.docstring == "Service handling user operations."
        assert cls.start_line == 3
        assert cls.end_line == 6

        assert len(result.methods) == 1
        m = result.methods[0]
        assert m.name == "__init__"
        assert m.class_name == "UserService"
        assert m.parameters == ("self", "db_url: str")
        assert m.start_line == 5
        assert m.end_line == 6

    def test_class_inheritance_and_decorators(self, parser: PythonAstParser, tmp_path: Path):
        code = '''@dataclass
@custom_decorator(param="value")
class AdminUser(User, AuthenticatedMixin):
    pass
'''
        file_path = tmp_path / "admin.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "admin.py", "snap1", "hash1")

        assert len(result.classes) == 1
        cls = result.classes[0]
        assert cls.name == "AdminUser"
        assert cls.parent_classes == ("User", "AuthenticatedMixin")
        assert len(cls.decorators) == 2
        assert "@dataclass" in cls.decorators
        assert '@custom_decorator(param="value")' in cls.decorators
        assert cls.start_line == 1
        assert cls.end_line == 4

    def test_method_types_instance_static_class_property(self, parser: PythonAstParser, tmp_path: Path):
        code = '''class Processor:
    def process_item(self, item: str) -> None:
        pass

    @staticmethod
    def calculate(x: int, y: int) -> int:
        return x + y

    @classmethod
    def from_config(cls, path: str):
        pass

    @property
    def is_ready(self) -> bool:
        return True
'''
        file_path = tmp_path / "processor.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "processor.py", "snap1", "hash1")

        method_map = {m.name: m for m in result.methods}
        assert method_map["process_item"].method_type == "instance"
        assert method_map["calculate"].method_type == "staticmethod"
        assert method_map["calculate"].return_annotation == "int"
        assert method_map["from_config"].method_type == "classmethod"
        assert method_map["is_ready"].method_type == "property"
        assert method_map["is_ready"].return_annotation == "bool"

    def test_async_functions_and_return_annotations(self, parser: PythonAstParser, tmp_path: Path):
        code = '''async def fetch_payload(endpoint: str, timeout: int = 10) -> dict:
    """Async data fetcher."""
    return {}
'''
        file_path = tmp_path / "network.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "network.py", "snap1", "hash1")

        assert len(result.functions) == 1
        fn = result.functions[0]
        assert fn.name == "fetch_payload"
        assert fn.is_async is True
        assert fn.return_annotation == "dict"
        assert fn.docstring == "Async data fetcher."
        assert fn.parameters == ("endpoint: str", "timeout: int = 10")
        assert fn.start_line == 1
        assert fn.end_line == 3

    def test_nested_functions(self, parser: PythonAstParser, tmp_path: Path):
        code = '''def outer_function(x: int):
    def inner_helper(y: int) -> int:
        return x + y
    return inner_helper(10)
'''
        file_path = tmp_path / "nested.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "nested.py", "snap1", "hash1")

        assert len(result.functions) == 2
        func_map = {f.name: f for f in result.functions}
        assert func_map["outer_function"].is_nested is False
        assert func_map["outer_function"].qualified_name == "outer_function"

        inner = func_map["inner_helper"]
        assert inner.is_nested is True
        assert inner.qualified_name == "outer_function.<locals>.inner_helper"
        assert inner.start_line == 2
        assert inner.end_line == 3

    def test_imports_standard_aliased_and_from(self, parser: PythonAstParser, tmp_path: Path):
        code = '''import os
import sys as system
from pathlib import Path, PurePath as PP
from ..internal.utils import helper
'''
        file_path = tmp_path / "imports_test.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "imports_test.py", "snap1", "hash1")

        assert len(result.imports) == 5
        # import os
        imp_os = next(i for i in result.imports if i.imported_module == "os")
        assert imp_os.imported_symbol is None
        assert imp_os.alias is None
        assert imp_os.is_from_import is False

        # import sys as system
        imp_sys = next(i for i in result.imports if i.imported_module == "sys")
        assert imp_sys.alias == "system"

        # from pathlib import Path, PurePath as PP
        imp_path = next(i for i in result.imports if i.imported_symbol == "Path")
        assert imp_path.imported_module == "pathlib"
        assert imp_path.alias is None
        assert imp_path.is_from_import is True

        imp_pp = next(i for i in result.imports if i.imported_symbol == "PurePath")
        assert imp_pp.alias == "PP"

        # from ..internal.utils import helper
        imp_rel = next(i for i in result.imports if i.imported_symbol == "helper")
        assert imp_rel.imported_module == "..internal.utils"

    def test_call_sites_direct_attribute_constructor_and_nested(self, parser: PythonAstParser, tmp_path: Path):
        code = '''def execute():
    log("starting")
    client.connect(port=8080)
    user = UserProfile("Alice")
    get_factory()()
'''
        file_path = tmp_path / "calls_test.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "calls_test.py", "snap1", "hash1")

        calls = result.call_sites
        assert len(calls) == 5

        call_exprs = {c.called_expression: c for c in calls}
        assert "log" in call_exprs
        assert call_exprs["log"].call_type == "direct"
        assert call_exprs["log"].caller_qualified_name == "execute"

        assert "client.connect" in call_exprs
        assert call_exprs["client.connect"].call_type == "attribute"

        assert "UserProfile" in call_exprs
        assert call_exprs["UserProfile"].call_type == "constructor"

    def test_local_symbol_resolution_in_call_sites(self, parser: PythonAstParser, tmp_path: Path):
        code = '''def helper_func():
    return 42

def main():
    val = helper_func()
    external_api()
'''
        file_path = tmp_path / "local_resolve.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "local_resolve.py", "snap1", "hash1")

        call_map = {c.called_expression: c for c in result.call_sites}
        assert call_map["helper_func"].resolution_status == "resolved_local"
        assert "helper_func" in (call_map["helper_func"].resolved_target or "")

        assert call_map["external_api"].resolution_status == "unresolved"
        assert call_map["external_api"].resolved_target is None

    def test_multiline_call_and_function(self, parser: PythonAstParser, tmp_path: Path):
        code = '''def multiline_function(
    arg_one: str,
    arg_two: int = 100
) -> bool:
    return process_data(
        param_a=arg_one,
        param_b=arg_two
    )
'''
        file_path = tmp_path / "multiline.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "multiline.py", "snap1", "hash1")

        assert len(result.functions) == 1
        fn = result.functions[0]
        assert fn.start_line == 1
        assert fn.end_line == 8

        assert len(result.call_sites) == 1
        call = result.call_sites[0]
        assert call.called_expression == "process_data"
        assert call.start_line == 5
        assert call.end_line == 8

    def test_unicode_source_file_parsing(self, parser: PythonAstParser, tmp_path: Path):
        code = '''# -*- coding: utf-8 -*-
def calculate_area_π(r: float) -> float:
    """Calculates π * r²."""
    π = 3.14159
    return π * (r ** 2)
'''
        file_path = tmp_path / "unicode_math.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "unicode_math.py", "snap1", "hash1")

        assert len(result.functions) == 1
        fn = result.functions[0]
        assert fn.name == "calculate_area_π"
        assert "π" in fn.docstring

    def test_syntax_error_resilience(self, parser: PythonAstParser, tmp_path: Path):
        # Tree-sitter is resilient and parses valid parts while flagging ERROR nodes
        code = '''def valid_func():
    return 1

def broken_func(
    x = ;
'''
        file_path = tmp_path / "broken.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "broken.py", "snap1", "hash1")

        # Even with syntax error, valid_func is recovered
        assert any(f.name == "valid_func" for f in result.functions)
        # Errors are captured without raising an unhandled exception
        assert len(result.errors) > 0
        assert result.errors[0].error_type == "syntax_error"

    def test_empty_python_file(self, parser: PythonAstParser, tmp_path: Path):
        file_path = tmp_path / "empty.py"
        file_path.write_text("", encoding="utf-8")

        result = parser.parse_file(file_path, "empty.py", "snap1", "hash1")

        assert len(result.classes) == 0
        assert len(result.functions) == 0
        assert len(result.methods) == 0
        assert len(result.imports) == 0
        assert len(result.call_sites) == 0
        assert len(result.errors) == 0
        assert result.size_bytes == 0

    def test_nested_function_inside_class_method_correctly_classified(self, parser: PythonAstParser, tmp_path: Path):
        code = '''class Worker:
    def process(self, data: list):
        def inner_worker(item):
            return item * 2
        return [inner_worker(d) for d in data]
'''
        file_path = tmp_path / "worker.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "worker.py", "snap1", "hash1")

        assert len(result.classes) == 1
        assert len(result.methods) == 1
        assert result.methods[0].name == "process"
        assert result.methods[0].qualified_name == "Worker.process"

        # The inner function must NOT be in result.methods! It must be in result.functions as nested!
        assert len(result.functions) == 1
        inner = result.functions[0]
        assert inner.name == "inner_worker"
        assert inner.is_nested is True
        assert inner.qualified_name == "Worker.process.<locals>.inner_worker"
        assert inner.symbol_key == "func:worker.py:Worker.process.<locals>.inner_worker"

    def test_nested_classes_and_function_local_classes(self, parser: PythonAstParser, tmp_path: Path):
        code = '''class Outer:
    class Inner:
        def inner_method(self):
            pass

def factory():
    class LocalClass:
        pass
    return LocalClass()
'''
        file_path = tmp_path / "nested_classes.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "nested_classes.py", "snap1", "hash1")

        class_map = {c.name: c for c in result.classes}
        assert "Outer" in class_map
        assert class_map["Outer"].qualified_name == "Outer"

        assert "Inner" in class_map
        assert class_map["Inner"].qualified_name == "Outer.Inner"

        assert "LocalClass" in class_map
        assert class_map["LocalClass"].qualified_name == "factory.<locals>.LocalClass"

        # Verify inner method
        assert len(result.methods) == 1
        assert result.methods[0].qualified_name == "Outer.Inner.inner_method"

    def test_local_call_resolution_avoids_shadowed_parameters(self, parser: PythonAstParser, tmp_path: Path):
        code = '''def log_msg():
    pass

def execute(log_msg):
    # log_msg is a parameter shadowing the outer function!
    log_msg("calling the param")
'''
        file_path = tmp_path / "shadowing.py"
        file_path.write_text(code, encoding="utf-8")

        result = parser.parse_file(file_path, "shadowing.py", "snap1", "hash1")

        call = next(c for c in result.call_sites if c.called_expression == "log_msg")
        # Must NOT be resolved because log_msg is shadowed by the parameter
        assert call.resolution_status == "unresolved"
        assert call.resolved_target is None

    def test_symbol_key_distinguished_from_entity_id(self, parser: PythonAstParser, tmp_path: Path):
        code = '''class Service:
    def execute(self):
        pass
'''
        file_path = tmp_path / "service.py"
        file_path.write_text(code, encoding="utf-8")

        res_snap1 = parser.parse_file(file_path, "service.py", "snap_alpha", "hash_alpha")
        res_snap2 = parser.parse_file(file_path, "service.py", "snap_beta", "hash_beta")

        cls1 = res_snap1.classes[0]
        cls2 = res_snap2.classes[0]

        # Entity IDs are snapshot-specific
        assert cls1.entity_id != cls2.entity_id
        assert "snap_alpha" in cls1.entity_id
        assert "snap_beta" in cls2.entity_id

        # Symbol keys are stable across snapshots
        assert cls1.symbol_key == cls2.symbol_key
        assert cls1.symbol_key == "class:service.py:Service"

    def test_pep_263_source_encoding(self, parser: PythonAstParser, tmp_path: Path):
        # Python file with declared Latin-1 encoding containing non-UTF-8 characters
        header = b"# -*- coding: iso-8859-1 -*-\n"
        body = 'def compute_price():\n    """Price in \xa3 (Pounds)."""\n    return 100\n'.encode("iso-8859-1")

        file_path = tmp_path / "latin_script.py"
        file_path.write_bytes(header + body)

        result = parser.parse_file(file_path, "latin_script.py", "snap1", "hash1")

        assert len(result.functions) == 1
        fn = result.functions[0]
        assert fn.name == "compute_price"
        assert "\xa3" in (fn.docstring or "")
        assert len(result.errors) == 0
