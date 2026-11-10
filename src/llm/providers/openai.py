"""
OpenAI Provider Adapter for BYOK Integration (Milestone 3.3).
"""

import time
from typing import Any, Dict

import httpx

from src.llm.base_provider import BaseLLMProvider
from src.llm.models import ProviderConfig, ProviderType, TestProviderResponse
from src.llm.providers.common import extract_and_parse_json


class OpenAIProvider(BaseLLMProvider):
    """
    Adapter communicating with OpenAI's Chat Completions API.
    """

    DEFAULT_BASE_URL = "https://api.openai.com/v1"

    @property
    def provider_type(self) -> ProviderType:
        return ProviderType.OPENAI

    def _get_endpoint(self) -> str:
        base = (self.config.base_url or self.DEFAULT_BASE_URL).rstrip("/")
        if not base.endswith("/chat/completions"):
            return f"{base}/chat/completions"
        return base

    def generate(self, prompt: str, system_prompt: str) -> Dict[str, Any]:
        """
        Send evidence and instruction prompt to OpenAI and parse JSON response.
        """
        endpoint = self._get_endpoint()
        headers = {
            "Authorization": f"Bearer {self.config.api_key.strip()}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
        }

        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            self._handle_http_error(exc, action_desc="OpenAI completion")

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            self._handle_http_error(
                ValueError(f"Malformed OpenAI API response payload structure: {exc}"),
                action_desc="OpenAI parsing",
            )

        return extract_and_parse_json(content)

    def test_connection(self) -> TestProviderResponse:
        """
        Send a lightweight ping to verify API key validity.
        """
        endpoint = self._get_endpoint()
        headers = {
            "Authorization": f"Bearer {self.config.api_key.strip()}",
            "Content-Type": "application/json",
        }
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
                message="OpenAI connection verified successfully.",
                latency_ms=round(latency, 1),
            )
        except Exception as exc:
            latency = (time.perf_counter() - start_time) * 1000.0
            try:
                self._handle_http_error(exc, action_desc="OpenAI connection test")
            except Exception as handled_exc:
                return TestProviderResponse(
                    success=False,
                    provider_type=self.provider_type,
                    model=self.config.model,
                    message=str(handled_exc),
                    latency_ms=round(latency, 1),
                )
