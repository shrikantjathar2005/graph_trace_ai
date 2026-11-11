"""
REST API Router for BYOK Multi-Provider LLM Integration (Milestone 3.3).

Exposes endpoints for provider discovery, credential configuration, connection testing,
dynamic model listing, and citation-grounded code explanations.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.api.dependencies import get_llm_service
from src.evidence.models import (
    EvidenceSnapshotNotCompletedError,
    EvidenceTargetNotFoundError,
    EvidenceValidationError,
)
from src.llm.exceptions import (
    CitationValidationError,
    ProviderAuthenticationError,
    ProviderNotConfiguredError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    SecuritySSRFError,
)
from src.llm.llm_service import LLMService
from src.llm.models import (
    ConfigureProviderRequest,
    DiscoveredModel,
    GroundedResponse,
    LLMExplainRequest,
    ProviderCatalogItem,
    ProviderStatus,
    ProviderType,
    TestProviderRequest,
    TestProviderResponse,
)
from src.llm.provider_registry import get_provider_catalog
from src.llm.security import sanitize_error_text

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/llm", tags=["LLM Integration (BYOK)"])


@router.get(
    "/providers",
    response_model=List[ProviderCatalogItem],
    summary="List supported LLM providers and model presets",
    description="Returns metadata and recommended model presets for OpenAI, Gemini, Claude, and Generic endpoints.",
)
def list_providers() -> List[ProviderCatalogItem]:
    """List available providers and model presets."""
    return get_provider_catalog()


@router.get(
    "/providers/status",
    response_model=ProviderStatus,
    summary="Get current active provider configuration status",
    description="Returns safe non-sensitive configuration state (masked API key, model, and last test outcome).",
)
def get_provider_status(
    service: LLMService = Depends(get_llm_service),
) -> ProviderStatus:
    """Retrieve active provider configuration status."""
    return service.get_status()


@router.get(
    "/providers/models",
    response_model=List[DiscoveredModel],
    summary="Discover available models from provider",
    description="Dynamically retrieves accessible models via the provider's /models endpoint.",
)
def discover_provider_models(
    provider_type: Optional[ProviderType] = Query(None, description="Optional provider type (defaults to active provider)"),
    base_url: Optional[str] = Query(None, description="Optional custom base URL for generic OpenAI-compatible provider"),
    service: LLMService = Depends(get_llm_service),
) -> List[DiscoveredModel]:
    """Discover available models for a provider dynamically."""
    try:
        return service.list_provider_models(provider_type=provider_type, base_url=base_url)
    except ProviderNotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=sanitize_error_text(str(e)),
        )
    except SecuritySSRFError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Security rejection: {sanitize_error_text(str(e))}",
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=sanitize_error_text(str(e)),
        )
    except Exception as e:
        clean_msg = sanitize_error_text(str(e))
        logger.warning("Dynamic model discovery failed: %s", clean_msg)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to discover models from provider: {clean_msg}",
        )


@router.post(
    "/providers/configure",
    response_model=ProviderStatus,
    summary="Configure active LLM provider credentials",
    description=(
        "Stores provider type, API key, model, and optional base URL in volatile process memory only. "
        "Credentials are never saved to disk, Neo4j, or logged."
    ),
)
def configure_provider(
    request: ConfigureProviderRequest,
    service: LLMService = Depends(get_llm_service),
) -> ProviderStatus:
    """Configure or update active LLM provider in memory."""
    try:
        return service.configure_provider(request)
    except SecuritySSRFError as e:
        clean_msg = sanitize_error_text(str(e))
        logger.warning("SSRF security rejection configuring provider: %s", clean_msg)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Security rejection: {clean_msg}",
        )
    except ValueError as e:
        clean_msg = sanitize_error_text(str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=clean_msg,
        )
    except Exception as e:
        clean_msg = sanitize_error_text(str(e))
        logger.exception("Unexpected error configuring provider: %s", clean_msg)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error configuring provider: {clean_msg}",
        )


@router.delete(
    "/providers/configure",
    summary="Clear active LLM credentials and configuration",
    description="Purges active provider configuration and API keys from volatile process memory.",
)
def clear_provider_configuration(
    service: LLMService = Depends(get_llm_service),
) -> dict:
    """Clear active LLM credentials from process memory."""
    service.clear_configuration()
    return {"status": "cleared", "message": "LLM credentials purged from memory."}


@router.post(
    "/providers/test",
    response_model=TestProviderResponse,
    summary="Test LLM provider connectivity",
    description=(
        "Sends a lightweight ping request to verify API key validity and model accessibility. "
        "Note: This initiates an external API call using the user-provided credentials."
    ),
)
def test_provider_connection(
    request: Optional[TestProviderRequest] = None,
    service: LLMService = Depends(get_llm_service),
) -> TestProviderResponse:
    """Verify connectivity with LLM provider."""
    try:
        return service.test_connection(request)
    except ProviderNotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=sanitize_error_text(str(e)),
        )
    except SecuritySSRFError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Security rejection: {sanitize_error_text(str(e))}",
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=sanitize_error_text(str(e)),
        )
    except Exception as e:
        clean_msg = sanitize_error_text(str(e))
        logger.exception("Error during provider connection test: %s", clean_msg)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute connection test: {clean_msg}",
        )


@router.post(
    "/explain",
    response_model=GroundedResponse,
    summary="Generate evidence-grounded explanation for code entity",
    description=(
        "Retrieves deterministic EvidenceBundle from knowledge graph, constructs a strictly bounded "
        "prompt, queries the active LLM provider, and verifies that every cited evidence ID exists in the bundle."
    ),
)
def explain_entity(
    request: LLMExplainRequest,
    service: LLMService = Depends(get_llm_service),
) -> GroundedResponse:
    """Generate grounded explanation for a code component."""
    try:
        return service.explain_entity(request)
    except ProviderNotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=sanitize_error_text(str(e)),
        )
    except ProviderAuthenticationError as e:
        clean_msg = sanitize_error_text(str(e))
        logger.warning("Provider authentication failed: %s", clean_msg)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"LLM provider authentication failed. Check your API key: {clean_msg}",
        )
    except ProviderRateLimitError as e:
        clean_msg = sanitize_error_text(str(e))
        logger.warning("Provider rate limit reached: %s", clean_msg)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"LLM provider rate limit exceeded: {clean_msg}",
        )
    except ProviderTimeoutError as e:
        clean_msg = sanitize_error_text(str(e))
        logger.warning("Provider request timed out: %s", clean_msg)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=clean_msg,
        )
    except ProviderResponseError as e:
        clean_msg = sanitize_error_text(str(e))
        logger.warning("Provider returned invalid response: %s", clean_msg)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=clean_msg,
        )
    except EvidenceTargetNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except EvidenceSnapshotNotCompletedError as e:
        code = status.HTTP_404_NOT_FOUND if "not found" in str(e).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(e))
    except EvidenceValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        clean_msg = sanitize_error_text(str(e))
        logger.exception("Unexpected error generating entity explanation: %s", clean_msg)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate explanation: {clean_msg}",
        )
