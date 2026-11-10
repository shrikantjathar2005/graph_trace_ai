"""
Generic OpenAI-Compatible Provider Adapter for BYOK Integration (Milestone 3.3).

Supports third-party OpenAI-compatible endpoints (e.g. Together AI, Groq, Mistral,
vLLM, LocalAI, LM Studio, etc.) with strict SSRF validation on custom base URLs.
"""

import time
from typing import Any, Dict

import httpx

from src.llm.base_provider import BaseLLMProvider
from src.llm.models import ProviderConfig, ProviderType, TestProviderResponse
from src.llm.providers.common import extract_and_parse_json
from src.llm.security import validate_base_url


class OpenAICompatibleProvider(BaseLLMProvider):
    """
    Adapter communicating with any server implementing OpenAI Chat Completions API.
    """

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        # SSRF validation on initialization
        if not self.config.base_url:
            raise ValueError("Generic OpenAI-compatible provider requires a valid base_url.")
        self.validated_base_url = validate_base_url(self.config.base_url)

    @property
    def provider_type(self) -> ProviderType:
        return ProviderType.OPENAI_COMPATIBLE

    def _get_endpoint(self) -> str:
        base = self.validated_base_url.rstrip("/")
        if not base.endswith("/chat/completions"):
            # If user provided /v1 or root, append /chat/completions
            if base.endswith("/v1"):
                return f"{base}/chat/completions"
            return f"{base}/v1/chat/completions" if "/v1" not in base else f"{base}/chat/completions"
        return base

    def generate(self, prompt: str, system_prompt: str) -> Dict[str, Any]:
        """
        Send evidence and instruction prompt to generic endpoint and parse JSON output.
        """
        endpoint = self._get_endpoint()
        headers = {
            "Content-Type": "application/json",
        }
        if self.config.api_key and self.config.api_key.strip():
            headers["Authorization"] = f"Bearer {self.config.api_key.strip()}"

        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
        }

        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            self._handle_http_error(exc, action_desc="OpenAI-compatible generation")

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            self._handle_http_error(
                ValueError(f"Malformed API response payload structure: {exc}"),
                action_desc="OpenAI-compatible parsing",
            )

        return extract_and_parse_json(content)

    def test_connection(self) -> TestProviderResponse:
        """
        Send a lightweight ping to verify connectivity with the custom endpoint.
        """
        endpoint = self._get_endpoint()
        headers = {
            "Content-Type": "application/json",
        }
        if self.config.api_key and self.config.api_key.strip():
            headers["Authorization"] = f"Bearer {self.config.api_key.strip()}"

        payload = {
            "model": self.config.model,
            "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 5,
        }

        start_time = time.perf_counter()
        try:
            with httpx.Client(timeout=min(self.config.timeout_seconds, 15.0)) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                response.raise_for_status()
            latency = (time.perf_counter() - start_time) * 1000.0
            return TestProviderResponse(
                success=True,
                provider_type=self.provider_type,
                model=self.config.model,
                message=f"OpenAI-compatible endpoint '{self.validated_base_url}' verified successfully.",
                latency_ms=round(latency, 1),
            )
        except Exception as exc:
            latency = (time.perf_counter() - start_time) * 1000.0
            try:
                self._handle_http_error(exc, action_desc="OpenAI-compatible connection test")
            except Exception as handled_exc:
                return TestProviderResponse(
                    success=False,
                    provider_type=self.provider_type,
                    model=self.config.model,
                    message=str(handled_exc),
                    latency_ms=round(latency, 1),
                )
