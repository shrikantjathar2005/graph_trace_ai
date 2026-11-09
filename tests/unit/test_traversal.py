"""
Unit tests for the Graph Traversal & Dependency Intelligence Engine (M1 Task 5).

Verifies traversal models, parameter bounds, allowlist validation, Cypher query generators,
evidentiary mappers, and service behavior with mocked Neo4j repository layer.
"""

from unittest.mock import MagicMock
import pytest

from src.graph.models import EvidenceRelationship
from src.traversal.models import (
    DependencyCycle,
    EntityPath,
    TraversalDirection,
    TraversalFilter,
    TraversedEdge,
    TraversedEntity,
)
from src.traversal import queries
from src.traversal.mappers import (
    map_dict_to_evidence,
    map_dict_to_traversed_edge,
    map_dict_to_traversed_entity,
)
from src.traversal.dependency_service import DependencyService
from src.traversal.path_finder import PathFinder
from src.traversal.cycle_detector import CycleDetector
from src.traversal.hierarchy_service import HierarchyService
from src.traversal.traversal_service import TraversalService


# ==============================================================================
# 1. Traversal Model & Filter Validation Tests
# ==============================================================================

class TestTraversalFilterValidation:
    """Verifies search bounds, direction validation, and immutability."""

    def test_filter_defaults(self):
        f = TraversalFilter(snapshot_id="snap1")
        assert f.snapshot_id == "snap1"
        assert f.relationship_types == ("CALLS",)
        assert f.direction == TraversalDirection.OUTGOING
        assert f.max_depth == 3
        assert f.limit == 100
        assert f.include_heuristic is False

    def test_filter_bounds_enforcement(self):
        # max_depth must be between 1 and 10
        with pytest.raises(ValueError):
            TraversalFilter(snapshot_id="snap1", max_depth=0)
        with pytest.raises(ValueError):
            TraversalFilter(snapshot_id="snap1", max_depth=11)

        # limit must be between 1 and 1000
        with pytest.raises(ValueError):
            TraversalFilter(snapshot_id="snap1", limit=0)
        with pytest.raises(ValueError):
            TraversalFilter(snapshot_id="snap1", limit=1001)

    def test_filter_immutability(self):
        f = TraversalFilter(snapshot_id="snap1")
        with pytest.raises(Exception):
            f.max_depth = 5  # Frozen model


# ==============================================================================
# 2. Query Builder & Allowlist Security Tests
# ==============================================================================

class TestQueryBuilderSecurity:
    """Verifies Cypher generation security and allowlist enforcement."""

    def test_allowlist_validation_accepts_valid_types(self):
        valid = queries.validate_and_format_rel_types(["CALLS", "IMPORTS", "EXTENDS"])
        assert valid == ["CALLS", "IMPORTS", "EXTENDS"]

    def test_allowlist_validation_rejects_malicious_type(self):
        with pytest.raises(ValueError, match="Disallowed relationship type"):
            queries.validate_and_format_rel_types(["CALLS; DROP DATABASE;"])

    def test_allowlist_validation_rejects_empty_list(self):
        with pytest.raises(ValueError, match="At least one valid relationship type"):
            queries.validate_and_format_rel_types([])

    def test_query_generators_clamp_depth_and_enforce_completed_snapshot(self):
        # build_multihop_outgoing_query
        q1 = queries.build_multihop_outgoing_query(max_depth=5)
        assert "MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})" in q1
        assert "*1..5" in q1

        # build_path_finding_query clamps 15 to 10
        q2 = queries.build_path_finding_query(max_depth=15)
        assert "*1..10" in q2
        assert "MATCH (src {id: $start_entity_id, snapshot_id: $snapshot_id})" in q2
        assert "MATCH (tgt {id: $target_entity_id, snapshot_id: $snapshot_id})" in q2

        # build_cycle_detection_query
        q3 = queries.build_cycle_detection_query("CALLS", max_depth=4)
        assert "-[rels:CALLS*1..4]->" in q3

        # build_ancestor_hierarchy_query
        q4 = queries.build_ancestor_hierarchy_query(max_depth=3)
        assert "-[rels:EXTENDS*1..3]->(anc:Class)" in q4


# ==============================================================================
# 3. Evidentiary Mappers Tests
# ==============================================================================

class TestEvidentiaryMappers:
    """Verifies conversion of raw Cypher dicts into immutable typed models."""

    def test_map_dict_to_evidence_and_edge(self):
        raw = {
            "relationship_id": "rel:snap1:calls:1",
            "source_entity_id": "func:snap1:a",
            "target_entity_id": "func:snap1:b",
            "relationship_type": "CALLS",
            "source_file": "app.py",
            "start_line": 10,
            "end_line": 10,
            "start_column": 4,
            "end_column": 12,
            "extraction_method": "tree_sitter_ast",
            "resolution_status": "deterministic",
            "relationship_nature": "deterministic",
            "confidence": 1.0,
            "snapshot_id": "snap1",
        }
        edge = map_dict_to_traversed_edge(raw, depth=2)
        assert edge.relationship_id == "rel:snap1:calls:1"
        assert edge.source_id == "func:snap1:a"
        assert edge.target_id == "func:snap1:b"
        assert edge.depth == 2
        assert edge.evidence.start_column == 4
        assert edge.evidence.confidence == 1.0

    def test_map_dict_to_traversed_entity(self):
        raw = {
            "id": "class:snap1:models.py:User",
            "name": "User",
            "type": "Class",
            "file_path": "models.py",
            "start_line": 5,
            "end_line": 25,
            "symbol_key": "class:models.py:User",
        }
        ent = map_dict_to_traversed_entity(raw, depth=1)
        assert ent.id == "class:snap1:models.py:User"
        assert ent.name == "User"
        assert ent.label == "Class"
        assert ent.start_line == 5
        assert ent.depth == 1


# ==============================================================================
# 4. Mocked Traversal Services Integration Tests
# ==============================================================================

class TestMockedTraversalServices:
    """Verifies coordinator and subservices dispatch with mocked Neo4j repo."""

    def test_dependency_service_outgoing_mock(self):
        mock_repo = MagicMock()
        mock_repo.execute_read.return_value = [
            {
                "target_id": "func:snap1:b",
                "target_name": "target_fn",
                "target_type": "Function",
                "target_file": "b.py",
                "target_start_line": 10,
                "target_end_line": 15,
                "target_symbol_key": "func:b.py:target_fn",
                "relationship_type": "CALLS",
                "relationship_id": "rel:1",
                "source_file": "a.py",
                "start_line": 5,
                "end_line": 5,
                "start_column": 2,
                "end_column": 10,
                "extraction_method": "ast",
                "resolution_status": "deterministic",
                "relationship_nature": "deterministic",
                "confidence": 1.0,
                "snapshot_id": "snap1",
            }
        ]

        svc = DependencyService(mock_repo)
        filter_opts = TraversalFilter(snapshot_id="snap1", max_depth=1)
        res = svc.get_outgoing_dependencies("func:snap1:a", filter_opts)

        assert res.total_entities == 1
        assert res.total_edges == 1
        assert res.entities[0].id == "func:snap1:b"
        assert res.edges[0].evidence.start_line == 5

    def test_path_finder_mock(self):
        mock_repo = MagicMock()
        mock_repo.execute_read.return_value = [
            {
                "path_length": 2,
                "nodes": [
                    {"id": "func:a", "name": "a", "type": "Function"},
                    {"id": "func:b", "name": "b", "type": "Function"},
                    {"id": "func:c", "name": "c", "type": "Function"},
                ],
                "edges": [
                    {
                        "relationship_id": "r1",
                        "source_entity_id": "func:a",
                        "target_entity_id": "func:b",
                        "relationship_type": "CALLS",
                        "source_file": "a.py",
                        "start_line": 10,
                        "end_line": 10,
                        "snapshot_id": "snap1",
                    },
                    {
                        "relationship_id": "r2",
                        "source_entity_id": "func:b",
                        "target_entity_id": "func:c",
                        "relationship_type": "CALLS",
                        "source_file": "b.py",
                        "start_line": 20,
                        "end_line": 20,
                        "snapshot_id": "snap1",
                    },
                ],
            }
        ]

        finder = PathFinder(mock_repo)
        filter_opts = TraversalFilter(snapshot_id="snap1", max_depth=3)
        res = finder.find_paths("func:a", "func:c", filter_opts)

        assert res.total_paths_found == 1
        assert res.shortest_path_length == 2
        path = res.paths[0]
        assert len(path.nodes) == 3
        assert len(path.edges) == 2
        assert path.nodes[0].id == "func:a"
        assert path.nodes[2].id == "func:c"

    def test_cycle_detector_mock(self):
        mock_repo = MagicMock()
        mock_repo.execute_read.return_value = [
            {
                "cycle_length": 1,
                "nodes": [{"id": "func:rec", "name": "rec", "type": "Function"}, {"id": "func:rec", "name": "rec", "type": "Function"}],
                "edges": [
                    {
                        "relationship_id": "r_self",
                        "source_entity_id": "func:rec",
                        "target_entity_id": "func:rec",
                        "relationship_type": "CALLS",
                        "source_file": "rec.py",
                        "start_line": 5,
                        "end_line": 5,
                        "snapshot_id": "snap1",
                    }
                ],
            }
        ]

        detector = CycleDetector(mock_repo)
        res = detector.detect_cycles("snap1", "CALLS", max_depth=2)

        assert res.has_cycles is True
        assert res.total_cycles == 1
        assert res.cycles[0].length == 1
        assert res.cycles[0].entity_ids == ("func:rec", "func:rec")

    def test_hierarchy_service_mock(self):
        mock_repo = MagicMock()
        # First call is metadata, second is ancestors, third is descendants
        mock_repo.execute_read.side_effect = [
            [{"id": "cls:Child", "name": "Child", "type": "Class"}],
            [
                {
                    "class_id": "cls:Parent",
                    "class_name": "Parent",
                    "file_path": "parent.py",
                    "start_line": 5,
                    "distance": 1,
                    "edges": [
                        {
                            "relationship_id": "rel_ext",
                            "source_entity_id": "cls:Child",
                            "target_entity_id": "cls:Parent",
                            "relationship_type": "EXTENDS",
                            "source_file": "child.py",
                            "start_line": 10,
                            "end_line": 10,
                            "snapshot_id": "snap1",
                        }
                    ],
                }
            ],
            [],  # No descendants
        ]

        svc = HierarchyService(mock_repo)
        res = svc.get_class_hierarchy("cls:Child", "snap1", max_depth=3)

        assert res.class_name == "Child"
        assert len(res.direct_parents) == 1
        assert res.direct_parents[0].class_id == "cls:Parent"
        assert len(res.descendants) == 0
        assert len(res.edges) == 1

    def test_traversal_service_facade(self):
        mock_repo = MagicMock()
        facade = TraversalService(mock_repo)
        assert isinstance(facade.dependencies, DependencyService)
        assert isinstance(facade.paths, PathFinder)
        assert isinstance(facade.cycles, CycleDetector)
        assert isinstance(facade.hierarchy, HierarchyService)
