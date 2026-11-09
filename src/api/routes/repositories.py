"""
Repository routes for GraphTrace AI API.

Handles repository listing, snapshot listing, and ZIP archive uploads.
"""

from pathlib import Path
import shutil
import tempfile
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from src.infrastructure.security import PathSecurityError
from src.services.zip_extractor import ZipExtractionError
from src.graph.graph_reader import GraphReader
from src.services.pipeline_service import PipelineService
from src.api.dependencies import get_graph_reader, get_pipeline_service
from src.api.schemas.response import (
    PipelineUploadResponse,
    RepositoryResponse,
    SnapshotResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/repositories", tags=["Repositories"])


@router.post(
    "/upload",
    response_model=PipelineUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload repository ZIP archive and trigger ingestion pipeline",
    description="Securely unpacks, parses AST, resolves symbols, and builds Neo4j knowledge graph.",
)
async def upload_repository_archive(
    file: UploadFile = File(..., description="ZIP archive containing repository code"),
    repository_name: Optional[str] = Form(None, description="Optional custom repository name"),
    pipeline_service: PipelineService = Depends(get_pipeline_service),
) -> PipelineUploadResponse:
    """
    Handle ZIP archive upload and trigger the end-to-end ingestion pipeline.

    Purpose:
        Ingest, parse, and graph an uploaded codebase in a single coordinated pipeline.
    Arguments:
        file: Uploaded file object.
        repository_name: Optional custom name override.
        pipeline_service: Injected PipelineService instance.
    Return Value:
        PipelineUploadResponse detailing created snapshot and persisted graph entities.
    Exceptions Raised:
        HTTPException 400: If file is not a ZIP archive.
        HTTPException 500: If ingestion or persistence pipeline fails.
    Preconditions:
        Uploaded file must be a readable ZIP archive.
    Postconditions:
        Repository snapshot and knowledge graph are persisted in Neo4j.
    """
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file format. Uploaded file must be a .zip archive.",
        )

    # Save to temporary file securely
    tmp_path: Optional[Path] = None
    try:
        suffix = Path(file.filename).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_file:
            tmp_path = Path(tmp_file.name)
            shutil.copyfileobj(file.file, tmp_file)

        repo_label = repository_name.strip() if repository_name and repository_name.strip() else Path(file.filename).stem

        result = pipeline_service.process_zip_archive(
            zip_path=tmp_path,
            repository_name=repo_label,
        )

        if result.status != "completed":
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Repository ingestion failed: {result.error_message or 'Unknown error'}",
            )

        return PipelineUploadResponse(
            status=result.status,
            repository_id=result.repository_id,
            snapshot_id=result.snapshot_id,
            repository_name=result.repository_name,
            content_hash=result.content_hash,
            total_files_scanned=result.total_files_scanned,
            nodes_created=result.total_nodes_created,
            relationships_created=result.total_relationships_created,
            duration_ms=result.duration_ms,
            message="Repository successfully ingested, parsed, and persisted to knowledge graph.",
            error_message=result.error_message,
        )

    except (HTTPException, PathSecurityError, ZipExtractionError):
        raise
    except Exception as e:
        logger.exception("Unexpected error processing repository upload: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pipeline execution encountered an unexpected error: {str(e)}",
        ) from e
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


@router.get(
    "",
    response_model=List[RepositoryResponse],
    summary="List all indexed repositories",
    description="Returns a list of all repositories indexed within the knowledge graph.",
)
def list_repositories(
    reader: GraphReader = Depends(get_graph_reader),
) -> List[RepositoryResponse]:
    """
    Retrieve all registered repositories from Neo4j.
    """
    repos = reader.list_repositories()
    return [
        RepositoryResponse(
            repository_id=r.repository_id,
            name=r.name,
            created_at=r.created_at,
            snapshot_count=r.snapshot_count,
        )
        for r in repos
    ]


@router.get(
    "/{repository_id:path}/snapshots",
    response_model=List[SnapshotResponse],
    summary="List snapshots for a repository",
    description="Retrieves all ingested snapshots and version states for the designated repository.",
)
def list_repository_snapshots(
    repository_id: str,
    reader: GraphReader = Depends(get_graph_reader),
) -> List[SnapshotResponse]:
    """
    Retrieve all historical snapshots associated with a repository.
    """
    snapshots = reader.list_snapshots(repository_id)
    return [
        SnapshotResponse(
            snapshot_id=s.snapshot_id,
            repository_id=s.repository_id,
            repository_name=s.repository_name,
            content_hash=s.content_hash,
            status=s.status.value,
            created_at=s.created_at,
            node_count=s.node_count,
            relationship_count=s.relationship_count,
            error_message=s.error_message,
        )
        for s in snapshots
    ]
