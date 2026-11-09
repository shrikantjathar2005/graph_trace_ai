"""
Unified traversal coordinator service for the GraphTrace AI Knowledge Graph.

Orchestrates dependency exploration, path finding, cycle detection, and class inheritance
hierarchies by delegating to specialized traversal subservices.
"""

from typing import Optional, Tuple
import logging

from src.integrations.neo4j.repository import Neo4jRepository
from src.traversal.models import (
    ClassHierarchyResult,
    CycleDetectionResult,
    DependencyGraphResult,
    PathResult,
    TraversalDirection,
    TraversalFilter,
)
from src.traversal.dependency_service import DependencyService
from src.traversal.path_finder import PathFinder
from src.traversal.cycle_detector import CycleDetector
from src.traversal.hierarchy_service import HierarchyService

logger = logging.getLogger(__name__)


class TraversalService:
    """
    Facade service coordinating all graph traversal and dependency reasoning operations.
    """

    def __init__(self, repository: Neo4jRepository):
        """
        Initialize TraversalService and all subordinate traversal domain services.

        Purpose:
            Instantiate the primary traversal entry point and configure subservices.
        Arguments:
            repository: Connected Neo4jRepository instance.
        Return Value:
            None.
        Exceptions Raised:
            None.
        Preconditions:
            repository must be initialized with a running database.
        Postconditions:
            Subservices initialized and ready to handle queries.
        """
        self.repository = repository
        self.dependencies = DependencyService(repository)
        self.paths = PathFinder(repository)
        self.cycles = CycleDetector(repository)
        self.hierarchy = HierarchyService(repository)

    def traverse(
        self,
        entity_id: str,
        filter_opts: TraversalFilter,
    ) -> DependencyGraphResult:
        """
        Execute dependency traversal according to the supplied TraversalFilter.

        Purpose:
            Traverse incoming, outgoing, or bidirectional relationships from an entity.
        Arguments:
            entity_id: Target entity identifier.
            filter_opts: Filter parameters controlling direction, depth, limits, and edge types.
        Return Value:
            DependencyGraphResult with visited entities and evidentiary edges.
        Exceptions Raised:
            ValueError: If filter parameters are invalid.
            GraphQueryError: If the database query fails.
        Preconditions:
            Completed snapshot must exist in Neo4j.
        Postconditions:
            Returns traversal results without modifying graph state.
        """
        return self.dependencies.get_multihop_dependencies(entity_id, filter_opts)

    def find_paths(
        self,
        start_entity_id: str,
        target_entity_id: str,
        filter_opts: TraversalFilter,
    ) -> PathResult:
        """
        Find directed paths connecting two entities within depth and count limits.

        Purpose:
            Determine whether and how two software symbols are connected.
        Arguments:
            start_entity_id: Source entity identifier.
            target_entity_id: Target entity identifier.
            filter_opts: Path boundaries and relationship constraints.
        Return Value:
            PathResult with ordered node sequences and relationship evidence.
        Exceptions Raised:
            ValueError: If parameters or relationship types fail validation.
        Preconditions:
            Completed snapshot must exist.
        Postconditions:
            Returns ordered path results without modifying graph state.
        """
        return self.paths.find_paths(start_entity_id, target_entity_id, filter_opts)

    def detect_cycles(
        self,
        snapshot_id: str,
        relationship_type: str = "CALLS",
        max_depth: int = 5,
        limit: int = 100,
        include_heuristic: bool = False,
    ) -> CycleDetectionResult:
        """
        Identify cyclic dependency loops for a specific relationship type.

        Purpose:
            Discover recursive calls, circular imports, or circular class extensions.
        Arguments:
            snapshot_id: Target completed repository snapshot ID.
            relationship_type: Target edge type to analyze (default 'CALLS').
            max_depth: Maximum cycle length to search (1 to 10).
            limit: Maximum cycles to return.
            include_heuristic: Whether to consider heuristic relationships.
        Return Value:
            CycleDetectionResult containing canonicalized unique cycles.
        Exceptions Raised:
            ValueError: If relationship_type is not allowlisted.
        Preconditions:
            Completed snapshot must exist.
        Postconditions:
            Returns detected cycle structures without modifying graph state.
        """
        return self.cycles.detect_cycles(
            snapshot_id=snapshot_id,
            relationship_type=relationship_type,
            max_depth=max_depth,
            limit=limit,
            include_heuristic=include_heuristic,
        )

    def get_class_hierarchy(
        self,
        class_id: str,
        snapshot_id: str,
        max_depth: int = 5,
        limit: int = 100,
        include_heuristic: bool = False,
    ) -> ClassHierarchyResult:
        """
        Explore superclass and subclass inheritance hierarchies for a class.

        Purpose:
            Identify direct parents, ancestors, direct children, and descendants.
        Arguments:
            class_id: Target class entity identifier.
            snapshot_id: Target completed repository snapshot ID.
            max_depth: Maximum inheritance levels to traverse.
            limit: Maximum class nodes to return.
            include_heuristic: Whether to consider heuristic relationships.
        Return Value:
            ClassHierarchyResult containing hierarchy branches and EXTENDS edge evidence.
        Exceptions Raised:
            GraphQueryError: If query execution fails.
        Preconditions:
            Completed snapshot must exist.
        Postconditions:
            Returns inheritance tree without modifying graph state.
        """
        return self.hierarchy.get_class_hierarchy(
            class_id=class_id,
            snapshot_id=snapshot_id,
            max_depth=max_depth,
            limit=limit,
            include_heuristic=include_heuristic,
        )
