"""
Unit and integration tests for repository-wide entity resolution and relationship building.

Verifies cross-file calls, imports, relative imports, aliases, inheritance, self.method() calls,
shadowed parameters, circular imports, external libraries, and provenance accuracy.
"""

from pathlib import Path
import pytest

from src.parsers.base import ParsingOrchestrator
from src.parsers.python.parser import PythonAstParser
from src.resolution.models import (
    RelationshipNature,
    RelationshipType,
    ResolutionStatus,
    ResolvedSnapshotGraph,
)
from src.resolution.relationship_builder import RelationshipBuilder
from src.services.ingestion import IngestionService


@pytest.fixture
def orchestrator() -> ParsingOrchestrator:
    orc = ParsingOrchestrator()
    orc.register_parser(PythonAstParser())
    return orc


class TestRelationshipBuilder:
    """Verifies multi-file symbol resolution and evidence-backed relationship construction."""

    def test_cross_file_function_call_and_import(self, tmp_path: Path, orchestrator: ParsingOrchestrator):
        repo_dir = tmp_path / "cross_call_repo"
        repo_dir.mkdir()

        # File A: defines helper function
        (repo_dir / "math_lib.py").write_text(
            '''def add_numbers(a: int, b: int) -> int:
    return a + b
'''
        )

        # File B: imports and calls helper function
        (repo_dir / "calculator.py").write_text(
            '''from math_lib import add_numbers

def calculate():
    return add_numbers(10, 20)
'''
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, "test_repo")
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        assert isinstance(graph, ResolvedSnapshotGraph)
        assert graph.snapshot_id == manifest.snapshot_id

        # Verify IMPORTS edge from calculator.py -> add_numbers in math_lib.py
        import_edges = [
            r for r in graph.relationships
            if r.relationship_type == RelationshipType.IMPORTS and r.source_file == "calculator.py"
        ]
        assert len(import_edges) >= 1
        imp = next(r for r in import_edges if r.metadata.get("imported_symbol") == "add_numbers")
        assert imp.resolution_status == ResolutionStatus.DETERMINISTIC
        assert "math_lib.py" in (imp.target_symbol_key or "")

        # Verify CALLS edge from calculator.py:calculate -> math_lib.py:add_numbers
        calls = [r for r in graph.relationships if r.relationship_type == RelationshipType.CALLS]
        calc_call = next(c for c in calls if c.source_file == "calculator.py" and c.metadata.get("call_type") == "imported_function")
        assert calc_call.resolution_status == ResolutionStatus.DETERMINISTIC
        assert calc_call.target_entity_id is not None
        assert "add_numbers" in calc_call.target_entity_id
        assert "math_lib.py" in calc_call.target_entity_id

    def test_import_aliases_and_aliased_calls(self, tmp_path: Path, orchestrator: ParsingOrchestrator):
        repo_dir = tmp_path / "alias_repo"
        repo_dir.mkdir()

        (repo_dir / "service.py").write_text(
            '''def fetch_user_data():
    return {"name": "Alice"}
'''
        )

        (repo_dir / "app.py").write_text(
            '''from service import fetch_user_data as get_user

def run():
    return get_user()
'''
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, "alias_repo")
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        call = next(
            c for c in graph.relationships
            if c.relationship_type == RelationshipType.CALLS and c.source_file == "app.py"
        )
        assert call.resolution_status == ResolutionStatus.DETERMINISTIC
        assert "fetch_user_data" in (call.target_entity_id or "")

    def test_relative_imports_and_calls(self, tmp_path: Path, orchestrator: ParsingOrchestrator):
        repo_dir = tmp_path / "pkg_repo"
        core_dir = repo_dir / "pkg" / "core"
        core_dir.mkdir(parents=True)
        sub_dir = repo_dir / "pkg" / "sub"
        sub_dir.mkdir(parents=True)

        (repo_dir / "pkg" / "__init__.py").write_text("")
        (core_dir / "__init__.py").write_text("")
        (sub_dir / "__init__.py").write_text("")

        (core_dir / "engine.py").write_text(
            '''def start_engine():
    return True
'''
        )

        # Relative import stepping up to parent package
        (sub_dir / "worker.py").write_text(
            '''from ..core.engine import start_engine

def run_job():
    start_engine()
'''
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, "pkg_repo")
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        # Check call resolution
        call = next(
            c for c in graph.relationships
            if c.relationship_type == RelationshipType.CALLS and c.source_file == "pkg/sub/worker.py"
        )
        assert call.resolution_status == ResolutionStatus.DETERMINISTIC
        assert "start_engine" in (call.target_entity_id or "")
        assert "pkg/core/engine.py" in (call.target_entity_id or "")

    def test_class_inheritance_resolution_local_and_cross_file(self, tmp_path: Path, orchestrator: ParsingOrchestrator):
        repo_dir = tmp_path / "inheritance_repo"
        repo_dir.mkdir()

        (repo_dir / "base_models.py").write_text(
            '''class Entity:
    pass
'''
        )

        (repo_dir / "user_models.py").write_text(
            '''from base_models import Entity

class User(Entity):
    pass

class AdminUser(User):
    pass
'''
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, "inheritance_repo")
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        extends_edges = [r for r in graph.relationships if r.relationship_type == RelationshipType.EXTENDS]
        assert len(extends_edges) == 2

        # Cross-file: User -> Entity
        user_ext = next(e for e in extends_edges if "User" in e.source_symbol_key and "Admin" not in e.source_symbol_key)
        assert user_ext.resolution_status == ResolutionStatus.DETERMINISTIC
        assert "base_models.py" in (user_ext.target_symbol_key or "")

        # Local file: AdminUser -> User
        admin_ext = next(e for e in extends_edges if "AdminUser" in e.source_symbol_key)
        assert admin_ext.resolution_status == ResolutionStatus.DETERMINISTIC
        assert "user_models.py:User" in (admin_ext.target_symbol_key or "")

    def test_self_method_call_resolution_local_and_inherited(self, tmp_path: Path, orchestrator: ParsingOrchestrator):
        repo_dir = tmp_path / "methods_repo"
        repo_dir.mkdir()

        (repo_dir / "pipeline.py").write_text(
            '''class BasePipeline:
    def common_setup(self):
        pass

class DataPipeline(BasePipeline):
    def step_one(self):
        pass

    def run(self):
        self.step_one()
        self.common_setup()
'''
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, "methods_repo")
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        calls = [
            r for r in graph.relationships
            if r.relationship_type == RelationshipType.CALLS and r.source_file == "pipeline.py"
        ]

        # Call to self.step_one() on same class
        step1_call = next(c for c in calls if c.metadata.get("call_type") == "self_method")
        assert step1_call.resolution_status == ResolutionStatus.DETERMINISTIC
        assert "DataPipeline:step_one" in (step1_call.target_entity_id or "")

        # Call to self.common_setup() on inherited class
        setup_call = next(c for c in calls if c.metadata.get("call_type") == "inherited_method")
        assert setup_call.resolution_status == ResolutionStatus.DETERMINISTIC
        assert "BasePipeline:common_setup" in (setup_call.target_entity_id or "")

    def test_shadowed_parameter_call_not_resolved(self, tmp_path: Path, orchestrator: ParsingOrchestrator):
        repo_dir = tmp_path / "shadow_repo"
        repo_dir.mkdir()

        (repo_dir / "shadow.py").write_text(
            '''def real_executor():
    return 1

def run_job(real_executor):
    real_executor()
'''
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, "shadow_repo")
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        call = next(
            c for c in graph.relationships
            if c.relationship_type == RelationshipType.CALLS and c.source_file == "shadow.py"
        )
        # Must be UNRESOLVED_DYNAMIC because parameter shadows function
        assert call.resolution_status == ResolutionStatus.UNRESOLVED_DYNAMIC
        assert call.target_entity_id is None

    def test_circular_imports_handled_safely(self, tmp_path: Path, orchestrator: ParsingOrchestrator):
        repo_dir = tmp_path / "circular_repo"
        repo_dir.mkdir()

        # File A imports File B
        (repo_dir / "mod_a.py").write_text(
            '''from mod_b import get_b

def get_a():
    return get_b()
'''
        )

        # File B imports File A
        (repo_dir / "mod_b.py").write_text(
            '''from mod_a import get_a

def get_b():
    return 42
'''
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, "circular_repo")
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        builder = RelationshipBuilder()
        # Must not raise RecursionError
        graph = builder.build_snapshot_graph(extraction)

        assert graph.total_relationships > 0
        a_calls = [r for r in graph.relationships if r.relationship_type == RelationshipType.CALLS and r.source_file == "mod_a.py"]
        assert len(a_calls) == 1
        assert a_calls[0].resolution_status == ResolutionStatus.DETERMINISTIC
        assert "get_b" in (a_calls[0].target_entity_id or "")

    def test_external_library_imports_and_calls(self, tmp_path: Path, orchestrator: ParsingOrchestrator):
        repo_dir = tmp_path / "external_repo"
        repo_dir.mkdir()

        (repo_dir / "security.py").write_text(
            '''import jwt
from os import environ

def decode_token(token: str):
    jwt.decode(token)
    environ.get("SECRET")
'''
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, "external_repo")
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        # External imports
        ext_imports = [r for r in graph.relationships if r.relationship_type == RelationshipType.IMPORTS]
        assert all(r.resolution_status == ResolutionStatus.UNRESOLVED_EXTERNAL for r in ext_imports)
        assert all(r.target_entity_id is None for r in ext_imports)

        # External calls
        calls = [r for r in graph.relationships if r.relationship_type == RelationshipType.CALLS]
        jwt_call = next(c for c in calls if "jwt.decode" in (c.target_symbol_key or ""))
        assert jwt_call.resolution_status == ResolutionStatus.UNRESOLVED_EXTERNAL
        assert jwt_call.target_entity_id is None
        assert "external:jwt.decode" in (jwt_call.target_symbol_key or "")

    def test_structural_relationships_contains_defines_contains_method(self, tmp_path: Path, orchestrator: ParsingOrchestrator):
        repo_dir = tmp_path / "struct_repo"
        repo_dir.mkdir()

        (repo_dir / "module.py").write_text(
            '''class Widget:
    def render(self):
        pass

def free_func():
    pass
'''
        )

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(repo_dir, "struct_repo")
        extraction = orchestrator.parse_snapshot(manifest, repo_dir)

        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)

        types = {r.relationship_type for r in graph.relationships}
        assert RelationshipType.CONTAINS in types
        assert RelationshipType.DEFINES in types
        assert RelationshipType.CONTAINS_METHOD in types

        # CONTAINS: Snapshot -> SourceFile
        contains = next(r for r in graph.relationships if r.relationship_type == RelationshipType.CONTAINS)
        assert contains.source_entity_id == f"snapshot:{manifest.snapshot_id}"
        assert contains.target_entity_id == f"file:{manifest.snapshot_id}:module.py"

        # CONTAINS_METHOD: Widget -> render
        contains_m = next(r for r in graph.relationships if r.relationship_type == RelationshipType.CONTAINS_METHOD)
        assert "Widget" in contains_m.source_entity_id
        assert "render" in contains_m.target_entity_id
