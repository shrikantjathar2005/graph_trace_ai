"""
Comprehensive unit test suite for Java AST parsing and identity across Java 8-21 constructs.
"""

from pathlib import Path
import pytest
from src.parsers.java.ast_parser import JavaAstParser
from src.parsers.models import (
    AnnotationArrayValue,
    AnnotationLiteralValue,
    ExtractedAnnotation,
)


@pytest.fixture
def parser():
    return JavaAstParser()


def test_basic_package_imports_and_class(tmp_path: Path, parser: JavaAstParser):
    code = """
    package com.example.app;

    import java.util.List;
    import java.util.*;
    import static org.junit.Assert.assertEquals;

    public class UserService {
    }
    """
    file_path = tmp_path / "UserService.java"
    file_path.write_text(code, encoding="utf-8")

    res = parser.parse_file(file_path, "com/example/app/UserService.java", "snap1", "hash1")

    assert res.language == "java"
    assert len(res.errors) == 0
    assert len(res.classes) == 1

    cls = res.classes[0]
    assert cls.name == "UserService"
    assert cls.qualified_name == "com.example.app.UserService"
    assert cls.declaration_kind == "class"
    assert "public" in cls.modifiers

    # Check imports
    assert len(res.imports) == 3
    # Single import
    imp1 = next(i for i in res.imports if i.imported_symbol == "List")
    assert imp1.imported_module == "java.util"
    assert imp1.is_wildcard is False
    assert imp1.is_static is False

    # Wildcard import
    imp2 = next(i for i in res.imports if i.is_wildcard)
    assert imp2.imported_symbol == "*"
    assert imp2.is_static is False

    # Static import
    imp3 = next(i for i in res.imports if i.is_static)
    assert imp3.imported_symbol == "assertEquals"
    assert imp3.is_static is True


def test_multiple_top_level_declarations_and_nested_classes(tmp_path: Path, parser: JavaAstParser):
    code = """
    package com.example.hierarchy;

    class TopLevelOne {
        class InnerMember {
            void ping() {}
        }
        static class StaticNestedMember {}
    }

    class TopLevelTwo {}
    """
    file_path = tmp_path / "Hierarchy.java"
    file_path.write_text(code, encoding="utf-8")

    res = parser.parse_file(file_path, "Hierarchy.java", "snap1", "hash1")
    assert len(res.classes) == 4
    qualnames = {c.qualified_name for c in res.classes}
    assert qualnames == {
        "com.example.hierarchy.TopLevelOne",
        "com.example.hierarchy.TopLevelOne.InnerMember",
        "com.example.hierarchy.TopLevelOne.StaticNestedMember",
        "com.example.hierarchy.TopLevelTwo",
    }

    inner_method = res.methods[0]
    assert inner_method.qualified_name == "com.example.hierarchy.TopLevelOne.InnerMember.ping"


def test_interfaces_enums_records_and_components(tmp_path: Path, parser: JavaAstParser):
    code = """
    package com.example.types;

    public interface Notifier {
        void notifyUser(String msg);
        default void logDefault() {}
    }

    public enum Priority {
        LOW, HIGH;
    }

    public record UserRecord(String id, @Deprecated int age) {
        public void customAction() {}
    }
    """
    file_path = tmp_path / "Types.java"
    file_path.write_text(code, encoding="utf-8")

    res = parser.parse_file(file_path, "Types.java", "snap1", "hash1")

    assert len(res.errors) == 0
    assert len(res.classes) == 3

    kinds = {c.declaration_kind for c in res.classes}
    assert kinds == {"interface", "enum", "record"}

    # Interface methods
    notifier_cls = next(c for c in res.classes if c.declaration_kind == "interface")
    assert notifier_cls.name == "Notifier"
    notifier_methods = [m for m in res.methods if m.class_name == "Notifier"]
    assert len(notifier_methods) == 2
    default_m = next(m for m in notifier_methods if m.name == "logDefault")
    assert "default" in default_m.modifiers

    # Record components
    record_cls = next(c for c in res.classes if c.declaration_kind == "record")
    assert record_cls.name == "UserRecord"
    assert len(record_cls.record_components) == 2

    c1, c2 = record_cls.record_components
    assert c1.name == "id"
    assert c1.type_annotation == "String"
    assert c2.name == "age"
    assert c2.type_annotation == "int"
    assert len(c2.annotations) == 1
    assert c2.annotations[0].name == "Deprecated"

    # Verify custom method on record is extracted with is_synthetic=False
    rec_method = next(m for m in res.methods if m.name == "customAction")
    assert rec_method.class_name == "UserRecord"
    assert rec_method.is_synthetic is False


def test_method_and_constructor_overloads(tmp_path: Path, parser: JavaAstParser):
    code = """
    package com.example;

    public class Calculator {
        public Calculator() {}
        public Calculator(int seed) {}

        public int add(int a, int b) { return a + b; }
        public double add(double a, double b) { return a + b; }
        public void process(String... tags) {}
        public void process(String[] tags) {}
    }
    """
    file_path = tmp_path / "Calculator.java"
    file_path.write_text(code, encoding="utf-8")

    res = parser.parse_file(file_path, "Calculator.java", "snap1", "hash1")

    # Constructors
    constructors = [m for m in res.methods if m.is_constructor]
    assert len(constructors) == 2
    c0, c1 = constructors
    assert c0.entity_id != c1.entity_id

    # Add overloads (primitive)
    add_methods = [m for m in res.methods if m.name == "add"]
    assert len(add_methods) == 2
    assert add_methods[0].entity_id != add_methods[1].entity_id
    assert add_methods[0].canonical_parameters != add_methods[1].canonical_parameters

    # Varargs and array have same canonical erased signature -> collision disambiguation exercised
    proc_methods = [m for m in res.methods if m.name == "process"]
    assert len(proc_methods) == 2
    vararg_m = next(m for m in proc_methods if m.declared_parameters[0].is_varargs)
    array_m = next(m for m in proc_methods if not m.declared_parameters[0].is_varargs)

    assert vararg_m.declared_parameters[0].is_varargs is True
    assert array_m.declared_parameters[0].is_varargs is False
    # Distinct entity IDs guaranteed even when erased signatures collide
    assert vararg_m.entity_id != array_m.entity_id


def test_generics_bounds_and_visibility(tmp_path: Path, parser: JavaAstParser):
    code = """
    package com.example;

    import java.io.IOException;

    public class Container<T extends Number> {
        public <E extends Comparable<E>> void execute(T num, E comp) throws IOException, RuntimeException {
        }
    }
    """
    file_path = tmp_path / "Container.java"
    file_path.write_text(code, encoding="utf-8")

    res = parser.parse_file(file_path, "Container.java", "snap1", "hash1")
    assert len(res.classes) == 1
    cls = res.classes[0]
    assert len(cls.type_parameters) == 1

    method = res.methods[0]
    assert method.name == "execute"
    assert "public" in method.modifiers
    assert set(method.throws_declarations) == {"IOException", "RuntimeException"}
    # Verify canonical erased types using leftmost bounds
    assert method.canonical_parameters == ("Number", "Comparable")


def test_fields_annotations_and_arguments(tmp_path: Path, parser: JavaAstParser):
    code = """
    package com.example;

    @RestController
    @RequestMapping(path = "/api/v1", roles = {"ADMIN", "USER"}, version = 2)
    public class OrderResource {
        @Autowired
        private OrderService orderService;

        public static final int MAX_LIMIT = 50, MIN_LIMIT = 1;
    }
    """
    file_path = tmp_path / "OrderResource.java"
    file_path.write_text(code, encoding="utf-8")

    res = parser.parse_file(file_path, "OrderResource.java", "snap1", "hash1")
    cls = res.classes[0]

    # Annotations on class
    assert len(cls.annotations) == 2
    rm_annot = next(a for a in cls.annotations if a.name == "RequestMapping")
    assert rm_annot.resolution_status == "unresolved"
    assert rm_annot.qualified_name is None

    # Check named arguments
    named_dict = dict(rm_annot.named_arguments)
    assert "path" in named_dict
    assert isinstance(named_dict["path"], AnnotationLiteralValue)
    assert named_dict["path"].value == "/api/v1"

    assert "roles" in named_dict
    assert isinstance(named_dict["roles"], AnnotationArrayValue)
    assert len(named_dict["roles"].elements) == 2

    assert "version" in named_dict
    assert isinstance(named_dict["version"], AnnotationLiteralValue)
    assert named_dict["version"].value == 2

    # Fields
    assert len(cls.fields) == 3
    service_field = next(f for f in cls.fields if f.name == "orderService")
    assert service_field.type_annotation == "OrderService"
    assert "private" in service_field.modifiers
    assert len(service_field.annotations) == 1
    assert service_field.annotations[0].name == "Autowired"

    limit_fields = [f for f in cls.fields if "LIMIT" in f.name]
    assert len(limit_fields) == 2
    assert {"MAX_LIMIT", "MIN_LIMIT"} == {f.name for f in limit_fields}
    assert all("static" in f.modifiers and "final" in f.modifiers for f in limit_fields)


def test_positional_and_nested_annotations(tmp_path: Path, parser: JavaAstParser):
    code = """
    package com.example;

    @Tag("core")
    @SecurityScheme(meta = @SubMeta(id = 101, flag = true), type = Mode.STRICT, clazz = String.class)
    public class SecureService {}
    """
    file_path = tmp_path / "SecureService.java"
    file_path.write_text(code, encoding="utf-8")

    res = parser.parse_file(file_path, "SecureService.java", "snap1", "hash1")
    cls = res.classes[0]
    assert len(cls.annotations) == 2

    tag_annot = next(a for a in cls.annotations if a.name == "Tag")
    assert len(tag_annot.positional_arguments) == 1
    assert tag_annot.positional_arguments[0].value == "core"

    sec_annot = next(a for a in cls.annotations if a.name == "SecurityScheme")
    named = dict(sec_annot.named_arguments)
    assert "meta" in named
    assert isinstance(named["meta"], ExtractedAnnotation)
    nested = named["meta"]
    assert nested.name == "SubMeta"
    nested_named = dict(nested.named_arguments)
    assert nested_named["id"].value == 101
    assert nested_named["flag"].value is True

    assert named["type"].kind == "enum"
    assert named["type"].value == "Mode.STRICT"

    assert named["clazz"].kind == "class_literal"
    assert named["clazz"].value == "String.class"


def test_invocation_sites_and_coordinates(tmp_path: Path, parser: JavaAstParser):
    code = """
    package com.example;

    public class Worker {
        public void runJob() {
            helper();
            this.service.execute("task", 1);
            new SubWorker();
        }

        private void helper() {}
    }
    """
    file_path = tmp_path / "Worker.java"
    file_path.write_text(code, encoding="utf-8")

    res = parser.parse_file(file_path, "Worker.java", "snap1", "hash1")
    assert len(res.call_sites) == 3

    # Unqualified direct call
    c1 = next(c for c in res.call_sites if c.method_name == "helper")
    assert c1.call_type == "direct"
    assert c1.receiver_expression is None
    assert c1.argument_count == 0
    assert c1.resolution_status == "unresolved"

    # Receiver attribute call
    c2 = next(c for c in res.call_sites if c.method_name == "execute")
    assert c2.call_type == "attribute"
    assert c2.receiver_expression == "this.service"
    assert c2.argument_count == 2
    assert c2.resolution_status == "unresolved"

    # Constructor call
    c3 = next(c for c in res.call_sites if c.call_type == "constructor")
    assert c3.method_name == "SubWorker"
    assert c3.argument_count == 0


def test_error_resilience_and_malformed_syntax(tmp_path: Path, parser: JavaAstParser):
    code = """
    package com.example;

    public class Broken {
        public void badMethod( {  // syntax error: missing parameter list closing
            int x = 1;
        }

        public void goodMethod() {
            int y = 2;
        }
    }
    """
    file_path = tmp_path / "Broken.java"
    file_path.write_text(code, encoding="utf-8")

    res = parser.parse_file(file_path, "Broken.java", "snap1", "hash1")

    # File must not crash; syntax error must be reported
    assert len(res.errors) > 0
    assert any(e.error_type == "syntax_error" for e in res.errors)
    # The valid class and methods should still be extracted as much as Tree-sitter recovers
    assert len(res.classes) == 1
    assert any(m.name == "goodMethod" for m in res.methods)


def test_one_malformed_file_alongside_valid_files(tmp_path: Path, parser: JavaAstParser):
    valid_code = "package com.example; public class Good { public void m() {} }"
    broken_code = "package com.example; public class Bad { bad syntax !! }"

    good_path = tmp_path / "Good.java"
    bad_path = tmp_path / "Bad.java"

    good_path.write_text(valid_code, encoding="utf-8")
    bad_path.write_text(broken_code, encoding="utf-8")

    res_good = parser.parse_file(good_path, "Good.java", "snap1", "hash1")
    res_bad = parser.parse_file(bad_path, "Bad.java", "snap1", "hash2")

    # Errors in bad file do not contaminate good file
    assert len(res_good.errors) == 0
    assert len(res_good.classes) == 1
    assert len(res_good.methods) == 1

    assert len(res_bad.errors) > 0


def test_empty_and_non_existent_file(tmp_path: Path, parser: JavaAstParser):
    empty_file = tmp_path / "Empty.java"
    empty_file.write_text("", encoding="utf-8")

    res = parser.parse_file(empty_file, "Empty.java", "snap1", "hash1")
    assert res.size_bytes == 0
    assert len(res.classes) == 0
    assert len(res.errors) == 0

    non_existent = tmp_path / "Ghost.java"
    res_ghost = parser.parse_file(non_existent, "Ghost.java", "snap1", "hash1")
    assert len(res_ghost.errors) == 1
    assert res_ghost.errors[0].error_type == "io_error"
