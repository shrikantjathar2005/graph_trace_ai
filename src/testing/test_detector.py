"""
Static Test Discovery Engine for GraphTrace AI (Milestone 2.6).

Pure static AST and convention analysis to discover test functions, test classes,
and test methods without executing repository code.
Recognizes pytest, unittest, and generic testing conventions, distinguishing
actual test entities from helper utilities and setup fixtures.
"""

from pathlib import PurePosixPath
import re
from typing import Dict, List, Optional, Set, Tuple

from src.parsers.models import (
    ExtractedClass,
    ExtractedFunction,
    ExtractedMethod,
    ExtractedImport,
    ParsedFileResult,
)
from src.testing.models import (
    TestArtifact,
    TestDiscoveryMethod,
    TestEntityRole,
    TestFramework,
)


# Conventional test file patterns
TEST_DIR_PATTERNS = {"tests", "test", "testing"}
TEST_FILE_PREFIX = "test_"
TEST_FILE_SUFFIX = "_test.py"


def is_test_file(relative_path: str) -> bool:
    """
    Determine if a relative POSIX file path corresponds to a conventional test file.

    Criteria:
        1. Any directory segment matches 'test', 'tests', or 'testing'.
        2. Filename starts with 'test_', ends with '_test.py', or is 'conftest.py'.
    """
    posix = PurePosixPath(relative_path)
    parts = [p.lower() for p in posix.parts[:-1]]
    filename = posix.name.lower()

    if any(p in TEST_DIR_PATTERNS for p in parts):
        return True

    if filename.startswith(TEST_FILE_PREFIX) or filename.endswith(TEST_FILE_SUFFIX) or filename == "conftest.py":
        return True

    return False


class TestDetector:
    """
    Deterministic static test detector for Python repositories.

    Analyzes AST-extracted classes, functions, methods, imports, and decorators
    to identify test cases without executing repository code.
    """
    __test__ = False

    UNITTEST_BASE_CLASSES = {"TestCase", "unittest.TestCase", "IsolatedAsyncioTestCase"}
    UNITTEST_LIFECYCLE_METHODS = {"setUp", "tearDown", "setUpClass", "tearDownClass"}

    def detect_tests_in_file(
        self,
        parsed_file: ParsedFileResult,
        snapshot_id: str,
    ) -> List[TestArtifact]:
        """
        Discover test functions, methods, and lifecycle fixtures in a single parsed file.

        Args:
            parsed_file: Tree-sitter parsed file result with extracted AST entities.
            snapshot_id: Target repository snapshot ID.

        Returns:
            List of immutable TestArtifact instances.
        """
        file_path = parsed_file.relative_path
        is_conventional_test_file = is_test_file(file_path)

        # Detect imported test frameworks
        has_pytest_import = any(
            imp.imported_module == "pytest" or imp.imported_module.startswith("pytest.")
            for imp in parsed_file.imports
        )
        has_unittest_import = any(
            imp.imported_module == "unittest" or imp.imported_module.startswith("unittest.")
            for imp in parsed_file.imports
        )

        # If not a conventional test file and has no testing framework imports, skip
        if not is_conventional_test_file and not (has_pytest_import or has_unittest_import):
            return []

        # Map class names to class metadata for inheritance checks
        class_map: Dict[str, ExtractedClass] = {c.name: c for c in parsed_file.classes}
        classes_with_init: Set[str] = {m.class_name for m in parsed_file.methods if m.name == "__init__"}
        test_classes: Dict[str, Tuple[ExtractedClass, TestFramework]] = {}

        for cls in parsed_file.classes:
            framework = self._classify_class(
                cls=cls,
                has_unittest_import=has_unittest_import,
                has_pytest_import=has_pytest_import,
                is_test_file=is_conventional_test_file,
                has_init_method=(cls.name in classes_with_init),
            )
            if framework is not None:
                test_classes[cls.name] = (cls, framework)

        discovered: List[TestArtifact] = []

        # 1. Scan standalone or nested functions
        for func in parsed_file.functions:
            framework, disc_method, role = self.classify_function(
                func=func,
                file_path=file_path,
                has_pytest_import=has_pytest_import,
                has_unittest_import=has_unittest_import,
            )
            if role == TestEntityRole.TEST_CASE:
                discovered.append(
                    TestArtifact(
                        id=func.entity_id,
                        test_name=func.name,
                        framework=framework,
                        file_path=file_path,
                        start_line=func.start_line,
                        end_line=func.end_line,
                        snapshot_id=snapshot_id,
                        discovery_method=disc_method,
                        class_name=None,
                        role=role,
                        is_nested=func.is_nested,
                        docstring=func.docstring,
                        decorators=func.decorators,
                    )
                )

        # 2. Scan methods inside classes
        for method in parsed_file.methods:
            enclosing_class = class_map.get(method.class_name)
            enclosing_test_info = test_classes.get(method.class_name)
            class_framework = (
                enclosing_test_info[1]
                if enclosing_test_info
                else (TestFramework.UNKNOWN if enclosing_class is not None else None)
            )

            framework, disc_method, role = self.classify_method(
                method=method,
                enclosing_class=enclosing_class,
                file_path=file_path,
                class_framework=class_framework,
                has_pytest_import=has_pytest_import,
                has_unittest_import=has_unittest_import,
            )
            if role == TestEntityRole.TEST_CASE:
                discovered.append(
                    TestArtifact(
                        id=method.entity_id,
                        test_name=f"{method.class_name}.{method.name}",
                        framework=framework,
                        file_path=file_path,
                        start_line=method.start_line,
                        end_line=method.end_line,
                        snapshot_id=snapshot_id,
                        discovery_method=disc_method,
                        class_name=method.class_name,
                        role=role,
                        is_nested=False,
                        docstring=method.docstring,
                        decorators=method.decorators,
                    )
                )

        return discovered

    def _classify_class(
        self,
        cls: ExtractedClass,
        has_unittest_import: bool,
        has_pytest_import: bool,
        is_test_file: bool = True,
        has_init_method: bool = False,
    ) -> Optional[TestFramework]:
        """
        Determine if an extracted class is a test class and which framework it targets.
        """
        # Unittest: inherits from TestCase / unittest.TestCase
        for parent in cls.parent_classes:
            if parent in self.UNITTEST_BASE_CLASSES or parent.endswith("TestCase"):
                return TestFramework.UNITTEST

        # If not in a test file, non-TestCase classes are never test classes
        if not is_test_file:
            return None

        # Pytest: class named Test* (pytest explicitly forbids __init__ constructor)
        if cls.name.startswith("Test") and not has_init_method:
            if has_pytest_import:
                return TestFramework.PYTEST
            if has_unittest_import:
                return TestFramework.UNITTEST
            return TestFramework.PYTEST

        # Decorator-based check (e.g. @pytest.mark...) inside test files
        if any("pytest" in d for d in cls.decorators) and not has_init_method:
            return TestFramework.PYTEST

        return None

    def classify_function(
        self,
        func: ExtractedFunction,
        file_path: str,
        has_pytest_import: bool = False,
        has_unittest_import: bool = False,
    ) -> Tuple[TestFramework, TestDiscoveryMethod, TestEntityRole]:
        """
        Classify a function into its testing framework, discovery technique, and entity role.
        Explicitly distinguishes test cases, fixtures, helpers, and ordinary production code.
        """
        is_conventional_test = is_test_file(file_path)

        # Check for fixture decorator (@pytest.fixture, @fixture)
        is_fixture = any(
            d.startswith("@pytest.fixture") or d == "@fixture" or "pytest.fixture" in d
            for d in func.decorators
        )
        if is_fixture:
            return TestFramework.PYTEST, TestDiscoveryMethod.AST_PATTERN, TestEntityRole.FIXTURE

        # If not in a test file, it's ordinary production code (even if test framework is imported)
        if not is_conventional_test:
            return TestFramework.UNKNOWN, TestDiscoveryMethod.HEURISTIC, TestEntityRole.ORDINARY_CODE

        # In conventional test files:
        # Standard test function naming convention: test_* or test
        is_test_name = func.name.startswith("test_") or func.name == "test"
        if is_test_name:
            has_pytest_decorator = any(
                d.startswith("@pytest.") or "pytest.mark" in d for d in func.decorators
            )
            if has_pytest_decorator or has_pytest_import:
                return TestFramework.PYTEST, TestDiscoveryMethod.AST_PATTERN, TestEntityRole.TEST_CASE
            if has_unittest_import:
                return TestFramework.UNITTEST, TestDiscoveryMethod.AST_PATTERN, TestEntityRole.TEST_CASE
            return TestFramework.PYTEST, TestDiscoveryMethod.CONVENTION, TestEntityRole.TEST_CASE

        # Non-test_* function inside test file (helpers, mock factories, etc.)
        framework = (
            TestFramework.PYTEST
            if has_pytest_import
            else (TestFramework.UNITTEST if has_unittest_import else TestFramework.UNKNOWN)
        )
        return framework, TestDiscoveryMethod.HEURISTIC, TestEntityRole.TEST_HELPER

    def classify_method(
        self,
        method: ExtractedMethod,
        enclosing_class: Optional[ExtractedClass],
        file_path: str,
        class_framework: Optional[TestFramework] = None,
        has_pytest_import: bool = False,
        has_unittest_import: bool = False,
    ) -> Tuple[TestFramework, TestDiscoveryMethod, TestEntityRole]:
        """
        Classify a class method into its testing framework, discovery technique, and entity role.
        Explicitly distinguishes test cases, fixtures, setup/teardown methods, and test helpers.
        """
        is_conventional_test = is_test_file(file_path)
        if class_framework is not None:
            is_unittest_class = (class_framework == TestFramework.UNITTEST)
            is_pytest_class = (class_framework == TestFramework.PYTEST)
        else:
            is_unittest_class = (
                enclosing_class is not None and any(
                    parent in self.UNITTEST_BASE_CLASSES or parent.endswith("TestCase")
                    for parent in enclosing_class.parent_classes
                )
            )
            is_pytest_class = (
                is_conventional_test
                and enclosing_class is not None
                and enclosing_class.name.startswith("Test")
            )

        # 1. Check for fixture decorator
        is_fixture = any(
            d.startswith("@pytest.fixture") or d == "@fixture" or "pytest.fixture" in d
            for d in method.decorators
        )
        if is_fixture:
            return TestFramework.PYTEST, TestDiscoveryMethod.AST_PATTERN, TestEntityRole.FIXTURE

        # 2. Check for unittest lifecycle hooks (setUp, tearDown, setUpClass, tearDownClass)
        if is_unittest_class and method.name in self.UNITTEST_LIFECYCLE_METHODS:
            return TestFramework.UNITTEST, TestDiscoveryMethod.AST_PATTERN, TestEntityRole.SETUP_TEARDOWN

        # 3. If not in a test class and not in a test file, it's an ordinary production method
        if not is_unittest_class and not is_pytest_class and not is_conventional_test:
            return TestFramework.UNKNOWN, TestDiscoveryMethod.HEURISTIC, TestEntityRole.ORDINARY_CODE

        # 4. Check for test naming convention: test_* or test
        is_test_name = method.name.startswith("test_") or method.name == "test"
        if is_test_name and (is_unittest_class or is_pytest_class or (is_conventional_test and enclosing_class is None)):
            if is_unittest_class:
                return TestFramework.UNITTEST, TestDiscoveryMethod.AST_PATTERN, TestEntityRole.TEST_CASE
            if is_pytest_class:
                return TestFramework.PYTEST, TestDiscoveryMethod.AST_PATTERN, TestEntityRole.TEST_CASE
            if is_conventional_test:
                fw = (
                    TestFramework.PYTEST
                    if (has_pytest_import or not has_unittest_import)
                    else TestFramework.UNITTEST
                )
                return fw, TestDiscoveryMethod.CONVENTION, TestEntityRole.TEST_CASE
            return TestFramework.UNKNOWN, TestDiscoveryMethod.HEURISTIC, TestEntityRole.TEST_CASE

        # 5. Non-test method inside test class or test file (e.g. helper methods, __init__)
        framework = (
            TestFramework.UNITTEST
            if is_unittest_class
            else (TestFramework.PYTEST if is_pytest_class else TestFramework.UNKNOWN)
        )
        return framework, TestDiscoveryMethod.HEURISTIC, TestEntityRole.TEST_HELPER
