"""
Requirement Traceability API routes for GraphTrace AI (Milestone 2.5).

Provides endpoints for importing software requirements, forward traceability
(Requirement -> Code Entity), reverse traceability (Code Entity -> Requirements),
human verification lifecycle (PROPOSED, VERIFIED, REJECTED), and auditable coverage metrics.
"""

import logging
import json
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from src.requirements.models import (
    MappingMethod,
    MappingStatus,
    RequirementArtifact,
    RequirementMapping,
)
from src.requirements.parser import RequirementParser, RequirementParseError, MAX_REQUIREMENT_FILE_SIZE
from src.requirements.traceability_service import (
    DuplicateMappingError,
    MappingNotFoundError,
    RequirementConflictError,
    RequirementNotFoundError,
    TargetEntityNotFoundError,
    TraceabilityService,
)
from src.api.dependencies import get_traceability_service
from src.api.schemas.request import (
    CreateMappingRequest,
    ImportRequirementsRequest,
    UpdateMappingRequest,
)
from src.api.schemas.response import (
    ForwardTraceabilityItemResponse,
    ForwardTraceabilityResponse,
    RequirementMappingResponse,
    RequirementResponse,
    ReverseTraceabilityItemResponse,
    ReverseTraceabilityResponse,
    TraceabilityCoverageResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Requirements & Traceability"])


def _map_requirement(r: RequirementArtifact) -> RequirementResponse:
    """Map internal domain RequirementArtifact to API response schema."""
    return RequirementResponse(
        id=r.id,
        requirement_id=r.requirement_id,
        external_id=getattr(r, "external_id", r.requirement_id),
        repository_id=r.repository_id,
        requirement_set_id=r.requirement_set_id,
        title=r.title,
        description=r.description,
        requirement_type=r.requirement_type.value if hasattr(r.requirement_type, "value") else str(r.requirement_type),
        priority=r.priority.value if hasattr(r.priority, "value") else str(r.priority),
        document_name=r.document_name,
        document_format=getattr(r, "document_format", "json"),
        location=r.location,
        content_hash=r.content_hash,
        created_at=r.created_at,
    )


def _map_mapping(m: RequirementMapping) -> RequirementMappingResponse:
    """Map internal domain RequirementMapping to API response schema."""
    return RequirementMappingResponse(
        id=m.id,
        requirement_id=m.requirement_id,
        code_entity_id=m.code_entity_id,
        repository_id=m.repository_id,
        snapshot_id=m.snapshot_id,
        status=m.status.value if hasattr(m.status, "value") else str(m.status),
        mapping_method=m.mapping_method.value if hasattr(m.mapping_method, "value") else str(m.mapping_method),
        evidence=m.evidence,
        verification_notes=m.verification_notes or m.evidence,
        created_at=m.created_at,
        updated_at=m.updated_at or m.created_at,
        verified_at=m.verified_at,
        verified_by=m.verified_by,
        confidence=m.confidence,
    )


@router.post(
    "/repositories/{repository_id}/requirements/import",
    response_model=List[RequirementResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Import software requirements from file or payload",
    description="Parses structured requirements (JSON, CSV, Markdown, Text), hashes content, and creates Requirement nodes.",
)
async def import_repository_requirements(
    repository_id: str,
    request: Request,
    traceability_service: TraceabilityService = Depends(get_traceability_service),
) -> List[RequirementResponse]:
    """
    Import and parse requirement artifacts into the repository's knowledge graph.
    Supports multipart file upload and JSON body payloads.
    Enforces maximum file size limit (5 MB) and charset decoding.
    """
    content_type = request.headers.get("content-type", "")
    raw_content = ""
    doc_name = "imported_document"
    detected_format = "json"
    set_id = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        uploaded_file = form.get("file")
        detected_format = str(form.get("format") or "")
        set_id = str(form.get("requirement_set_id")) if form.get("requirement_set_id") else None
        doc_name = str(form.get("document_name") or "imported_document")

        if uploaded_file and hasattr(uploaded_file, "read"):
            file_bytes = await uploaded_file.read()
            if len(file_bytes) > MAX_REQUIREMENT_FILE_SIZE:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="Requirement document exceeds maximum allowed size of 5 MB.",
                )
            try:
                raw_content = file_bytes.decode("utf-8")
            except UnicodeDecodeError:
                raw_content = file_bytes.decode("latin-1", errors="replace")
            if hasattr(uploaded_file, "filename") and uploaded_file.filename:
                doc_name = str(form.get("document_name") or uploaded_file.filename)
                if not detected_format:
                    detected_format = uploaded_file.filename.split(".")[-1].lower()
    else:
        try:
            body = await request.json()
        except Exception:
            body = {}
        if isinstance(body, dict):
            raw_content = body.get("content", "")
            detected_format = body.get("format", "json")
            doc_name = body.get("document_name", "payload.json")
            set_id = body.get("requirement_set_id")
        elif isinstance(body, list):
            raw_content = json.dumps(body)
            detected_format = "json"

    if not raw_content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either a file upload or a JSON request body with 'content' must be provided.",
        )

    if len(raw_content.encode("utf-8", errors="replace")) > MAX_REQUIREMENT_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Requirement document exceeds maximum allowed size of 5 MB.",
        )

    try:
        res = traceability_service.import_requirements(
            repository_id=repository_id,
            content=raw_content,
            filename=doc_name,
            requirement_set_id=set_id,
            format_hint=detected_format,
        )
        saved_requirements = res[1] if isinstance(res, tuple) else res
    except RequirementConflictError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        ) from e
    except (RequirementParseError, ValueError) as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Requirement parsing failed: {e}",
        ) from e

    return [_map_requirement(r) for r in saved_requirements]


@router.get(
    "/repositories/{repository_id}/requirements",
    response_model=List[RequirementResponse],
    summary="List software requirements for repository",
    description="Retrieves all stored requirements for a repository, optionally filtered by requirement set.",
)
def list_repository_requirements(
    repository_id: str,
    requirement_set_id: Optional[str] = Query(None, description="Optional requirement set filter"),
    traceability_service: TraceabilityService = Depends(get_traceability_service),
) -> List[RequirementResponse]:
    """
    List all requirements for a repository.
    """
    requirements = traceability_service.list_requirements(
        repository_id=repository_id,
        requirement_set_id=requirement_set_id,
    )
    return [_map_requirement(r) for r in requirements]


@router.get(
    "/requirements/{requirement_id}",
    response_model=RequirementResponse,
    summary="Get requirement by identifier",
    description="Retrieves a single requirement by its stable business key or internal node ID.",
)
def get_requirement(
    requirement_id: str,
    traceability_service: TraceabilityService = Depends(get_traceability_service),
) -> RequirementResponse:
    """
    Retrieve single requirement details.
    """
    req = traceability_service.get_requirement(requirement_id)
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Requirement '{requirement_id}' not found.",
        )
    return _map_requirement(req)


@router.get(
    "/requirements/{requirement_id}/traceability",
    response_model=ForwardTraceabilityResponse,
    summary="Get forward traceability for requirement",
    description="Discovers all code entities (classes, functions, methods, modules) implementing this requirement.",
)
def get_forward_traceability(
    requirement_id: str,
    snapshot_id: str = Query(..., description="Target repository snapshot ID"),
    traceability_service: TraceabilityService = Depends(get_traceability_service),
) -> ForwardTraceabilityResponse:
    """
    Retrieve code entities implementing a requirement in a specific snapshot.
    """
    req = traceability_service.get_requirement(requirement_id)
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Requirement '{requirement_id}' not found.",
        )

    trace_items = traceability_service.get_forward_traceability(
        requirement_id=requirement_id,
        snapshot_id=snapshot_id,
    )

    implementations = [
        ForwardTraceabilityItemResponse(
            mapping=_map_mapping(item.mapping),
            entity_id=item.entity_id,
            entity_name=item.entity_name,
            entity_type=item.entity_type,
            file_path=item.file_path,
            start_line=item.start_line,
            end_line=item.end_line,
        )
        for item in trace_items
    ]

    return ForwardTraceabilityResponse(
        requirement=_map_requirement(req),
        snapshot_id=snapshot_id,
        total_implementations=len(implementations),
        implementations=implementations,
    )


@router.post(
    "/requirements/{requirement_id}/mappings",
    response_model=RequirementMappingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create implementation mapping to code entity",
    description="Connects a requirement to a code entity with PROPOSED or VERIFIED status.",
)
def create_implementation_mapping(
    requirement_id: str,
    request: CreateMappingRequest,
    traceability_service: TraceabilityService = Depends(get_traceability_service),
) -> RequirementMappingResponse:
    """
    Link a requirement to a code entity with explicit provenance and confidence score.
    """
    try:
        method_enum = MappingMethod(request.mapping_method.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid mapping method '{request.mapping_method}'. Allowed: manual, heuristic.",
        )

    try:
        status_enum = MappingStatus(request.status.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid mapping status '{request.status}'. Allowed: proposed, verified, rejected.",
        )

    try:
        mapping = traceability_service.create_mapping(
            requirement_id=requirement_id,
            code_entity_id=request.entity_id,
            snapshot_id=request.snapshot_id,
            status=status_enum,
            mapping_method=method_enum,
            evidence=request.evidence,
            verified_by=request.verified_by,
            confidence=request.confidence,
            verification_notes=request.verification_notes,
        )
    except DuplicateMappingError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        ) from e
    except TargetEntityNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except RequirementNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    return _map_mapping(mapping)


@router.patch(
    "/mappings/{mapping_id}",
    response_model=RequirementMappingResponse,
    summary="Update mapping verification status",
    description="Promote to VERIFIED, reject to REJECTED, or return to PROPOSED with reviewer attribution.",
)
def update_mapping_status(
    mapping_id: str,
    request: UpdateMappingRequest,
    traceability_service: TraceabilityService = Depends(get_traceability_service),
) -> RequirementMappingResponse:
    """
    Perform human verification or status transition for an implementation mapping.
    """
    try:
        status_enum = MappingStatus(request.status.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid mapping status '{request.status}'. Allowed: proposed, verified, rejected.",
        )

    try:
        updated = traceability_service.update_mapping(
            mapping_id=mapping_id,
            status=status_enum,
            evidence=request.evidence,
            verified_by=request.verified_by,
            verification_notes=request.verification_notes,
        )
    except MappingNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Mapping '{mapping_id}' not found.",
        )

    return _map_mapping(updated)


@router.delete(
    "/mappings/{mapping_id}",
    summary="Delete implementation mapping",
    description="Removes an implementation mapping relationship from the graph.",
)
def delete_implementation_mapping(
    mapping_id: str,
    traceability_service: TraceabilityService = Depends(get_traceability_service),
) -> dict:
    """
    Permanently delete an implementation mapping.
    """
    success = traceability_service.delete_mapping(mapping_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Mapping '{mapping_id}' not found.",
        )
    return {"deleted": True, "mapping_id": mapping_id}


@router.get(
    "/entities/{entity_id:path}/requirements",
    response_model=ReverseTraceabilityResponse,
    summary="Get reverse traceability for code entity",
    description="Returns requirements directly implemented by the entity and transitively affected requirements.",
)
def get_entity_requirements(
    entity_id: str,
    snapshot_id: str = Query(..., description="Target repository snapshot ID"),
    include_transitive: bool = Query(True, description="Whether to include transitively affected requirements"),
    max_transitive_depth: int = Query(3, ge=1, le=10, description="Max depth for dependency propagation"),
    traceability_service: TraceabilityService = Depends(get_traceability_service),
) -> ReverseTraceabilityResponse:
    """
    Retrieve direct and transitively affected requirements for a code symbol.
    """
    items = traceability_service.get_reverse_traceability(
        code_entity_id=entity_id,
        snapshot_id=snapshot_id,
        include_transitive=include_transitive,
        max_transitive_depth=max_transitive_depth,
    )

    resp_items = [
        ReverseTraceabilityItemResponse(
            requirement=_map_requirement(item.requirement),
            mapping_status=item.mapping_status.value if hasattr(item.mapping_status, "value") else str(item.mapping_status),
            mapping_method=item.mapping_method.value if hasattr(item.mapping_method, "value") else str(item.mapping_method),
            evidence=item.evidence,
            is_direct=item.is_direct,
            transitive_distance=item.transitive_distance,
            path_via=list(item.path_via),
        )
        for item in items
    ]

    direct_count = sum(1 for it in resp_items if it.is_direct)
    transitive_count = sum(1 for it in resp_items if not it.is_direct)

    return ReverseTraceabilityResponse(
        entity_id=entity_id,
        snapshot_id=snapshot_id,
        total_requirements=len(resp_items),
        direct_requirements_count=direct_count,
        transitive_requirements_count=transitive_count,
        requirements=resp_items,
    )


@router.get(
    "/snapshots/{snapshot_id}/traceability/coverage",
    response_model=TraceabilityCoverageResponse,
    summary="Get traceability coverage metrics",
    description="Calculates verified coverage percentage: (verified_mapped_requirements / total_requirements) * 100.",
)
def get_traceability_coverage(
    snapshot_id: str,
    requirement_set_id: Optional[str] = Query(None, description="Optional requirement set filter"),
    traceability_service: TraceabilityService = Depends(get_traceability_service),
) -> TraceabilityCoverageResponse:
    """
    Calculate auditable requirement implementation coverage metrics.
    """
    try:
        cov = traceability_service.get_coverage(
            snapshot_id=snapshot_id,
            requirement_set_id=requirement_set_id,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e

    return TraceabilityCoverageResponse(
        snapshot_id=cov.snapshot_id,
        repository_id=cov.repository_id,
        total_requirements=cov.total_requirements,
        verified_mapped_requirements=cov.verified_mapped_requirements,
        proposed_mapped_requirements=cov.proposed_mapped_requirements,
        unmapped_requirements=cov.unmapped_requirements,
        total_mappings=cov.total_mappings,
        verified_mappings=cov.verified_mappings,
        proposed_mappings=cov.proposed_mappings,
        rejected_mappings=cov.rejected_mappings,
        verified_coverage_percentage=cov.verified_coverage_percentage,
    )
