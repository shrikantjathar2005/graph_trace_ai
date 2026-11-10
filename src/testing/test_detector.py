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
        2. Filename starts with 'test_' or ends with '_test.py'.
    """
    posix = PurePosixPath(relative_path)
    parts = [p.lower() for p in posix.parts[:-1]]
    filename = posix.name.lower()

    if any(p in TEST_DIR_PATTERNS for p in parts):
        return True

    if filename.startswith(TEST_FILE_PREFIX) or filename.endswith(TEST_FILE_SUFFIX):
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
        test_classes: Dict[str, Tuple[ExtractedClass, TestFramework]] = {}

        for cls in parsed_file.classes:
            framework = self._classify_class(cls, has_unittest_import, has_pytest_import)
            if framework is not None:
                test_classes[cls.name] = (cls, framework)

        discovered: List[TestArtifact] = []

        # 1. Scan standalone or nested functions
        for func in parsed_file.functions:
            test_info = self._classify_function(
                func=func,
                is_test_file=is_conventional_test_file,
                has_pytest_import=has_pytest_import,
                has_unittest_import=has_unittest_import,
            )
            if test_info is not None:
                framework, disc_method = test_info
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
                        is_nested=func.is_nested,
                        docstring=func.docstring,
                        decorators=func.decorators,
                    )
                )

        # 2. Scan methods inside classes
        for method in parsed_file.methods:
            enclosing_class_info = test_classes.get(method.class_name)
            enclosing_class = enclosing_class_info[0] if enclosing_class_info else None
            class_framework = enclosing_class_info[1] if enclosing_class_info else None

            test_info = self._classify_method(
                method=method,
                enclosing_class=enclosing_class,
                class_framework=class_framework,
                is_test_file=is_conventional_test_file,
                has_pytest_import=has_pytest_import,
                has_unittest_import=has_unittest_import,
            )
            if test_info is not None:
                framework, disc_method = test_info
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
    ) -> Optional[TestFramework]:
        """
        Determine if an extracted class is a test class and which framework it targets.
        """
        # Unittest: inherits from TestCase / unittest.TestCase
        for parent in cls.parent_classes:
            if parent in self.UNITTEST_BASE_CLASSES or parent.endswith("TestCase"):
                return TestFramework.UNITTEST

        # Pytest: class named Test* (conventionally without __init__)
        if cls.name.startswith("Test"):
            if has_pytest_import:
                return TestFramework.PYTEST
            if has_unittest_import:
                return TestFramework.UNITTEST
            return TestFramework.PYTEST

        # Decorator-based check (e.g. @pytest.mark...)
        if any("pytest" in d for d in cls.decorators):
            return TestFramework.PYTEST

        return None

    def _classify_function(
        self,
        func: ExtractedFunction,
        is_test_file: bool,
        has_pytest_import: bool,
        has_unittest_import: bool,
    ) -> Optional[Tuple[TestFramework, TestDiscoveryMethod]]:
        """
        Classify a function as a test or non-test helper.
        """
        # Pytest decorators like @pytest.mark.parametrize, etc.
        has_pytest_decorator = any(
            d.startswith("@pytest.") or "pytest.mark" in d for d in func.decorators
        )

        # Standard naming convention: test_*
        if func.name.startswith("test_") or func.name == "test":
            if has_pytest_decorator or has_pytest_import:
                return TestFramework.PYTEST, TestDiscoveryMethod.AST_PATTERN
            if has_unittest_import:
                return TestFramework.UNITTEST, TestDiscoveryMethod.AST_PATTERN
            if is_test_file:
                # Conventional test function in a test file
                return TestFramework.PYTEST, TestDiscoveryMethod.CONVENTION
            return TestFramework.UNKNOWN, TestDiscoveryMethod.HEURISTIC

        # Non-test_* function with explicit pytest mark
        if has_pytest_decorator:
            return TestFramework.PYTEST, TestDiscoveryMethod.AST_PATTERN

        # Helper functions in test files (e.g. create_dummy_user) are NOT tests
        return None

    def _classify_method(
        self,
        method: ExtractedMethod,
        enclosing_class: Optional[ExtractedClass],
        class_framework: Optional[TestFramework],
        is_test_file: bool,
        has_pytest_import: bool,
        has_unittest_import: bool,
    ) -> Optional[Tuple[TestFramework, TestDiscoveryMethod]]:
        """
        Classify a class method as a test or non-test helper.
        """
        has_pytest_decorator = any(
            d.startswith("@pytest.") or "pytest.mark" in d for d in method.decorators
        )

        # 1. Unittest lifecycle methods inside TestCase classes
        if enclosing_class and class_framework == TestFramework.UNITTEST:
            if method.name in self.UNITTEST_LIFECYCLE_METHODS:
                return TestFramework.UNITTEST, TestDiscoveryMethod.AST_PATTERN

        # 2. Test method named test_*
        if method.name.startswith("test_") or method.name == "test":
            if class_framework == TestFramework.UNITTEST or has_unittest_import:
                return TestFramework.UNITTEST, TestDiscoveryMethod.AST_PATTERN
            if class_framework == TestFramework.PYTEST or has_pytest_decorator or has_pytest_import:
                return TestFramework.PYTEST, TestDiscoveryMethod.AST_PATTERN
            if enclosing_class and enclosing_class.name.startswith("Test"):
                return TestFramework.PYTEST, TestDiscoveryMethod.CONVENTION
            if is_test_file:
                return TestFramework.PYTEST, TestDiscoveryMethod.CONVENTION
            return TestFramework.UNKNOWN, TestDiscoveryMethod.HEURISTIC

        # 3. Explicit pytest mark decorator on method
        if has_pytest_decorator:
            return TestFramework.PYTEST, TestDiscoveryMethod.AST_PATTERN

        # Non-test methods (e.g. helper methods, __init__) are NOT tests
        return None
