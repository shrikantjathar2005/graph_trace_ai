"""
Test Intelligence and Traceability API Routes for GraphTrace AI (Milestone 2.6).

Exposes REST endpoints for discovered tests browsing, test source code viewing,
manual and automated test-to-code mapping verification, forward/reverse test
traceability, unmapped code detection, and auditable test-mapping coverage metrics.
"""

import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.api.dependencies import (
    get_graph_reader,
    get_source_store,
    get_test_intelligence_service,
)
from src.api.schemas.request import (
    CreateTestMappingRequest,
    UpdateTestMappingRequest,
)
from src.api.schemas.response import (
    EntityTestsResponse,
    ForwardTestTraceabilityItemResponse,
    RequirementTestTraceabilityItemResponse,
    SourceCodeResponse,
    SourceLineResponse,
    TestArtifactResponse,
    TestCoverageMetricsResponse,
    TestDetailResponse,
    TestMappingResponse,
    TestTraceabilityItemResponse,
    UnmappedCodeEntityResponse,
)
from src.graph.graph_reader import GraphReader
from src.services.source_store import (
    SourceStore,
    SourceNotFoundError,
    SourcePathSecurityError,
    SourceIntegrityError,
    SourceStoreError,
)
from src.testing.models import (
    CrossRepositoryMappingError,
    HeuristicPromotionError,
    TestFramework,
    TestMappingMethod,
    TestMappingStatus,
    VerificationAttributionError,
)
from src.testing.test_intelligence_service import (
    CodeEntityNotFoundError,
    CrossSnapshotMappingError,
    DuplicateTestMappingError,
    TestIntelligenceService,
    TestMappingNotFoundError,
    TestNotFoundError,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Testing"])


# ==============================================================================
# 1. Snapshot Test Browsing & Coverage Metrics
# ==============================================================================

@router.get(
    "/snapshots/{snapshot_id}/tests",
    response_model=List[TestArtifactResponse],
    summary="List discovered test cases in a snapshot",
    description="Returns all test functions and methods statically identified within the repository snapshot.",
)
def list_snapshot_tests(
    snapshot_id: str,
    framework: Optional[str] = Query(None, description="Filter by test framework: pytest, unittest, unknown, all"),
    limit: int = Query(50, ge=1, le=500, description="Max tests to return"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    reader: GraphReader = Depends(get_graph_reader),
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> List[TestArtifactResponse]:
    """
    List test cases discovered in the specified repository snapshot.
    """
    snapshot = reader.get_snapshot(snapshot_id)
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{snapshot_id}' not found.",
        )
    status_val = snapshot.status.value if hasattr(snapshot.status, "value") else str(snapshot.status)
    if status_val.lower() != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Snapshot '{snapshot_id}' is in '{status_val}' state. Testing queries require a completed snapshot.",
        )

    tests, _ = test_service.list_snapshot_tests(
        snapshot_id=snapshot_id,
        framework=framework,
        limit=limit,
        offset=offset,
    )

    return [
        TestArtifactResponse(
            id=t.id,
            test_name=t.test_name,
            framework=t.framework.value,
            file_path=t.file_path,
            start_line=t.start_line,
            end_line=t.end_line,
            snapshot_id=t.snapshot_id,
            discovery_method=t.discovery_method.value,
            class_name=t.class_name,
            is_nested=t.is_nested,
            docstring=t.docstring,
        )
        for t in tests
    ]


@router.get(
    "/snapshots/{snapshot_id}/testing/coverage",
    response_model=TestCoverageMetricsResponse,
    summary="Get test-mapping coverage metrics for a snapshot",
    description="Returns auditable test coverage metrics including discovered test count, verified mappings, and unmapped production entities.",
)
def get_snapshot_testing_coverage(
    snapshot_id: str,
    reader: GraphReader = Depends(get_graph_reader),
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> TestCoverageMetricsResponse:
    """
    Calculate auditable test-mapping coverage metrics.
    """
    snapshot = reader.get_snapshot(snapshot_id)
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{snapshot_id}' not found.",
        )
    status_val = snapshot.status.value if hasattr(snapshot.status, "value") else str(snapshot.status)
    if status_val.lower() != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Snapshot '{snapshot_id}' is in '{status_val}' state. Testing queries require a completed snapshot.",
        )

    metrics = test_service.get_coverage_metrics(snapshot_id=snapshot_id)
    return TestCoverageMetricsResponse(
        snapshot_id=metrics.snapshot_id,
        repository_id=metrics.repository_id,
        discovered_tests_count=metrics.discovered_tests_count,
        proposed_mappings_count=metrics.proposed_mappings_count,
        verified_mappings_count=metrics.verified_mappings_count,
        rejected_mappings_count=metrics.rejected_mappings_count,
        total_eligible_code_entities=metrics.total_eligible_code_entities,
        code_entities_with_verified_tests=metrics.code_entities_with_verified_tests,
        code_entities_with_proposed_tests=metrics.code_entities_with_proposed_tests,
        unmapped_eligible_code_entities=metrics.unmapped_eligible_code_entities,
        total_requirements=metrics.total_requirements,
        requirements_with_verified_tests=metrics.requirements_with_verified_tests,
        verified_test_mapping_coverage_percentage=metrics.verified_test_mapping_coverage_percentage,
        explanation=metrics.explanation,
    )


@router.get(
    "/snapshots/{snapshot_id}/testing/unmapped",
    response_model=List[UnmappedCodeEntityResponse],
    summary="List eligible production components with no verified test mapping",
    description="Identifies production classes, functions, and methods that lack any verified test association.",
)
def get_unmapped_code_entities(
    snapshot_id: str,
    limit: int = Query(50, ge=1, le=500, description="Max entities to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    reader: GraphReader = Depends(get_graph_reader),
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> List[UnmappedCodeEntityResponse]:
    """
    Retrieve production components with no verified test associations.
    """
    snapshot = reader.get_snapshot(snapshot_id)
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{snapshot_id}' not found.",
        )
    status_val = snapshot.status.value if hasattr(snapshot.status, "value") else str(snapshot.status)
    if status_val.lower() != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Snapshot '{snapshot_id}' is in '{status_val}' state. Testing queries require a completed snapshot.",
        )

    unmapped, _ = test_service.get_unmapped_code_entities(
        snapshot_id=snapshot_id,
        limit=limit,
        offset=offset,
    )

    return [
        UnmappedCodeEntityResponse(
            entity_id=u.entity_id,
            name=u.name,
            type=u.type,
            file_path=u.file_path,
            start_line=u.start_line,
            end_line=u.end_line,
            has_proposed_mapping=u.has_proposed_mapping,
            proposed_test_count=u.proposed_test_count,
        )
        for u in unmapped
    ]


@router.get(
    "/snapshots/{snapshot_id}/testing/requirements",
    response_model=List[RequirementTestTraceabilityItemResponse],
    summary="Requirement-to-Test Traceability Matrix",
    description="Connects requirements through implementing code entities to their associated tests.",
)
def get_requirement_test_traceability(
    snapshot_id: str,
    limit: int = Query(50, ge=1, le=500, description="Max items to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    reader: GraphReader = Depends(get_graph_reader),
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> List[RequirementTestTraceabilityItemResponse]:
    """
    Retrieve Requirement -> Implementation -> Test traceability links.
    """
    snapshot = reader.get_snapshot(snapshot_id)
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{snapshot_id}' not found.",
        )
    status_val = snapshot.status.value if hasattr(snapshot.status, "value") else str(snapshot.status)
    if status_val.lower() != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Snapshot '{snapshot_id}' is in '{status_val}' state. Testing queries require a completed snapshot.",
        )

    items, _ = test_service.get_requirement_test_traceability(
        snapshot_id=snapshot_id,
        limit=limit,
        offset=offset,
    )

    return [
        RequirementTestTraceabilityItemResponse(
            requirement_id=i.requirement_id,
            requirement_title=i.requirement_title,
            requirement_external_id=i.requirement_external_id,
            implementing_entity_id=i.implementing_entity_id,
            implementing_entity_name=i.implementing_entity_name,
            implementing_entity_type=i.implementing_entity_type,
            implementing_file_path=i.implementing_file_path,
            test_entity_id=i.test_entity_id,
            test_name=i.test_name,
            test_file=i.test_file,
            test_mapping_status=i.test_mapping_status,
            has_verified_test=i.has_verified_test,
        )
        for i in items
    ]


# ==============================================================================
# 2. Entity Tests (Forward Traceability: Code -> Tests)
# ==============================================================================

@router.get(
    "/entities/{entity_id:path}/tests",
    response_model=EntityTestsResponse,
    summary="Get tests associated with a code entity",
    description="Returns tests directly exercising or transitively testing the specified function, method, or class.",
)
def get_entity_tests(
    entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from entity if omitted)"),
    reader: GraphReader = Depends(get_graph_reader),
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> EntityTestsResponse:
    """
    Retrieve tests associated with a code entity.
    """
    resolved_snap = snapshot_id
    if not resolved_snap:
        entity = reader.get_entity(entity_id)
        if not entity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Entity '{entity_id}' not found.",
            )
        resolved_snap = entity.snapshot_id

    if not resolved_snap:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine snapshot ID for entity. Please supply 'snapshot_id' query parameter.",
        )

    try:
        items = test_service.get_entity_tests(entity_id=entity_id, snapshot_id=resolved_snap)
    except CodeEntityNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e

    direct_count = sum(1 for i in items if i.is_direct)
    indirect_count = sum(1 for i in items if not i.is_direct)

    mapped_tests = [
        ForwardTestTraceabilityItemResponse(
            test=TestArtifactResponse(
                id=i.test_entity.id,
                test_name=i.test_entity.test_name,
                framework=i.test_entity.framework.value,
                file_path=i.test_entity.file_path,
                start_line=i.test_entity.start_line,
                end_line=i.test_entity.end_line,
                snapshot_id=i.test_entity.snapshot_id,
                discovery_method=i.test_entity.discovery_method.value,
                class_name=i.test_entity.class_name,
                is_nested=i.test_entity.is_nested,
                docstring=i.test_entity.docstring,
            ),
            mapping=TestMappingResponse(
                id=i.mapping.id,
                test_entity_id=i.mapping.test_entity_id,
                code_entity_id=i.mapping.code_entity_id,
                snapshot_id=i.mapping.snapshot_id,
                repository_id=i.mapping.repository_id,
                status=i.mapping.status.value,
                mapping_method=i.mapping.mapping_method.value,
                evidence=i.mapping.evidence,
                confidence=i.mapping.confidence,
                verification_notes=i.mapping.verification_notes,
                created_at=i.mapping.created_at,
                updated_at=i.mapping.updated_at,
                verified_at=i.mapping.verified_at,
                verified_by=i.mapping.verified_by,
            ),
            is_direct=i.is_direct,
        )
        for i in items
    ]

    return EntityTestsResponse(
        entity_id=entity_id,
        snapshot_id=resolved_snap,
        total_tests=len(items),
        direct_tests_count=direct_count,
        indirect_tests_count=indirect_count,
        tests=mapped_tests,
    )


# ==============================================================================
# 3. Test Details, Source Slice & Mapping Endpoints
# ==============================================================================

@router.get(
    "/tests/{test_entity_id:path}/source",
    response_model=SourceCodeResponse,
    summary="Retrieve actual source code slice for a test entity",
    description="Returns verified source text of the test function or method with surrounding context lines.",
)
def get_test_source(
    test_entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from test if omitted)"),
    context_lines: int = Query(5, ge=0, le=50, description="Surrounding context lines"),
    max_lines: int = Query(300, ge=1, le=1000, description="Maximum lines to return"),
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> SourceCodeResponse:
    """
    Retrieve source slice for a test function or method.
    """
    try:
        slice_result = test_service.get_test_source(
            test_entity_id=test_entity_id,
            snapshot_id=snapshot_id,
            context_lines=context_lines,
            max_lines=max_lines,
        )
    except TestNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    except SourceNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    except SourcePathSecurityError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except SourceIntegrityError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    except Exception as e:
        logger.exception("Error reading test source: %s", e)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e

    lines = [
        SourceLineResponse(
            line_number=line.line_number,
            content=line.content,
            is_target=line.is_target,
        )
        for line in slice_result.lines
    ]

    return SourceCodeResponse(
        snapshot_id=slice_result.snapshot_id,
        entity_id=test_entity_id,
        entity_name=slice_result.file_path,
        entity_type="TestCase",
        file_path=slice_result.file_path,
        start_line=slice_result.start_line,
        end_line=slice_result.end_line,
        slice_start_line=slice_result.start_line,
        slice_end_line=slice_result.end_line,
        target_start_line=slice_result.target_start_line,
        target_end_line=slice_result.target_end_line,
        total_lines=slice_result.total_file_lines,
        content=slice_result.content,
        lines=lines,
        source_hash=slice_result.source_hash,
        sha256_hash=slice_result.source_hash,
        encoding=slice_result.encoding,
        is_truncated=slice_result.is_truncated,
        target_truncated=slice_result.target_truncated,
        truncation_reason=slice_result.truncation_reason,
    )


@router.get(
    "/tests/{test_entity_id:path}",
    response_model=TestDetailResponse,
    summary="Get test details and exercised code entities",
    description="Returns metadata for a test entity and the list of code entities it is mapped to exercise.",
)
def get_test_detail(
    test_entity_id: str,
    snapshot_id: Optional[str] = Query(None, description="Snapshot ID (inferred from test if omitted)"),
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> TestDetailResponse:
    """
    Retrieve test details and associated exercised code entities.
    """
    try:
        test_artifact, mappings = test_service.get_test_detail(
            test_entity_id=test_entity_id,
            snapshot_id=snapshot_id,
        )
    except TestNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e

    return TestDetailResponse(
        test=TestArtifactResponse(
            id=test_artifact.id,
            test_name=test_artifact.test_name,
            framework=test_artifact.framework.value,
            file_path=test_artifact.file_path,
            start_line=test_artifact.start_line,
            end_line=test_artifact.end_line,
            snapshot_id=test_artifact.snapshot_id,
            discovery_method=test_artifact.discovery_method.value,
            class_name=test_artifact.class_name,
            is_nested=test_artifact.is_nested,
            docstring=test_artifact.docstring,
        ),
        mappings=[
            TestTraceabilityItemResponse(
                mapping_id=m.mapping.id,
                status=m.mapping.status.value,
                mapping_method=m.mapping.mapping_method.value,
                evidence=m.mapping.evidence,
                confidence=m.mapping.confidence,
                code_entity_id=m.code_entity_id,
                code_entity_name=m.code_entity_name,
                code_entity_type=m.code_entity_type,
                code_entity_file=m.code_entity_file,
                code_entity_start_line=m.code_entity_start_line,
                code_entity_end_line=m.code_entity_end_line,
            )
            for m in mappings
        ],
    )


@router.post(
    "/tests/{test_entity_id:path}/mappings",
    response_model=TestMappingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a test-to-code mapping",
    description="Explicitly maps a test entity to a target code entity within the same snapshot.",
)
def create_test_mapping(
    test_entity_id: str,
    payload: CreateTestMappingRequest,
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> TestMappingResponse:
    """
    Create a new test mapping.
    """
    try:
        status_enum = TestMappingStatus(payload.status.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status '{payload.status}'. Allowed: proposed, verified",
        )

    try:
        method_enum = TestMappingMethod(payload.mapping_method.lower())
    except ValueError:
        method_enum = TestMappingMethod.MANUAL

    try:
        mapping = test_service.create_test_mapping(
            test_entity_id=test_entity_id,
            code_entity_id=payload.code_entity_id,
            snapshot_id=payload.snapshot_id,
            status=status_enum,
            mapping_method=method_enum,
            evidence=payload.evidence,
            verification_notes=payload.verification_notes,
            verified_by=payload.verified_by,
            confidence=payload.confidence,
        )
    except TestNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    except CodeEntityNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    except (CrossSnapshotMappingError, CrossRepositoryMappingError, HeuristicPromotionError, VerificationAttributionError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except DuplicateTestMappingError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e

    return TestMappingResponse(
        id=mapping.id,
        test_entity_id=mapping.test_entity_id,
        code_entity_id=mapping.code_entity_id,
        snapshot_id=mapping.snapshot_id,
        repository_id=mapping.repository_id,
        status=mapping.status.value,
        mapping_method=mapping.mapping_method.value,
        evidence=mapping.evidence,
        call_site_line=mapping.call_site_line,
        call_site_column=mapping.call_site_column,
        confidence=mapping.confidence,
        verification_notes=mapping.verification_notes,
        created_at=mapping.created_at,
        updated_at=mapping.updated_at,
        verified_at=mapping.verified_at,
        verified_by=mapping.verified_by,
    )


@router.patch(
    "/test-mappings/{mapping_id:path}",
    response_model=TestMappingResponse,
    summary="Update test mapping verification status",
    description="Updates the review status (verified, rejected, proposed) and verification notes of a test mapping.",
)
def update_test_mapping(
    mapping_id: str,
    payload: UpdateTestMappingRequest,
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
) -> TestMappingResponse:
    """
    Update verification status of a test mapping.
    """
    try:
        status_enum = TestMappingStatus(payload.status.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status '{payload.status}'. Allowed: proposed, verified, rejected",
        )

    try:
        mapping = test_service.update_test_mapping(
            mapping_id=mapping_id,
            status=status_enum,
            verification_notes=payload.verification_notes,
            verified_by=payload.verified_by,
        )
    except TestMappingNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    except VerificationAttributionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e

    return TestMappingResponse(
        id=mapping.id,
        test_entity_id=mapping.test_entity_id,
        code_entity_id=mapping.code_entity_id,
        snapshot_id=mapping.snapshot_id,
        repository_id=mapping.repository_id,
        status=mapping.status.value,
        mapping_method=mapping.mapping_method.value,
        evidence=mapping.evidence,
        call_site_line=mapping.call_site_line,
        call_site_column=mapping.call_site_column,
        confidence=mapping.confidence,
        verification_notes=mapping.verification_notes,
        created_at=mapping.created_at,
        updated_at=mapping.updated_at,
        verified_at=mapping.verified_at,
        verified_by=mapping.verified_by,
    )


@router.delete(
    "/test-mappings/{mapping_id:path}",
    summary="Delete a test-to-code mapping",
    description="Removes a test-to-code mapping relationship from the knowledge graph.",
)
def delete_test_mapping(
    mapping_id: str,
    test_service: TestIntelligenceService = Depends(get_test_intelligence_service),
):
    """
    Delete a test mapping.
    """
    try:
        deleted = test_service.delete_test_mapping(mapping_id=mapping_id)
    except TestMappingNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    except VerificationAttributionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e

    return {"success": deleted, "mapping_id": mapping_id}
