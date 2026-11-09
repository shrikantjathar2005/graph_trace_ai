"""
Live integration tests for the Graph Traversal Engine against local Neo4j Community Edition.

Executes real end-to-end traversal queries against actual persisted software graphs,
testing all 18 mandatory verification scenarios:
1. One-hop incoming dependencies
2. One-hop outgoing dependencies
3. Multi-hop traversal
4. Maximum-depth enforcement
5. Path finding
6. Multiple possible paths (diamond topology)
7. Self-referencing functions (1-node cycle)
8. Two-node cycles (mutual recursion)
9. Multi-node cycles (A -> B -> C -> A)
10. Inheritance traversal (ancestors & descendants)
11. Snapshot isolation
12. Failed snapshot exclusion
13. Heuristic relationship exclusion
14. Same-line call-site evidence preservation
15. Missing entities handling
16. Maximum result count limiting
17. Relationship-type filtering
18. Empty graphs handling
"""

from pathlib import Path
import uuid
import pytest
from neo4j import GraphDatabase

from src.services.ingestion import IngestionService
from src.parsers.base import ParsingOrchestrator
from src.parsers.python.parser import PythonAstParser
from src.resolution.relationship_builder import RelationshipBuilder
from src.resolution.models import (
    ExtractedRelationship,
    RelationshipNature,
    RelationshipType,
    ResolutionStatus,
)
from src.integrations.neo4j.config import get_neo4j_config
from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.integrations.neo4j.repository import Neo4jRepository
from src.graph.schema import SchemaInitializer
from src.graph.graph_writer import GraphWriter
from src.graph.models import SnapshotStatus
from src.traversal.models import (
    TraversalDirection,
    TraversalFilter,
)
from src.traversal.traversal_service import TraversalService


def is_live_neo4j_available() -> bool:
    """Check whether a real local Neo4j instance is responsive."""
    config = get_neo4j_config()
    try:
        auth = (config.user, config.password) if config.password else None
        with GraphDatabase.driver(config.uri, auth=auth, connection_timeout=2.0) as driver:
            driver.verify_connectivity()
            return True
    except Exception:
        return False


NEO4J_AVAILABLE = is_live_neo4j_available()
skip_if_no_neo4j = pytest.mark.skipif(
    not NEO4J_AVAILABLE,
    reason="Local Neo4j instance is not running on bolt://localhost:7687.",
)


@pytest.fixture(scope="module")
def live_driver_factory():
    """Provides a connected Neo4j driver factory for live integration testing."""
    if not NEO4J_AVAILABLE:
        pytest.skip("Local Neo4j instance not available")
    config = get_neo4j_config()
    factory = Neo4jDriverFactory(config)
    yield factory
    factory.close()


@pytest.fixture(scope="module")
def live_repository(live_driver_factory):
    """Provides a Neo4jRepository connected to the live database."""
    return Neo4jRepository(live_driver_factory)


@pytest.fixture(scope="module")
def live_schema(live_repository):
    """Initializes schema constraints and indexes on the live database."""
    initializer = SchemaInitializer(live_repository)
    initializer.initialize_schema()
    return initializer


@pytest.fixture(scope="module")
def synthetic_graph_fixture(live_repository, live_schema, tmp_path_factory):
    """
    Ingests, parses, resolves, and persists a multi-file synthetic repository
    with known deterministic topologies: diamond calls, cycles, inheritance, and sameline calls.
    """
    tmp_dir = tmp_path_factory.mktemp("traversal_repo")
    repo_name = f"traversal_synth_{uuid.uuid4().hex[:8]}"
    repo_dir = tmp_dir / repo_name
    repo_dir.mkdir()

    # 1. Diamond call topology: start -> (branch_a, branch_b) -> leaf
    (repo_dir / "diamond.py").write_text(
        "def start_fn():\n"
        "    branch_a()\n"
        "    branch_b()\n"
        "\n"
        "def branch_a():\n"
        "    leaf_fn()\n"
        "\n"
        "def branch_b():\n"
        "    leaf_fn()\n"
        "\n"
        "def leaf_fn():\n"
        "    return 42\n"
    )

    # 2. Cycles: self, 2-node, 3-node
    (repo_dir / "cycles.py").write_text(
        "def recurse_self():\n"
        "    return recurse_self()\n"
        "\n"
        "def ping():\n"
        "    return pong()\n"
        "\n"
        "def pong():\n"
        "    return ping()\n"
        "\n"
        "def loop_1():\n"
        "    return loop_2()\n"
        "\n"
        "def loop_2():\n"
        "    return loop_3()\n"
        "\n"
        "def loop_3():\n"
        "    return loop_1()\n"
    )

    # 3. Class inheritance hierarchy: Animal -> Mammal -> Dog
    (repo_dir / "hierarchy.py").write_text(
        "class Animal:\n"
        "    def speak(self):\n"
        "        pass\n"
        "\n"
        "class Mammal(Animal):\n"
        "    def feed(self):\n"
        "        pass\n"
        "\n"
        "class Dog(Mammal):\n"
        "    def bark(self):\n"
        "        return 'woof'\n"
    )

    # 4. Same-line calls: helper(1) + helper(2)
    (repo_dir / "sameline.py").write_text(
        "def helper(x):\n"
        "    return x * 2\n"
        "\n"
        "def compute():\n"
        "    return helper(1) + helper(2)\n"
    )

    ingestion = IngestionService()
    manifest = ingestion.ingest_directory(repo_dir, repo_name)
    orchestrator = ParsingOrchestrator([PythonAstParser()])
    extraction = orchestrator.parse_snapshot(manifest, repo_dir)
    builder = RelationshipBuilder()
    graph = builder.build_snapshot_graph(extraction)

    writer = GraphWriter(live_repository)
    res = writer.persist_snapshot(graph, manifest)
    assert res.status == SnapshotStatus.COMPLETED

    yield {
        "repository_id": f"repo:{repo_name}",
        "snapshot_id": manifest.snapshot_id,
        "repo_name": repo_name,
        "graph": graph,
        "manifest": manifest,
    }

    # Teardown: Scoped Cleanup
    live_repository.execute_write(
        "MATCH (n) WHERE n.snapshot_id = $snapshot_id DETACH DELETE n",
        {"snapshot_id": manifest.snapshot_id},
    )
    live_repository.execute_write(
        "MATCH (r:Repository {id: $repo_id}) DETACH DELETE r",
        {"repo_id": f"repo:{repo_name}"},
    )


@pytest.mark.integration
class TestLiveGraphTraversalEngine:
    """Full suite testing the 18 traversal capabilities against live Neo4j."""

    @skip_if_no_neo4j
    def test_1_one_hop_outgoing_dependencies(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        start_fn_id = f"func:{snap_id}:diamond.py:start_fn"
        f = TraversalFilter(
            snapshot_id=snap_id,
            relationship_types=("CALLS",),
            direction=TraversalDirection.OUTGOING,
            max_depth=1,
        )
        res = service.traverse(start_fn_id, f)

        # start_fn directly calls branch_a and branch_b
        assert res.total_entities == 2
        names = {e.name for e in res.entities}
        assert names == {"branch_a", "branch_b"}
        for edge in res.edges:
            assert edge.source_id == start_fn_id
            assert edge.relationship_type == "CALLS"
            assert edge.evidence.start_line in (2, 3)

    @skip_if_no_neo4j
    def test_2_one_hop_incoming_dependencies(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        leaf_fn_id = f"func:{snap_id}:diamond.py:leaf_fn"
        f = TraversalFilter(
            snapshot_id=snap_id,
            relationship_types=("CALLS",),
            direction=TraversalDirection.INCOMING,
            max_depth=1,
        )
        res = service.traverse(leaf_fn_id, f)

        # leaf_fn is directly called by branch_a and branch_b
        assert res.total_entities == 2
        names = {e.name for e in res.entities}
        assert names == {"branch_a", "branch_b"}
        for edge in res.edges:
            assert edge.target_id == leaf_fn_id
            assert edge.relationship_type == "CALLS"

    @skip_if_no_neo4j
    def test_3_multi_hop_traversal(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        start_fn_id = f"func:{snap_id}:diamond.py:start_fn"
        f = TraversalFilter(
            snapshot_id=snap_id,
            relationship_types=("CALLS",),
            direction=TraversalDirection.OUTGOING,
            max_depth=2,
        )
        res = service.traverse(start_fn_id, f)

        # Depth 2 should reach branch_a (d=1), branch_b (d=1), and leaf_fn (d=2)
        assert res.total_entities == 3
        names = {e.name for e in res.entities}
        assert names == {"branch_a", "branch_b", "leaf_fn"}
        leaf_entity = next(e for e in res.entities if e.name == "leaf_fn")
        assert leaf_entity.depth == 2

    @skip_if_no_neo4j
    def test_4_maximum_depth_enforcement(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        start_fn_id = f"func:{snap_id}:diamond.py:start_fn"
        # Depth 1 must strictly NOT include leaf_fn
        f_depth_1 = TraversalFilter(
            snapshot_id=snap_id,
            relationship_types=("CALLS",),
            direction=TraversalDirection.OUTGOING,
            max_depth=1,
        )
        res1 = service.traverse(start_fn_id, f_depth_1)
        assert "leaf_fn" not in {e.name for e in res1.entities}

    @skip_if_no_neo4j
    def test_5_path_finding_single_path(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        branch_a_id = f"func:{snap_id}:diamond.py:branch_a"
        leaf_fn_id = f"func:{snap_id}:diamond.py:leaf_fn"

        f = TraversalFilter(snapshot_id=snap_id, relationship_types=("CALLS",), max_depth=3)
        res = service.find_paths(branch_a_id, leaf_fn_id, f)

        assert res.total_paths_found == 1
        assert res.shortest_path_length == 1
        path = res.paths[0]
        assert [n.name for n in path.nodes] == ["branch_a", "leaf_fn"]
        assert len(path.edges) == 1
        assert path.edges[0].evidence.start_line == 6

    @skip_if_no_neo4j
    def test_6_multiple_possible_paths_diamond(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        start_fn_id = f"func:{snap_id}:diamond.py:start_fn"
        leaf_fn_id = f"func:{snap_id}:diamond.py:leaf_fn"

        f = TraversalFilter(snapshot_id=snap_id, relationship_types=("CALLS",), max_depth=3)
        res = service.find_paths(start_fn_id, leaf_fn_id, f)

        # There are 2 paths: start -> branch_a -> leaf and start -> branch_b -> leaf
        assert res.total_paths_found == 2
        assert res.shortest_path_length == 2
        path_intermediaries = {p.nodes[1].name for p in res.paths}
        assert path_intermediaries == {"branch_a", "branch_b"}

    @skip_if_no_neo4j
    def test_7_self_referencing_functions(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        res = service.detect_cycles(snapshot_id=snap_id, relationship_type="CALLS", max_depth=3)
        assert res.has_cycles is True

        self_cycles = [c for c in res.cycles if c.length == 1]
        assert len(self_cycles) >= 1
        recurse_cycle = next(c for c in self_cycles if "recurse_self" in c.cycle_id)
        assert recurse_cycle.length == 1
        assert recurse_cycle.edges[0].source_id == recurse_cycle.edges[0].target_id

    @skip_if_no_neo4j
    def test_8_two_node_cycles(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        res = service.detect_cycles(snapshot_id=snap_id, relationship_type="CALLS", max_depth=3)
        two_node_cycles = [c for c in res.cycles if c.length == 2]
        assert len(two_node_cycles) >= 1

        ping_pong_cycle = next(c for c in two_node_cycles if "ping" in c.cycle_id and "pong" in c.cycle_id)
        assert ping_pong_cycle.length == 2
        assert len(ping_pong_cycle.edges) == 2

    @skip_if_no_neo4j
    def test_9_multi_node_cycles(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        res = service.detect_cycles(snapshot_id=snap_id, relationship_type="CALLS", max_depth=5)
        three_node_cycles = [c for c in res.cycles if c.length == 3]
        assert len(three_node_cycles) >= 1

        loop_cycle = next(c for c in three_node_cycles if "loop_1" in c.cycle_id)
        assert loop_cycle.length == 3
        assert len(loop_cycle.edges) == 3

    @skip_if_no_neo4j
    def test_10_inheritance_traversal_ancestors_and_descendants(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        dog_id = f"class:{snap_id}:hierarchy.py:Dog"
        mammal_id = f"class:{snap_id}:hierarchy.py:Mammal"
        animal_id = f"class:{snap_id}:hierarchy.py:Animal"

        # Check Dog hierarchy
        res_dog = service.get_class_hierarchy(dog_id, snap_id, max_depth=4)
        assert res_dog.class_name == "Dog"
        assert len(res_dog.direct_parents) == 1
        assert res_dog.direct_parents[0].class_name == "Mammal"
        assert len(res_dog.ancestors) == 2
        assert [a.class_name for a in res_dog.ancestors] == ["Mammal", "Animal"]
        assert len(res_dog.descendants) == 0

        # Check Animal hierarchy (has descendants)
        res_animal = service.get_class_hierarchy(animal_id, snap_id, max_depth=4)
        assert len(res_animal.ancestors) == 0
        assert len(res_animal.direct_children) == 1
        assert res_animal.direct_children[0].class_name == "Mammal"
        assert len(res_animal.descendants) == 2
        assert [d.class_name for d in res_animal.descendants] == ["Mammal", "Dog"]

    @skip_if_no_neo4j
    def test_11_snapshot_isolation(self, live_repository, synthetic_graph_fixture, tmp_path):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        # Create a second, isolated repository snapshot
        other_repo_name = f"other_repo_{uuid.uuid4().hex[:8]}"
        other_dir = tmp_path / other_repo_name
        other_dir.mkdir()
        (other_dir / "isolated.py").write_text("def isolated_fn():\n    return 999\n")

        ingestion = IngestionService()
        manifest_other = ingestion.ingest_directory(other_dir, other_repo_name)
        orchestrator = ParsingOrchestrator([PythonAstParser()])
        extraction_other = orchestrator.parse_snapshot(manifest_other, other_dir)
        builder = RelationshipBuilder()
        graph_other = builder.build_snapshot_graph(extraction_other)
        writer = GraphWriter(live_repository)
        writer.persist_snapshot(graph_other, manifest_other)

        # Querying with snapshot 1 ID must NEVER return isolated_fn from snapshot 2
        f = TraversalFilter(snapshot_id=snap_id, max_depth=3)
        res = service.traverse(f"func:{snap_id}:diamond.py:start_fn", f)
        for e in res.entities:
            assert e.id != f"func:{manifest_other.snapshot_id}:isolated.py:isolated_fn"

        # Cleanup isolated snapshot
        live_repository.execute_write(
            "MATCH (n) WHERE n.snapshot_id = $snapshot_id DETACH DELETE n",
            {"snapshot_id": manifest_other.snapshot_id},
        )
        live_repository.execute_write(
            "MATCH (r:Repository {id: $repo_id}) DETACH DELETE r",
            {"repo_id": f"repo:{other_repo_name}"},
        )

    @skip_if_no_neo4j
    def test_12_failed_snapshot_exclusion(self, live_repository, synthetic_graph_fixture):
        service = TraversalService(live_repository)

        # Artificially create a snapshot in 'failed' status
        failed_snap_id = f"failed_snap_{uuid.uuid4().hex[:8]}"
        live_repository.execute_write(
            "CREATE (s:Snapshot {id: $snap_id, status: 'failed', repository_id: 'dummy'})",
            {"snap_id": failed_snap_id},
        )
        live_repository.execute_write(
            "CREATE (f:Function {id: 'func:failed:orphan', snapshot_id: $snap_id, name: 'orphan'})",
            {"snap_id": failed_snap_id},
        )

        try:
            f = TraversalFilter(snapshot_id=failed_snap_id, max_depth=2)
            res = service.traverse("func:failed:orphan", f)
            assert res.total_entities == 0
            assert res.total_edges == 0

            path_res = service.find_paths("func:failed:orphan", "any_target", f)
            assert path_res.total_paths_found == 0

            cycle_res = service.detect_cycles(failed_snap_id)
            assert cycle_res.total_cycles == 0
        finally:
            live_repository.execute_write(
                "MATCH (n) WHERE n.snapshot_id = $snap_id DETACH DELETE n",
                {"snap_id": failed_snap_id},
            )

    @skip_if_no_neo4j
    def test_13_heuristic_relationship_exclusion(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        # Inject a synthetic heuristic edge into the snapshot
        src_id = f"func:{snap_id}:diamond.py:start_fn"
        heuristic_tgt_id = f"func:{snap_id}:heuristic_target"
        rel_id = f"rel:{snap_id}:heuristic_call"

        live_repository.execute_write(
            "CREATE (tgt:Function {id: $tgt_id, snapshot_id: $snap_id, name: 'heuristic_target'})",
            {"tgt_id": heuristic_tgt_id, "snap_id": snap_id},
        )
        live_repository.execute_write(
            "MATCH (src {id: $src_id}), (tgt {id: $tgt_id}) "
            "CREATE (src)-[:CALLS {id: $rel_id, snapshot_id: $snap_id, relationship_nature: 'heuristic', source_file: 'h.py', start_line: 1, end_line: 1}]->(tgt)",
            {"src_id": src_id, "tgt_id": heuristic_tgt_id, "rel_id": rel_id, "snap_id": snap_id},
        )

        try:
            # By default (include_heuristic=False), the heuristic edge must be excluded
            f_deterministic = TraversalFilter(
                snapshot_id=snap_id,
                relationship_types=("CALLS",),
                include_heuristic=False,
                max_depth=1,
            )
            res_det = service.traverse(src_id, f_deterministic)
            assert "heuristic_target" not in {e.name for e in res_det.entities}

            # When explicit opt-in (include_heuristic=True), the edge is included
            f_heuristic = TraversalFilter(
                snapshot_id=snap_id,
                relationship_types=("CALLS",),
                include_heuristic=True,
                max_depth=1,
            )
            res_heu = service.traverse(src_id, f_heuristic)
            assert "heuristic_target" in {e.name for e in res_heu.entities}
        finally:
            live_repository.execute_write(
                "MATCH (n {id: $tgt_id}) DETACH DELETE n",
                {"tgt_id": heuristic_tgt_id},
            )

    @skip_if_no_neo4j
    def test_14_same_line_call_site_evidence_preservation(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        compute_id = f"func:{snap_id}:sameline.py:compute"
        helper_id = f"func:{snap_id}:sameline.py:helper"

        f = TraversalFilter(
            snapshot_id=snap_id,
            relationship_types=("CALLS",),
            direction=TraversalDirection.OUTGOING,
            max_depth=1,
        )
        res = service.traverse(compute_id, f)

        # Both calls to helper on the same line are captured as 2 distinct edges
        assert len(res.edges) == 2
        edges = res.edges
        assert edges[0].relationship_id != edges[1].relationship_id
        assert edges[0].evidence.start_line == 5
        assert edges[1].evidence.start_line == 5
        assert edges[0].evidence.start_column != edges[1].evidence.start_column

    @skip_if_no_neo4j
    def test_15_missing_entities_handling(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        missing_id = f"func:{snap_id}:nonexistent.py:missing_fn"
        f = TraversalFilter(snapshot_id=snap_id, max_depth=2)

        res = service.traverse(missing_id, f)
        assert res.total_entities == 0
        assert res.total_edges == 0

        path_res = service.find_paths(missing_id, f"func:{snap_id}:diamond.py:leaf_fn", f)
        assert path_res.total_paths_found == 0
        assert path_res.shortest_path_length is None

    @skip_if_no_neo4j
    def test_16_maximum_result_count_limiting(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        start_fn_id = f"func:{snap_id}:diamond.py:start_fn"
        leaf_fn_id = f"func:{snap_id}:diamond.py:leaf_fn"

        # Limit to 1 path
        f = TraversalFilter(snapshot_id=snap_id, relationship_types=("CALLS",), max_depth=3, limit=1)
        res = service.find_paths(start_fn_id, leaf_fn_id, f)
        assert res.total_paths_found == 1
        assert len(res.paths) == 1

    @skip_if_no_neo4j
    def test_17_relationship_type_filtering(self, live_repository, synthetic_graph_fixture):
        snap_id = synthetic_graph_fixture["snapshot_id"]
        service = TraversalService(live_repository)

        start_fn_id = f"func:{snap_id}:diamond.py:start_fn"

        # Filter by IMPORTS only: start_fn does not import anything
        f_imports = TraversalFilter(
            snapshot_id=snap_id,
            relationship_types=("IMPORTS",),
            direction=TraversalDirection.OUTGOING,
            max_depth=1,
        )
        res_imports = service.traverse(start_fn_id, f_imports)
        assert res_imports.total_entities == 0
        assert res_imports.total_edges == 0

    @skip_if_no_neo4j
    def test_18_empty_graphs_handling(self, live_repository, tmp_path):
        service = TraversalService(live_repository)

        empty_repo_name = f"empty_repo_{uuid.uuid4().hex[:8]}"
        empty_dir = tmp_path / empty_repo_name
        empty_dir.mkdir()

        ingestion = IngestionService()
        manifest = ingestion.ingest_directory(empty_dir, empty_repo_name)
        orchestrator = ParsingOrchestrator([PythonAstParser()])
        extraction = orchestrator.parse_snapshot(manifest, empty_dir)
        builder = RelationshipBuilder()
        graph = builder.build_snapshot_graph(extraction)
        writer = GraphWriter(live_repository)
        res = writer.persist_snapshot(graph, manifest)
        assert res.status == SnapshotStatus.COMPLETED

        try:
            f = TraversalFilter(snapshot_id=manifest.snapshot_id, max_depth=2)
            trav_res = service.traverse("func:dummy", f)
            assert trav_res.total_entities == 0

            cycle_res = service.detect_cycles(manifest.snapshot_id)
            assert cycle_res.total_cycles == 0
            assert cycle_res.has_cycles is False
        finally:
            live_repository.execute_write(
                "MATCH (n) WHERE n.snapshot_id = $snapshot_id DETACH DELETE n",
                {"snapshot_id": manifest.snapshot_id},
            )
            live_repository.execute_write(
                "MATCH (r:Repository {id: $repo_id}) DETACH DELETE r",
                {"repo_id": f"repo:{empty_repo_name}"},
            )
