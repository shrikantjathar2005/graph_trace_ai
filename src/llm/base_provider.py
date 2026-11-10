"""
Abstract Base Provider interface for BYOK LLM integration (Milestone 3.3).
"""

from abc import ABC, abstractmethod
import time
from typing import Any, Dict

import httpx

from src.llm.exceptions import (
    ProviderAuthenticationError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from src.llm.models import ProviderConfig, ProviderType, TestProviderResponse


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
    def generate(self, prompt: str, system_prompt: str) -> Dict[str, Any]:
        """
        Execute completion request against external provider and return parsed JSON payload.

        Args:
            prompt: User-facing prompt containing grounded evidence and questions.
            system_prompt: System prompt enforcing strict citation and output schema rules.

        Returns:
            Parsed JSON dictionary returned by the provider.

        Raises:
            ProviderAuthenticationError: If credentials fail.
            ProviderRateLimitError: If provider rate limit is exceeded.
            ProviderTimeoutError: If request times out.
            ProviderResponseError: If response is malformed or unprocessable.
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

    def _handle_http_error(self, exc: Exception, action_desc: str = "request") -> None:
        """
        Normalize httpx exceptions into domain-specific LLM errors.
        """
        if isinstance(exc, httpx.TimeoutException):
            raise ProviderTimeoutError(
                f"LLM provider request timed out after {self.config.timeout_seconds:.1f}s during {action_desc}."
            ) from exc

        if isinstance(exc, httpx.HTTPStatusError):
            status = exc.response.status_code
            error_body = exc.response.text[:300]
            if status in (401, 403):
                raise ProviderAuthenticationError(
                    f"Authentication failed ({status}) for {self.provider_type.value}: {error_body}"
                ) from exc
            if status == 429:
                raise ProviderRateLimitError(
                    f"Rate limit exceeded (429) for {self.provider_type.value}: {error_body}"
                ) from exc
            raise ProviderResponseError(
                f"Provider {self.provider_type.value} returned HTTP {status} during {action_desc}: {error_body}"
            ) from exc

        if isinstance(exc, httpx.RequestError):
            raise ProviderResponseError(
                f"Network communication failure connecting to {self.provider_type.value}: {exc}"
            ) from exc

        if not isinstance(exc, (ProviderAuthenticationError, ProviderRateLimitError, ProviderTimeoutError, ProviderResponseError)):
            raise ProviderResponseError(f"Unexpected error during {action_desc}: {exc}") from exc
