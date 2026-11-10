"""
REST API Router for Deterministic Evidence Retrieval (Milestone 3.1).

Exposes POST /api/v1/evidence/retrieve to assemble structured, inspectable
EvidenceBundles for downstream explanation and analysis without direct database access.
"""

import logging
from fastapi import APIRouter, Depends, HTTPException, status

from src.api.dependencies import get_evidence_retriever
from src.evidence.evidence_retriever import EvidenceRetriever
from src.evidence.models import (
    EvidenceBundle,
    EvidenceRetrievalRequest,
    EvidenceSnapshotNotCompletedError,
    EvidenceTargetNotFoundError,
    EvidenceValidationError,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Evidence Retrieval"])


@router.post(
    "/evidence/retrieve",
    response_model=EvidenceBundle,
    summary="Retrieve deterministic evidence bundle for a code entity",
    description=(
        "Collects, cross-references, validates, and ranks facts from the Knowledge Graph "
        "including requirements, dependencies, change-impact blast radius, test associations, "
        "and persistent source excerpts. Strictly deterministic and snapshot-isolated."
    ),
)
def retrieve_evidence_bundle(
    request: EvidenceRetrievalRequest,
    retriever: EvidenceRetriever = Depends(get_evidence_retriever),
) -> EvidenceBundle:
    """
    Retrieve deterministic evidence bundle for an entity.
    """
    try:
        return retriever.retrieve_evidence(request)
    except EvidenceTargetNotFoundError as e:
        logger.warning("Evidence target entity not found: %s", e)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except EvidenceSnapshotNotCompletedError as e:
        logger.warning("Evidence retrieval rejected due to snapshot state: %s", e)
        # If the snapshot itself is not found, return 404; if incomplete, return 400
        if "not found" in str(e).lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(e),
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except EvidenceValidationError as e:
        logger.warning("Evidence validation failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.exception("Unexpected error during evidence retrieval: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Evidence retrieval failed: {str(e)}",
        )
