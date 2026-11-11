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

from src.domain.models import IngestionConfig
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


@router.get(
    "/config",
    summary="Get active repository ingestion configuration and safety limits",
    description="Returns authoritative security thresholds, maximum archive/file sizes, and exclusion rules.",
)
def get_ingestion_configuration(
    pipeline_service: PipelineService = Depends(get_pipeline_service),
) -> dict:
    """Retrieve authoritative active ingestion limits and exclusions from IngestionConfig."""
    ingestion_svc = getattr(pipeline_service, "ingestion_service", None)
    if ingestion_svc and hasattr(ingestion_svc, "config") and isinstance(ingestion_svc.config, IngestionConfig):
        cfg = ingestion_svc.config
    else:
        cfg = IngestionConfig()
    return {
        "max_archive_size_bytes": cfg.max_archive_size_bytes,
        "max_archive_size_mb": round(cfg.max_archive_size_bytes / (1024 * 1024), 1),
        "max_extracted_size_bytes": cfg.max_extracted_size_bytes,
        "max_extracted_size_mb": round(cfg.max_extracted_size_bytes / (1024 * 1024), 1),
        "max_single_file_size_bytes": cfg.max_single_file_size_bytes,
        "max_single_file_size_mb": round(cfg.max_single_file_size_bytes / (1024 * 1024), 1),
        "max_archive_entries": cfg.max_archive_entries,
        "max_accepted_files": cfg.max_accepted_files,
        "max_compression_ratio": cfg.max_compression_ratio,
        "stream_chunk_size": cfg.stream_chunk_size,
        "ignored_directories": list(cfg.ignored_directories),
        "ignored_file_names": list(cfg.ignored_file_names),
    }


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

    # Save to temporary file securely while enforcing maximum upload size bound
    tmp_path: Optional[Path] = None
    ingestion_svc = getattr(pipeline_service, "ingestion_service", None)
    if ingestion_svc and hasattr(ingestion_svc, "config") and isinstance(ingestion_svc.config, IngestionConfig):
        cfg = ingestion_svc.config
    else:
        cfg = IngestionConfig()
    max_bytes = cfg.max_archive_size_bytes
    chunk_size = cfg.stream_chunk_size
    total_copied = 0

    if isinstance(file.size, (int, float)) and file.size > max_bytes:
        raise ZipExtractionError(
            f"ZIP archive size ({file.size} bytes) exceeds maximum limit of {max_bytes} bytes."
        )

    try:
        suffix = Path(file.filename).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_file:
            tmp_path = Path(tmp_file.name)
            while chunk := file.file.read(chunk_size):
                total_copied += len(chunk)
                if total_copied > max_bytes:
                    raise ZipExtractionError(
                        f"ZIP archive size ({total_copied} bytes) exceeds maximum limit of {max_bytes} bytes."
                    )
                tmp_file.write(chunk)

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
