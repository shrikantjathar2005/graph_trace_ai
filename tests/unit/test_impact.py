"""
Unit tests for the Deterministic Change Impact Analysis Engine (Milestone 2.4).

Verifies domain models, relationship allowlist validation, query construction,
impact categorization (direct vs transitive vs heuristic), minimum depth assignment,
path deduplication, cycle safety, and evidence preservation with mocked Neo4j repository.
"""

from unittest.mock import MagicMock
import pytest

from src.impact.models import (
    ImpactAnalysisResult,
    ImpactCategory,
    ImpactEvidence,
    ImpactFilter,
    ImpactedEntity,
)
from src.impact.impact_analyzer import ImpactAnalyzer, EntityNotFoundError
from src.impact import queries


# ==============================================================================
# 1. Domain Model and Query Validation Tests
# ==============================================================================

class TestImpactFilterAndQueries:
    """Verifies search bounds, parameter validation, and Cypher query generators."""

    def test_impact_filter_defaults(self):
        f = ImpactFilter(snapshot_id="snap_123")
        assert f.snapshot_id == "snap_123"
        assert f.relationship_types == ("CALLS", "IMPORTS", "EXTENDS")
        assert f.max_depth == 3
        assert f.max_entities == 100
        assert f.include_heuristic is False

    def test_impact_filter_bounds_enforcement(self):
        with pytest.raises(ValueError):
            ImpactFilter(snapshot_id="snap_123", max_depth=0)
        with pytest.raises(ValueError):
            ImpactFilter(snapshot_id="snap_123", max_depth=11)
        with pytest.raises(ValueError):
            ImpactFilter(snapshot_id="snap_123", max_entities=0)
        with pytest.raises(ValueError):
            ImpactFilter(snapshot_id="snap_123", max_entities=1001)

    def test_impact_filter_immutability(self):
        f = ImpactFilter(snapshot_id="snap_123")
        with pytest.raises(Exception):
            f.max_depth = 5

    def test_validate_impact_relationship_types_valid(self):
        res = queries.validate_impact_relationship_types(["CALLS", "IMPORTS"])
        assert res == ["CALLS", "IMPORTS"]

        res2 = queries.validate_impact_relationship_types(["EXTENDS"])
        assert res2 == ["EXTENDS"]

    def test_validate_impact_relationship_types_invalid(self):
        # Disallowed semantic type (CONTAINS is structural, not impact dependency)
        with pytest.raises(ValueError) as exc:
            queries.validate_impact_relationship_types(["CONTAINS"])
        assert "Unsupported impact relationship type 'CONTAINS'" in str(exc.value)

        # Malicious Cypher injection string
        with pytest.raises(ValueError):
            queries.validate_impact_relationship_types(["CALLS; DROP ALL;"])

    def test_validate_impact_relationship_types_empty_raises(self):
        with pytest.raises(ValueError) as exc:
            queries.validate_impact_relationship_types([])
        assert "At least one valid impact relationship type" in str(exc.value)

    def test_query_builder_structure_and_direction(self):
        query = queries.build_impact_analysis_query(["CALLS", "EXTENDS"], max_depth=4)
        assert "MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})" in query
        assert "MATCH (target {id: $target_entity_id, snapshot_id: $snapshot_id})" in query
        # Verifies reverse traversal: (impacted)-[rels:CALLS|EXTENDS*1..4]->(target)
        assert "MATCH path = (impacted)-[rels:CALLS|EXTENDS*1..4]->(target)" in query
        assert "WHERE impacted.id <> $target_entity_id" in query
        assert "ORDER BY depth ASC" in query


# ==============================================================================
# 2. Mocked ImpactAnalyzer Service Tests
# ==============================================================================

class TestImpactAnalyzerMocked:
    """Verifies analyzer business logic, deduplication, categorization, and evidence preservation."""

    @pytest.fixture
    def mock_repo(self):
        return MagicMock()

    @pytest.fixture
    def analyzer(self, mock_repo):
        return ImpactAnalyzer(mock_repo)

    def test_missing_target_entity_raises_not_found(self, analyzer, mock_repo):
        # Target metadata query returns empty
        mock_repo.execute_read.return_value = []
        filter_opts = ImpactFilter(snapshot_id="snap_1")

        with pytest.raises(EntityNotFoundError) as exc:
            analyzer.analyze_impact("func:snap_1:app.py:missing", filter_opts)
        assert "Target entity 'func:snap_1:app.py:missing' not found" in str(exc.value)

    def test_empty_impact_result(self, analyzer, mock_repo):
        # Target exists, but has no incoming callers or dependents
        mock_repo.execute_read.side_effect = [
            # 1. Target metadata
            [{"name": "orphan_func", "type": "Function", "file_path": "orphan.py", "start_line": 10, "end_line": 20}],
            # 2. Impact path records
            [],
        ]
        filter_opts = ImpactFilter(snapshot_id="snap_1")
        result = analyzer.analyze_impact("func:snap_1:orphan.py:orphan_func", filter_opts)

        assert result.total_impacted == 0
        assert result.direct_impact_count == 0
        assert result.transitive_impact_count == 0
        assert result.heuristic_impact_count == 0
        assert len(result.all_entities) == 0
        assert len(result.edges) == 0
        assert result.target_name == "orphan_func"

    def test_direct_dependencies_depth_1(self, analyzer, mock_repo):
        target_id = "func:snap_1:auth.py:verify_token"
        caller_id = "func:snap_1:routes.py:login"

        mock_repo.execute_read.side_effect = [
            # Target metadata
            [{"name": "verify_token", "type": "Function", "file_path": "auth.py", "start_line": 15, "end_line": 30}],
            # Path records: 1-hop path from login -> verify_token
            [{
                "nodes": [
                    {"id": caller_id, "name": "login", "type": "Function", "file_path": "routes.py", "start_line": 40, "end_line": 60, "qualified_name": "login"},
                    {"id": target_id, "name": "verify_token", "type": "Function", "file_path": "auth.py", "start_line": 15, "end_line": 30, "qualified_name": "verify_token"}
                ],
                "edges": [{
                    "relationship_id": "rel_call_1",
                    "source_entity_id": caller_id,
                    "target_entity_id": target_id,
                    "relationship_type": "CALLS",
                    "source_file": "routes.py",
                    "start_line": 45,
                    "end_line": 45,
                    "extraction_method": "tree_sitter_ast",
                    "resolution_status": "deterministic",
                    "relationship_nature": "deterministic",
                    "confidence": 1.0,
                    "snapshot_id": "snap_1"
                }],
                "depth": 1
            }]
        ]

        filter_opts = ImpactFilter(snapshot_id="snap_1", max_depth=3)
        res = analyzer.analyze_impact(target_id, filter_opts)

        assert res.total_impacted == 1
        assert res.direct_impact_count == 1
        assert res.transitive_impact_count == 0
        assert res.max_depth_reached == 1

        ent = res.all_entities[0]
        assert ent.entity_id == caller_id
        assert ent.name == "login"
        assert ent.depth == 1
        assert ent.category == ImpactCategory.DIRECT
        assert ent.traversed_relationship_types == ("CALLS",)
        assert ent.representative_path == (caller_id, target_id)
        assert len(ent.evidence) == 1
        assert ent.evidence[0].relationship_id == "rel_call_1"

    def test_transitive_multi_hop_dependencies(self, analyzer, mock_repo):
        target_id = "func:snap_1:db.py:query"
        intermediate_id = "func:snap_1:service.py:fetch_user"
        top_caller_id = "func:snap_1:api.py:get_profile"

        mock_repo.execute_read.side_effect = [
            # Target metadata
            [{"name": "query", "type": "Function", "file_path": "db.py", "start_line": 5, "end_line": 20}],
            # Path records: Depth 1 (service -> db) and Depth 2 (api -> service -> db)
            [
                {
                    "nodes": [
                        {"id": intermediate_id, "name": "fetch_user", "type": "Function", "file_path": "service.py", "start_line": 10, "end_line": 25},
                        {"id": target_id, "name": "query", "type": "Function", "file_path": "db.py", "start_line": 5, "end_line": 20}
                    ],
                    "edges": [{
                        "relationship_id": "rel_1",
                        "source_entity_id": intermediate_id,
                        "target_entity_id": target_id,
                        "relationship_type": "CALLS",
                        "source_file": "service.py",
                        "start_line": 18,
                        "end_line": 18,
                        "resolution_status": "deterministic",
                        "relationship_nature": "deterministic",
                        "confidence": 1.0,
                    }],
                    "depth": 1
                },
                {
                    "nodes": [
                        {"id": top_caller_id, "name": "get_profile", "type": "Function", "file_path": "api.py", "start_line": 30, "end_line": 50},
                        {"id": intermediate_id, "name": "fetch_user", "type": "Function", "file_path": "service.py", "start_line": 10, "end_line": 25},
                        {"id": target_id, "name": "query", "type": "Function", "file_path": "db.py", "start_line": 5, "end_line": 20}
                    ],
                    "edges": [
                        {
                            "relationship_id": "rel_2",
                            "source_entity_id": top_caller_id,
                            "target_entity_id": intermediate_id,
                            "relationship_type": "CALLS",
                            "source_file": "api.py",
                            "start_line": 35,
                            "end_line": 35,
                            "resolution_status": "deterministic",
                            "relationship_nature": "deterministic",
                            "confidence": 1.0,
                        },
                        {
                            "relationship_id": "rel_1",
                            "source_entity_id": intermediate_id,
                            "target_entity_id": target_id,
                            "relationship_type": "CALLS",
                            "source_file": "service.py",
                            "start_line": 18,
                            "end_line": 18,
                            "resolution_status": "deterministic",
                            "relationship_nature": "deterministic",
                            "confidence": 1.0,
                        }
                    ],
                    "depth": 2
                }
            ]
        ]

        filter_opts = ImpactFilter(snapshot_id="snap_1", max_depth=3)
        res = analyzer.analyze_impact(target_id, filter_opts)

        assert res.total_impacted == 2
        assert res.direct_impact_count == 1
        assert res.transitive_impact_count == 1
        assert res.max_depth_reached == 2

        # Check direct entity
        assert res.direct_entities[0].entity_id == intermediate_id
        assert res.direct_entities[0].depth == 1
        assert res.direct_entities[0].category == ImpactCategory.DIRECT

        # Check transitive entity
        assert res.transitive_entities[0].entity_id == top_caller_id
        assert res.transitive_entities[0].depth == 2
        assert res.transitive_entities[0].category == ImpactCategory.TRANSITIVE
        assert res.transitive_entities[0].representative_path == (top_caller_id, intermediate_id, target_id)
        assert len(res.transitive_entities[0].evidence) == 2

    def test_multiple_paths_to_same_entity_minimum_depth(self, analyzer, mock_repo):
        """
        Entity A calls Target directly (depth 1), and also calls B which calls Target (depth 2).
        Verifies that A is classified as DIRECT (depth 1) and not overwritten by the longer path.
        """
        target_id = "func:target"
        entity_a = "func:A"
        entity_b = "func:B"

        mock_repo.execute_read.side_effect = [
            [{"name": "target", "type": "Function"}],
            [
                # First path encountered: Depth 1 (A -> Target)
                {
                    "nodes": [{"id": entity_a, "name": "A", "type": "Function"}, {"id": target_id, "name": "target", "type": "Function"}],
                    "edges": [{"relationship_id": "e_a_target", "source_entity_id": entity_a, "target_entity_id": target_id, "relationship_type": "CALLS"}],
                    "depth": 1
                },
                # Second path: Depth 1 (B -> Target)
                {
                    "nodes": [{"id": entity_b, "name": "B", "type": "Function"}, {"id": target_id, "name": "target", "type": "Function"}],
                    "edges": [{"relationship_id": "e_b_target", "source_entity_id": entity_b, "target_entity_id": target_id, "relationship_type": "CALLS"}],
                    "depth": 1
                },
                # Third path: Depth 2 (A -> B -> Target)
                {
                    "nodes": [{"id": entity_a, "name": "A", "type": "Function"}, {"id": entity_b, "name": "B", "type": "Function"}, {"id": target_id, "name": "target", "type": "Function"}],
                    "edges": [
                        {"relationship_id": "e_a_b", "source_entity_id": entity_a, "target_entity_id": entity_b, "relationship_type": "CALLS"},
                        {"relationship_id": "e_b_target", "source_entity_id": entity_b, "target_entity_id": target_id, "relationship_type": "CALLS"}
                    ],
                    "depth": 2
                }
            ]
        ]

        filter_opts = ImpactFilter(snapshot_id="snap_1")
        res = analyzer.analyze_impact(target_id, filter_opts)

        assert res.total_impacted == 2
        ent_a = next(e for e in res.all_entities if e.entity_id == entity_a)
        assert ent_a.depth == 1
        assert ent_a.category == ImpactCategory.DIRECT
        assert ent_a.representative_path == (entity_a, target_id)

    def test_max_entities_limit_enforced(self, analyzer, mock_repo):
        """Verifies traversal respects max_entities cap."""
        mock_repo.execute_read.side_effect = [
            [{"name": "target", "type": "Function"}],
            [
                {
                    "nodes": [{"id": f"func:{i}", "name": f"f_{i}", "type": "Function"}, {"id": "func:target", "name": "target", "type": "Function"}],
                    "edges": [{"relationship_id": f"rel_{i}", "source_entity_id": f"func:{i}", "target_entity_id": "func:target", "relationship_type": "CALLS"}],
                    "depth": 1
                }
                for i in range(10)
            ]
        ]

        filter_opts = ImpactFilter(snapshot_id="snap_1", max_entities=3)
        res = analyzer.analyze_impact("func:target", filter_opts)

        assert res.total_impacted == 3
        assert len(res.all_entities) == 3

    def test_deterministic_vs_heuristic_relationships(self, analyzer, mock_repo):
        """Verifies that heuristic relationships are categorized under ImpactCategory.HEURISTIC."""
        target_id = "func:target"
        caller_heur = "func:caller_heur"

        mock_repo.execute_read.side_effect = [
            [{"name": "target", "type": "Function"}],
            [{
                "nodes": [{"id": caller_heur, "name": "caller_heur", "type": "Function"}, {"id": target_id, "name": "target", "type": "Function"}],
                "edges": [{
                    "relationship_id": "rel_heur",
                    "source_entity_id": caller_heur,
                    "target_entity_id": target_id,
                    "relationship_type": "CALLS",
                    "relationship_nature": "inferred",
                    "resolution_status": "ambiguous",
                    "confidence": 0.6
                }],
                "depth": 1
            }]
        ]

        filter_opts = ImpactFilter(snapshot_id="snap_1", include_heuristic=True)
        res = analyzer.analyze_impact(target_id, filter_opts)

        assert res.total_impacted == 1
        assert res.heuristic_impact_count == 1
        assert res.direct_impact_count == 0

        ent = res.heuristic_entities[0]
        assert ent.category == ImpactCategory.HEURISTIC
        assert ent.has_heuristic_edge is True
        assert ent.relationship_nature == "heuristic"

    def test_self_referencing_cycle_excluded(self, analyzer, mock_repo):
        """Verifies that an entity calling itself recursively is not listed as impacting itself."""
        target_id = "func:recursive"

        mock_repo.execute_read.side_effect = [
            [{"name": "recursive", "type": "Function"}],
            [{
                "nodes": [{"id": target_id, "name": "recursive", "type": "Function"}, {"id": target_id, "name": "recursive", "type": "Function"}],
                "edges": [{"relationship_id": "rel_self", "source_entity_id": target_id, "target_entity_id": target_id, "relationship_type": "CALLS"}],
                "depth": 1
            }]
        ]

        filter_opts = ImpactFilter(snapshot_id="snap_1")
        res = analyzer.analyze_impact(target_id, filter_opts)

        assert res.total_impacted == 0
        assert len(res.all_entities) == 0

    def test_evidence_provenance_preservation(self, analyzer, mock_repo):
        """Verifies that all evidentiary coordinates and metadata are preserved."""
        target_id = "func:target"
        caller_id = "func:caller"

        mock_repo.execute_read.side_effect = [
            [{"name": "target", "type": "Function"}],
            [{
                "nodes": [{"id": caller_id, "name": "caller", "type": "Function"}],
                "edges": [{
                    "relationship_id": "rel_ev_1",
                    "source_entity_id": caller_id,
                    "target_entity_id": target_id,
                    "relationship_type": "CALLS",
                    "source_file": "src/utils.py",
                    "start_line": 88,
                    "end_line": 88,
                    "start_column": 12,
                    "end_column": 24,
                    "extraction_method": "tree_sitter_ast",
                    "resolution_status": "deterministic",
                    "relationship_nature": "deterministic",
                    "confidence": 1.0,
                    "snapshot_id": "snap_1"
                }],
                "depth": 1
            }]
        ]

        filter_opts = ImpactFilter(snapshot_id="snap_1")
        res = analyzer.analyze_impact(target_id, filter_opts)

        ev = res.edges[0]
        assert ev.relationship_id == "rel_ev_1"
        assert ev.source_file == "src/utils.py"
        assert ev.start_line == 88
        assert ev.end_line == 88
        assert ev.start_column == 12
        assert ev.end_column == 24
        assert ev.extraction_method == "tree_sitter_ast"
        assert ev.confidence == 1.0

    def test_intermediate_entities_provenance(self, analyzer, mock_repo):
        """Verifies that intermediate entities are extracted in order for multi-hop paths."""
        target_id = "func:target"
        mid_id = "func:middle"
        caller_id = "func:caller"

        mock_repo.execute_read.side_effect = [
            [{"name": "target", "type": "Function"}],
            [{
                "nodes": [
                    {"id": caller_id, "name": "caller", "type": "Function"},
                    {"id": mid_id, "name": "middle", "type": "Function"},
                    {"id": target_id, "name": "target", "type": "Function"},
                ],
                "edges": [
                    {
                        "relationship_id": "r1",
                        "source_entity_id": caller_id,
                        "target_entity_id": mid_id,
                        "relationship_type": "CALLS",
                        "source_file": "caller.py",
                        "start_line": 10,
                        "end_line": 10,
                    },
                    {
                        "relationship_id": "r2",
                        "source_entity_id": mid_id,
                        "target_entity_id": target_id,
                        "relationship_type": "CALLS",
                        "source_file": "middle.py",
                        "start_line": 20,
                        "end_line": 20,
                    },
                ],
                "depth": 2,
            }]
        ]

        filter_opts = ImpactFilter(snapshot_id="snap_1")
        res = analyzer.analyze_impact(target_id, filter_opts)
        assert len(res.all_entities) == 1
        caller_entity = res.all_entities[0]
        assert caller_entity.entity_id == caller_id
        assert caller_entity.depth == 2
        assert caller_entity.representative_path == (caller_id, mid_id, target_id)
        assert caller_entity.intermediate_entities == (mid_id,)

    def test_repeated_paths_do_not_consume_entity_limit(self, analyzer, mock_repo):
        """
        Verifies that multiple paths to one entity do not count against max_entities,
        allowing other unique impacted entities to be returned.
        """
        target_id = "func:target"
        entity_a = "func:caller_a"
        entity_b = "func:caller_b"

        mock_repo.execute_read.side_effect = [
            [{"name": "target", "type": "Function"}],
            [
                {
                    "nodes": [{"id": entity_a, "name": "caller_a", "type": "Function"}, {"id": target_id}],
                    "edges": [{"relationship_id": "r_a", "source_entity_id": entity_a, "target_entity_id": target_id, "relationship_type": "CALLS"}],
                    "depth": 1,
                },
                {
                    "nodes": [{"id": entity_b, "name": "caller_b", "type": "Function"}, {"id": target_id}],
                    "edges": [{"relationship_id": "r_b", "source_entity_id": entity_b, "target_entity_id": target_id, "relationship_type": "CALLS"}],
                    "depth": 1,
                },
            ]
        ]

        filter_opts = ImpactFilter(snapshot_id="snap_1", max_entities=2)
        res = analyzer.analyze_impact(target_id, filter_opts)
        assert res.total_impacted == 2
        returned_ids = {e.entity_id for e in res.all_entities}
        assert returned_ids == {entity_a, entity_b}

    def test_query_builder_with_validated_target_label(self):
        """Verifies query builder anchors with node label when known and valid."""
        q = queries.build_impact_analysis_query(["CALLS"], max_depth=3, target_label="Function")
        assert "MATCH (target:Function {id: $target_entity_id, snapshot_id: $snapshot_id})" in q

        # Generic / unknown label does not inject invalid label syntax
        q2 = queries.build_impact_analysis_query(["CALLS"], max_depth=3, target_label=None)
        assert "MATCH (target {id: $target_entity_id, snapshot_id: $snapshot_id})" in q2
