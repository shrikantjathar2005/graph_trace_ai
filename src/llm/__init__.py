"""
GraphTrace AI — Bring Your Own API Key (BYOK) Multi-Provider LLM Integration (Milestone 3.3).

Provides provider-independent LLM connectivity (OpenAI, Gemini, Claude, Generic OpenAI-Compatible)
with volatile in-memory credential storage, deterministic prompt construction from
authoritative EvidenceBundles, and independent citation validation.
"""

from src.llm.credential_manager import (
    CredentialManager,
    get_credential_manager,
    mask_api_key,
    reset_credential_manager,
)
from src.llm.exceptions import (
    CitationValidationError,
    LLMError,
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
    GroundedClaim,
    GroundedResponse,
    GroundingStatus,
    LLMExplainRequest,
    ModelPreset,
    ProviderCatalogItem,
    ProviderConfig,
    ProviderStatus,
    ProviderType,
    TestProviderRequest,
    TestProviderResponse,
)
from src.llm.prompt_builder import PromptBuilder
from src.llm.provider_registry import create_provider, get_provider_catalog
from src.llm.response_validator import ResponseValidator
from src.llm.security import validate_base_url

__all__ = [
    "CitationValidationError",
    "ConfigureProviderRequest",
    "CredentialManager",
    "GroundedClaim",
    "GroundedResponse",
    "GroundingStatus",
    "LLMError",
    "LLMExplainRequest",
    "LLMService",
    "ModelPreset",
    "PromptBuilder",
    "ProviderAuthenticationError",
    "ProviderCatalogItem",
    "ProviderConfig",
    "ProviderNotConfiguredError",
    "ProviderRateLimitError",
    "ProviderResponseError",
    "ProviderStatus",
    "ProviderTimeoutError",
    "ProviderType",
    "ResponseValidator",
    "SecuritySSRFError",
    "TestProviderRequest",
    "TestProviderResponse",
    "create_provider",
    "get_credential_manager",
    "get_provider_catalog",
    "mask_api_key",
    "reset_credential_manager",
    "validate_base_url",
]
