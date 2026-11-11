"""
Abstract Base Provider interface for BYOK LLM integration (Milestone 3.3).
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

import httpx

from src.llm.exceptions import (
    ProviderAuthenticationError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from src.llm.models import DiscoveredModel, ProviderConfig, ProviderType, TestProviderResponse
from src.llm.security import sanitize_error_text

# Maximum response size allowed from upstream LLM endpoints (10 MB)
MAX_RESPONSE_BYTES: int = 10 * 1024 * 1024


class BaseLLMProvider(ABC):
    """
    Abstract interface for provider-specific LLM adapters.
    """

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    @property
    @abstractmethod
    def provider_type(self) -> ProviderType:
        """The specific provider type supported by this adapter."""
        pass

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_prompt: str,
        max_tokens: int = 4096,
    ) -> Dict[str, Any]:
        """
        Execute completion request against external provider and return parsed JSON payload
        and optional token usage metadata under key '_usage'.

        Args:
            prompt: User-facing prompt containing grounded evidence and questions.
            system_prompt: System prompt enforcing strict citation and output schema rules.
            max_tokens: Bounded output token budget.

        Returns:
            Parsed JSON dictionary returned by the provider, optionally with '_usage' key.

        Raises:
            ProviderAuthenticationError: If credentials fail.
            ProviderRateLimitError: If provider rate limit is exceeded.
            ProviderTimeoutError: If request times out.
            ProviderResponseError: If response is malformed, oversized, or unprocessable.
        """
        pass

    @abstractmethod
    def test_connection(self) -> TestProviderResponse:
        """
        Send a lightweight ping request to verify API key validity and model accessibility.

        Returns:
            TestProviderResponse with round-trip latency and outcome.
        """
        pass

    @abstractmethod
    def list_models(self) -> List[DiscoveredModel]:
        """
        Discover models directly available from the provider API.
        Returns curated presets if dynamic discovery is unsupported by the provider.
        """
        pass

    def _verify_response_size(self, response: httpx.Response) -> None:
        """Verify that response body does not exceed maximum byte boundary."""
        content_length = response.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_RESPONSE_BYTES:
                    raise ProviderResponseError(
                        f"Upstream provider response size ({content_length} bytes) exceeded maximum {MAX_RESPONSE_BYTES} limit."
                    )
            except ValueError:
                pass

        if len(response.content) > MAX_RESPONSE_BYTES:
            raise ProviderResponseError(
                f"Upstream provider response size exceeded maximum {MAX_RESPONSE_BYTES} bytes limit."
            )

    def _handle_http_error(self, exc: Exception, action_desc: str = "request") -> None:
        """
        Normalize httpx exceptions into domain-specific LLM errors with scrubbed secrets.
        """
        if isinstance(exc, (ProviderAuthenticationError, ProviderRateLimitError, ProviderTimeoutError, ProviderResponseError)):
            raise exc

        if isinstance(exc, httpx.TimeoutException):
            raise ProviderTimeoutError(
                f"LLM provider request timed out after {self.config.timeout_seconds:.1f}s during {action_desc}."
            ) from exc

        if isinstance(exc, httpx.HTTPStatusError):
            status = exc.response.status_code
            raw_text = exc.response.text[:300]
            clean_text = sanitize_error_text(raw_text, secret=self.config.api_key)

            if status in (401, 403):
                raise ProviderAuthenticationError(
                    f"Authentication failed ({status}) for {self.provider_type.value}: {clean_text}"
                ) from exc
            if status == 429:
                raise ProviderRateLimitError(
                    f"Rate limit exceeded (429) for {self.provider_type.value}: {clean_text}"
                ) from exc
            raise ProviderResponseError(
                f"Provider {self.provider_type.value} returned HTTP {status} during {action_desc}: {clean_text}"
            ) from exc

        if isinstance(exc, httpx.RequestError):
            clean_err = sanitize_error_text(str(exc), secret=self.config.api_key)
            raise ProviderResponseError(
                f"Network communication failure connecting to {self.provider_type.value}: {clean_err}"
            ) from exc

        clean_err = sanitize_error_text(str(exc), secret=self.config.api_key)
        raise ProviderResponseError(f"Unexpected error during {action_desc}: {clean_err}") from exc
