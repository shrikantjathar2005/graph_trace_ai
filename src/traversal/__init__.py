"""
Graph Traversal & Dependency Intelligence Engine for GraphTrace AI.

Provides high-level graph exploration, multi-hop dependency tracing, path finding,
cycle detection, and class inheritance hierarchies with evidence preservation.
"""

from src.traversal.models import (
    TraversalDirection,
    TraversalFilter,
    TraversedEntity,
    TraversedEdge,
    DependencyGraphResult,
    EntityPath,
    PathResult,
    DependencyCycle,
    CycleDetectionResult,
    ClassHierarchyNode,
    ClassHierarchyResult,
)
from src.traversal.traversal_service import TraversalService
from src.traversal.dependency_service import DependencyService
from src.traversal.path_finder import PathFinder
from src.traversal.cycle_detector import CycleDetector
from src.traversal.hierarchy_service import HierarchyService

__all__ = [
    "TraversalDirection",
    "TraversalFilter",
    "TraversedEntity",
    "TraversedEdge",
    "DependencyGraphResult",
    "EntityPath",
    "PathResult",
    "DependencyCycle",
    "CycleDetectionResult",
    "ClassHierarchyNode",
    "ClassHierarchyResult",
    "TraversalService",
    "DependencyService",
    "PathFinder",
    "CycleDetector",
    "HierarchyService",
]
