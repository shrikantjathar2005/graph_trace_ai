"""
LLM Orchestration Service for BYOK Multi-Provider Integration (Milestone 3.3).

Coordinates credential management, deterministic evidence retrieval,
prompt assembly, provider execution, and independent citation validation.
"""

import logging
import time
from typing import List, Optional

from src.evidence.evidence_retriever import EvidenceRetriever
from src.evidence.models import EvidenceRetrievalRequest
from src.llm.credential_manager import CredentialManager, get_credential_manager
from src.llm.exceptions import ProviderNotConfiguredError
from src.llm.models import (
    ConfigureProviderRequest,
    DiscoveredModel,
    GroundedResponse,
    LLMExplainRequest,
    ProviderConfig,
    ProviderStatus,
    ProviderType,
    TestProviderRequest,
    TestProviderResponse,
    TokenUsage,
)
from src.llm.prompt_builder import PromptBuilder
from src.llm.provider_registry import create_provider
from src.llm.response_validator import ResponseValidator
from src.llm.security import validate_base_url

logger = logging.getLogger(__name__)


class LLMService:
    """
    Service facade for Bring Your Own API Key (BYOK) LLM explanation capabilities.
    Designed for single-user local deployment with in-memory credential storage.
    """

    def __init__(
        self,
        credential_manager: Optional[CredentialManager] = None,
        evidence_retriever: Optional[EvidenceRetriever] = None,
    ) -> None:
        self.credential_manager = credential_manager or get_credential_manager()
        self.evidence_retriever = evidence_retriever

    def configure_provider(self, request: ConfigureProviderRequest) -> ProviderStatus:
        """
        Validate and store provider credentials in volatile memory.

        Enforces atomic updates: if any validation fails (e.g. invalid SSRF endpoint or missing key),
        the previous valid configuration is preserved intact.
        """
        # Validate model ID
        model = request.model.strip() if request.model else ""
        if not model:
            raise ValueError("Model ID cannot be empty.")

        # Validate base URL
        base_url = None
        if request.base_url and request.base_url.strip():
            base_url = validate_base_url(request.base_url)
        elif request.provider_type == ProviderType.OPENAI_COMPATIBLE:
            raise ValueError("Generic OpenAI-compatible provider requires a valid base_url.")

        # Handle API key preservation or new key
        api_key = request.api_key.strip()
        if api_key == "KEEP_EXISTING":
            existing = self.credential_manager.get_config()
            if not existing or not existing.api_key:
                raise ValueError("No existing API key to preserve. Please enter an API key.")
            if existing.provider_type != request.provider_type:
                raise ValueError(
                    f"Cannot reuse existing API key when changing provider from "
                    f"'{existing.provider_type.value}' to '{request.provider_type.value}'. "
                    f"Please enter an API key for {request.provider_type.value}."
                )
            api_key = existing.api_key

        if not api_key and request.provider_type != ProviderType.OPENAI_COMPATIBLE:
            raise ValueError(f"An API key is required for provider '{request.provider_type.value}'.")

        # Atomic commit to in-memory credential manager
        config = ProviderConfig(
            provider_type=request.provider_type,
            api_key=api_key,
            model=model,
            base_url=base_url,
            timeout_seconds=request.timeout_seconds or 30.0,
        )

        self.credential_manager.set_config(config)
        logger.info(
            "Configured LLM provider: %s (model: %s, timeout: %.1fs)",
            config.provider_type.value,
            config.model,
            config.timeout_seconds,
        )
        return self.credential_manager.get_status()

    def get_status(self) -> ProviderStatus:
        """
        Retrieve current safe status of active LLM configuration.
        """
        return self.credential_manager.get_status()

    def clear_configuration(self) -> None:
        """
        Purge provider configuration and active API keys from memory.
        """
        self.credential_manager.clear_config()
        logger.info("Cleared active LLM provider configuration from memory.")

    def test_connection(self, request: Optional[TestProviderRequest] = None) -> TestProviderResponse:
        """
        Test provider connectivity using active configuration or explicitly supplied test parameters.
        """
        active_config = self.credential_manager.get_config()

        # If request parameters are provided, test those; otherwise use active
        if request and request.provider_type and request.api_key and request.model:
            base_url = None
            if request.base_url and request.base_url.strip():
                base_url = validate_base_url(request.base_url)
            elif request.provider_type == ProviderType.OPENAI_COMPATIBLE:
                raise ValueError("Generic OpenAI-compatible provider requires a valid base_url.")

            test_config = ProviderConfig(
                provider_type=request.provider_type,
                api_key=request.api_key.strip(),
                model=request.model.strip(),
                base_url=base_url,
                timeout_seconds=15.0,
            )
        elif active_config:
            test_config = active_config
        else:
            raise ProviderNotConfiguredError(
                "No active LLM provider configured. Please configure an API key first."
            )

        provider = create_provider(test_config)
        result = provider.test_connection()

        # If we tested active configuration, record the result
        if active_config and test_config == active_config:
            self.credential_manager.record_test_result(result.success)

        return result

    def list_provider_models(
        self,
        provider_type: Optional[ProviderType] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ) -> List[DiscoveredModel]:
        """
        Dynamically query the provider's /models endpoint to retrieve available models.
        """
        active_config = self.credential_manager.get_config()

        # Determine config to use
        effective_provider_type = provider_type or (active_config.provider_type if active_config else None)
        if not effective_provider_type:
            raise ProviderNotConfiguredError("No provider selected or configured.")

        effective_key = ""
        if api_key and api_key.strip():
            if api_key.strip() == "KEEP_EXISTING":
                if active_config and active_config.provider_type == effective_provider_type:
                    effective_key = active_config.api_key
                else:
                    raise ValueError("Cannot use KEEP_EXISTING key for dynamic model discovery.")
            else:
                effective_key = api_key.strip()
        elif active_config and active_config.provider_type == effective_provider_type:
            effective_key = active_config.api_key

        effective_base_url = None
        if base_url and base_url.strip():
            effective_base_url = validate_base_url(base_url.strip())
        elif active_config and active_config.provider_type == effective_provider_type:
            effective_base_url = active_config.base_url

        temp_config = ProviderConfig(
            provider_type=effective_provider_type,
            api_key=effective_key,
            model="temp",
            base_url=effective_base_url,
            timeout_seconds=15.0,
        )

        provider = create_provider(temp_config)
        return provider.list_models()

    def explain_entity(self, request: LLMExplainRequest) -> GroundedResponse:
        """
        Generate an evidence-grounded explanation for a code entity.

        1. Verify active LLM provider is configured.
        2. Retrieve deterministic EvidenceBundle via EvidenceRetriever (respecting include_source_excerpts).
        3. Construct citation-enforcing prompt.
        4. Execute model request with max_output_tokens and timeout.
        5. Verify citations against EvidenceBundle (without manufacturing citations).
        """
        config = self.credential_manager.get_config()
        if not config:
            raise ProviderNotConfiguredError(
                "No active LLM provider configured. Configure an API key in AI Settings before asking questions."
            )

        if not self.evidence_retriever:
            raise RuntimeError("EvidenceRetriever is required to explain code entities.")

        # Deterministic evidence retrieval
        include_sources = getattr(request, "include_source_excerpts", True)
        retrieval_req = EvidenceRetrievalRequest(
            target_entity_id=request.target_entity_id,
            snapshot_id=request.snapshot_id,
            repository_id=request.repository_id,
            max_depth=request.max_depth,
            max_evidence_items=request.max_evidence_items,
            include_heuristic=request.include_heuristic,
            include_source_excerpts=include_sources,
        )
        bundle = self.evidence_retriever.retrieve_evidence(retrieval_req)

        # Build prompt
        user_prompt, system_prompt = PromptBuilder.build_prompt(
            bundle=bundle,
            user_question=request.question,
            include_source_excerpts=include_sources,
        )

        # Call provider with timing
        max_tokens = getattr(request, "max_output_tokens", None) or 4096
        provider = create_provider(config)
        start_time = time.perf_counter()
        raw_output = provider.generate(
            prompt=user_prompt,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
        )
        latency_ms = (time.perf_counter() - start_time) * 1000.0

        # Extract usage if returned by adapter
        usage_data = raw_output.pop("_usage", None)
        token_usage: Optional[TokenUsage] = None
        if isinstance(usage_data, TokenUsage):
            token_usage = usage_data

        # Validate response citations (referential integrity check)
        return ResponseValidator.validate_and_build_response(
            raw_output=raw_output,
            bundle=bundle,
            provider_type=config.provider_type,
            model_name=config.model,
            user_question=request.question,
            token_usage=token_usage,
            latency_ms=round(latency_ms, 1),
            source_excerpts_transmitted=include_sources,
        )
