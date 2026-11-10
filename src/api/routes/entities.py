"""
Entity routes for GraphTrace AI API.

Provides granular code symbol lookup, caller discovery, callee exploration,
multi-hop dependency traversal, and class inheritance hierarchies.
"""

import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.graph.graph_reader import GraphReader
from src.traversal.traversal_service import TraversalService
from src.traversal.models import TraversalDirection, TraversalFilter
from src.impact.impact_analyzer import ImpactAnalyzer, EntityNotFoundError
from src.impact.models import ImpactFilter, ImpactEvidence, ImpactedEntity
from src.api.dependencies import (
    get_graph_reader,
    get_traversal_service,
    get_impact_analyzer,
    get_test_intelligence_service,
)
from src.testing.test_intelligence_service import TestIntelligenceService
from src.api.schemas.response import (
    CalleeItemResponse,
    CallerItemResponse,
    ClassHierarchyResponse,
    DependencyGraphResponse,
    EntityDetailResponse,
    ImpactAnalysisResponse,
    ImpactedEntityResponse,
    ImpactEvidenceResponse,
    ImpactedTestEvidenceResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/entities", tags=["Entities"])


@router.get(
    "/{entity_id:path}/dependencies",
    response_model=DependencyGraphResponse,
    summary="Traverse multi-hop dependencies",
    description="Traverses dependencies starting from the specified entity up to a maximum depth with cycle-safety.",
)
def get_entity_dependencies(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    direction: TraversalDirection = Query(TraversalDirection.OUTGOING, description="Traversal direction: outgoing, incoming, both"),
    max_depth: int = Query(1, ge=1, le=10, description="Maximum traversal depth (1-10 hops)"),
    relationship_types: Optional[List[str]] = Query(None, description="Allowed relationship types (e.g. CALLS, IMPORTS)"),
    include_heuristic: bool = Query(False, description="Whether to include heuristic relationships"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum dependencies to return"),
    reader: GraphReader = Depends(get_graph_reader),
    traversal_service: TraversalService = Depends(get_traversal_service),
) -> DependencyGraphResponse:
    """
    Explore multi-hop dependencies for a given entity.
    """
    resolved_snapshot_id = snapshot_id
    if not resolved_snapshot_id:
        entity = reader.get_entity(entity_id)
        if not entity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Entity '{entity_id}' not found.",
            )
        resolved_snapshot_id = entity.snapshot_id

    if not resolved_snapshot_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine snapshot ID for entity. Please supply 'snapshot_id' query parameter.",
        )

    rel_types = tuple(relationship_types) if relationship_types else ("CALLS",)

    try:
        filter_opts = TraversalFilter(
            snapshot_id=resolved_snapshot_id,
            relationship_types=rel_types,
            direction=direction,
            max_depth=max_depth,
            limit=limit,
            include_heuristic=include_heuristic,
        )
        result = traversal_service.traverse(entity_id=entity_id, filter_opts=filter_opts)
    except (ValueError, HTTPException):
        raise
    except Exception as e:
        logger.exception("Error executing dependency traversal for entity %s: %s", entity_id, e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Dependency traversal failed: {str(e)}",
        ) from e

    return DependencyGraphResponse(
        root_entity_id=result.root_entity_id,
        snapshot_id=result.snapshot_id,
        direction=result.direction.value,
        max_depth_reached=result.max_depth_reached,
        total_entities=result.total_entities,
        total_edges=result.total_edges,
        entities=result.entities,
        edges=result.edges,
    )


@router.get(
    "/{entity_id:path}/callers",
    response_model=List[CallerItemResponse],
    summary="Get direct callers of an entity",
    description="Returns all functions or methods directly invoking the target entity within a snapshot.",
)
def get_entity_callers(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    reader: GraphReader = Depends(get_graph_reader),
) -> List[CallerItemResponse]:
    """
    Retrieve direct callers for a function or method.
    """
    resolved_snapshot_id = snapshot_id
    if not resolved_snapshot_id:
        entity = reader.get_entity(entity_id)
        if not entity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Entity '{entity_id}' not found.",
            )
        resolved_snapshot_id = entity.snapshot_id

    if not resolved_snapshot_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine snapshot ID for entity. Please supply 'snapshot_id' query parameter.",
        )

    callers = reader.find_incoming_callers(entity_id=entity_id, snapshot_id=resolved_snapshot_id)
    return [
        CallerItemResponse(
            caller_id=c.caller_id,
            caller_name=c.caller_name,
            caller_type=c.caller_type,
            caller_file=c.caller_file,
            caller_start_line=c.caller_start_line,
            call_site_line=c.call_site_line,
            call_site_column=c.call_site_column,
            relationship_id=c.relationship_id,
            confidence=c.confidence,
        )
        for c in callers
    ]


@router.get(
    "/{entity_id:path}/callees",
    response_model=List[CalleeItemResponse],
    summary="Get direct callees and outgoing dependencies of an entity",
    description="Returns all functions, methods, or classes directly referenced or invoked by this entity.",
)
def get_entity_callees(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    reader: GraphReader = Depends(get_graph_reader),
) -> List[CalleeItemResponse]:
    """
    Retrieve direct callees and outgoing dependencies from an entity.
    """
    resolved_snapshot_id = snapshot_id
    if not resolved_snapshot_id:
        entity = reader.get_entity(entity_id)
        if not entity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Entity '{entity_id}' not found.",
            )
        resolved_snapshot_id = entity.snapshot_id

    if not resolved_snapshot_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine snapshot ID for entity. Please supply 'snapshot_id' query parameter.",
        )

    callees = reader.find_outgoing_dependencies(entity_id=entity_id, snapshot_id=resolved_snapshot_id)
    return [
        CalleeItemResponse(
            target_id=c.target_id,
            target_name=c.target_name,
            target_type=c.target_type,
            relationship_type=c.relationship_type,
            target_file=c.target_file,
            target_start_line=c.target_start_line,
            relationship_id=c.relationship_id,
        )
        for c in callees
    ]


@router.get(
    "/{entity_id:path}/hierarchy",
    response_model=ClassHierarchyResponse,
    summary="Get class inheritance hierarchy",
    description="Returns direct parents, ancestors, children, and descendants for a class entity.",
)
def get_entity_class_hierarchy(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    max_depth: int = Query(5, ge=1, le=10, description="Max inheritance depth to explore"),
    limit: int = Query(100, ge=1, le=1000, description="Max classes to return"),
    include_heuristic: bool = Query(False, description="Whether to include heuristic relationships"),
    reader: GraphReader = Depends(get_graph_reader),
    traversal_service: TraversalService = Depends(get_traversal_service),
) -> ClassHierarchyResponse:
    """
    Retrieve inheritance hierarchy tree for a class entity.
    """
    resolved_snapshot_id = snapshot_id
    if not resolved_snapshot_id:
        entity = reader.get_entity(entity_id)
        if not entity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Entity '{entity_id}' not found.",
            )
        resolved_snapshot_id = entity.snapshot_id

    if not resolved_snapshot_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine snapshot ID for entity. Please supply 'snapshot_id' query parameter.",
        )

    try:
        res = traversal_service.get_class_hierarchy(
            class_id=entity_id,
            snapshot_id=resolved_snapshot_id,
            max_depth=max_depth,
            limit=limit,
            include_heuristic=include_heuristic,
        )
    except Exception as e:
        logger.exception("Error exploring class hierarchy for %s: %s", entity_id, e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve class hierarchy: {str(e)}",
        ) from e

    return ClassHierarchyResponse(
        class_id=res.class_id,
        class_name=res.class_name,
        snapshot_id=res.snapshot_id,
        direct_parents=list(res.direct_parents),
        ancestors=list(res.ancestors),
        direct_children=list(res.direct_children),
        descendants=list(res.descendants),
        edges=list(res.edges),
    )


def _map_impact_evidence(ev: ImpactEvidence) -> ImpactEvidenceResponse:
    """Helper to convert domain ImpactEvidence to API response DTO."""
    return ImpactEvidenceResponse(
        relationship_id=ev.relationship_id,
        relationship_type=ev.relationship_type,
        source_entity_id=ev.source_entity_id,
        target_entity_id=ev.target_entity_id,
        source_file=ev.source_file,
        start_line=ev.start_line,
        end_line=ev.end_line,
        start_column=ev.start_column,
        end_column=ev.end_column,
        extraction_method=ev.extraction_method,
        resolution_status=ev.resolution_status,
        relationship_nature=ev.relationship_nature,
        confidence=ev.confidence,
        snapshot_id=ev.snapshot_id,
    )


def _map_impacted_entity(
    ent: ImpactedEntity,
    tests_map: Optional[dict] = None,
) -> ImpactedEntityResponse:
    """Helper to convert domain ImpactedEntity to API response DTO."""
    tests_list = (tests_map.get(ent.entity_id, [])) if tests_map else []
    has_verified = any(t.mapping_status == "verified" for t in tests_list)
    if tests_list:
        summary = f"{len(tests_list)} test(s) associated" + (" (verified)" if has_verified else " (proposed)")
    else:
        summary = "No verified test mapping identified"

    test_dtos = [
        ImpactedTestEvidenceResponse(
            test_entity_id=t.test_entity_id,
            test_name=t.test_name,
            test_file=t.test_file,
            framework=t.framework,
            mapping_status=t.mapping_status,
            mapping_id=t.mapping_id,
            is_direct=t.is_direct,
            evidence=t.evidence,
        )
        for t in tests_list
    ]

    return ImpactedEntityResponse(
        entity_id=ent.entity_id,
        name=ent.name,
        type=ent.type,
        qualified_name=ent.qualified_name,
        file_path=ent.file_path,
        start_line=ent.start_line,
        end_line=ent.end_line,
        depth=ent.depth,
        category=ent.category.value,
        traversed_relationship_types=list(ent.traversed_relationship_types),
        has_heuristic_edge=ent.has_heuristic_edge,
        relationship_nature=ent.relationship_nature,
        resolution_status=ent.resolution_status,
        representative_path=list(ent.representative_path),
        intermediate_entities=list(ent.intermediate_entities),
        evidence=[_map_impact_evidence(ev) for ev in ent.evidence],
        associated_tests=test_dtos,
        has_verified_test=has_verified,
        test_status_summary=summary,
    )


@router.get(
    "/{entity_id:path}/impact",
    response_model=ImpactAnalysisResponse,
    summary="Deterministic change impact analysis",
    description="Identifies code entities potentially affected when the target function, method, class, or module is modified.",
)
def get_entity_impact(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    max_depth: int = Query(3, ge=1, le=10, description="Maximum reverse traversal depth (1-10 hops)"),
    max_entities: int = Query(100, ge=1, le=1000, description="Maximum impacted entities to return"),
    relationship_types: Optional[List[str]] = Query(None, description="Relationship types to traverse (CALLS, IMPORTS, EXTENDS)"),
    include_heuristic: bool = Query(False, description="Whether to include heuristic relationships"),
    reader: GraphReader = Depends(get_graph_reader),
    analyzer: ImpactAnalyzer = Depends(get_impact_analyzer),
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> ImpactAnalysisResponse:
    """
    Perform deterministic change impact analysis for a specified code entity.
    """
    resolved_snapshot_id = snapshot_id
    if not resolved_snapshot_id:
        entity = reader.get_entity(entity_id)
        if not entity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Entity '{entity_id}' not found.",
            )
        resolved_snapshot_id = entity.snapshot_id

    if not resolved_snapshot_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine snapshot ID for entity. Please supply 'snapshot_id' query parameter.",
        )

    # Confirm snapshot exists and is completed
    snapshot = reader.get_snapshot(resolved_snapshot_id)
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{resolved_snapshot_id}' not found.",
        )
    if snapshot.status.value != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Snapshot '{resolved_snapshot_id}' is in '{snapshot.status.value}' state. Impact analysis requires a completed snapshot.",
        )

    rel_types: List[str] = []
    if relationship_types:
        for item in relationship_types:
            for part in item.split(","):
                cleaned = part.strip()
                if cleaned:
                    rel_types.append(cleaned)
    if not rel_types:
        rel_types = ["CALLS", "IMPORTS", "EXTENDS"]

    try:
        filter_opts = ImpactFilter(
            snapshot_id=resolved_snapshot_id,
            relationship_types=tuple(rel_types),
            max_depth=max_depth,
            max_entities=max_entities,
            include_heuristic=include_heuristic,
        )
        result = analyzer.analyze_impact(target_entity_id=entity_id, filter_opts=filter_opts)
    except EntityNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        logger.exception("Error executing impact analysis for entity %s: %s", entity_id, e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Impact analysis failed: {str(e)}",
        ) from e

    # Fetch test associations for impacted entities (M2.6)
    all_entity_ids = [e.entity_id for e in result.all_entities]
    tests_map = test_service.get_tests_for_impacted_entities(
        snapshot_id=resolved_snapshot_id,
        entity_ids=all_entity_ids,
    )

    total_tests_count = sum(len(tl) for tl in tests_map.values())
    untested_count = sum(
        1 for e in result.all_entities
        if not any(t.mapping_status == "verified" for t in tests_map.get(e.entity_id, []))
    )

    return ImpactAnalysisResponse(
        target_entity_id=result.target_entity_id,
        target_name=result.target_name,
        target_type=result.target_type,
        target_file_path=result.target_file_path,
        target_start_line=result.target_start_line,
        target_end_line=result.target_end_line,
        snapshot_id=result.snapshot_id,
        max_depth_requested=result.max_depth_requested,
        max_depth_reached=result.max_depth_reached,
        total_impacted=result.total_impacted,
        direct_impact_count=result.direct_impact_count,
        transitive_impact_count=result.transitive_impact_count,
        heuristic_impact_count=result.heuristic_impact_count,
        direct_entities=[_map_impacted_entity(e, tests_map) for e in result.direct_entities],
        transitive_entities=[_map_impacted_entity(e, tests_map) for e in result.transitive_entities],
        heuristic_entities=[_map_impacted_entity(e, tests_map) for e in result.heuristic_entities],
        all_entities=[_map_impacted_entity(e, tests_map) for e in result.all_entities],
        edges=[_map_impact_evidence(e) for e in result.edges],
        total_tests_identified=total_tests_count,
        impacted_entities_without_verified_tests=untested_count,
    )


@router.get(
    "/{entity_id:path}",
    response_model=EntityDetailResponse,
    summary="Get entity details by identifier",
    description="Returns detailed metadata, source coordinates, qualified name, and symbol key for a code entity.",
)
def get_entity_detail(
    entity_id: str,
    reader: GraphReader = Depends(get_graph_reader),
) -> EntityDetailResponse:
    """
    Retrieve entity details for a specified code symbol node.
    """
    entity = reader.get_entity(entity_id)
    if not entity:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity '{entity_id}' not found.",
        )

    return EntityDetailResponse(
        id=entity.id,
        name=entity.name,
        qualified_name=entity.qualified_name,
        type=entity.label,
        file_path=entity.file_path,
        start_line=entity.start_line,
        end_line=entity.end_line,
        symbol_key=entity.symbol_key,
        snapshot_id=entity.snapshot_id,
        docstring=entity.docstring,
    )
