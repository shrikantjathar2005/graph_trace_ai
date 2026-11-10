"""
Anthropic Claude Provider Adapter for BYOK Integration (Milestone 3.3).
"""

import time
from typing import Any, Dict

import httpx

from src.llm.base_provider import BaseLLMProvider
from src.llm.models import ProviderConfig, ProviderType, TestProviderResponse
from src.llm.providers.common import extract_and_parse_json


class AnthropicProvider(BaseLLMProvider):
    """
    Adapter communicating with Anthropic's Messages API (v1).
    """

    DEFAULT_BASE_URL = "https://api.anthropic.com/v1"
    ANTHROPIC_VERSION = "2023-06-01"

    @property
    def provider_type(self) -> ProviderType:
        return ProviderType.ANTHROPIC

    def _get_endpoint(self) -> str:
        base = (self.config.base_url or self.DEFAULT_BASE_URL).rstrip("/")
        if not base.endswith("/messages"):
            return f"{base}/messages"
        return base

    def generate(self, prompt: str, system_prompt: str) -> Dict[str, Any]:
        """
        Send evidence and instruction prompt to Anthropic Claude and parse JSON output.
        """
        endpoint = self._get_endpoint()
        headers = {
            "x-api-key": self.config.api_key.strip(),
            "anthropic-version": self.ANTHROPIC_VERSION,
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "max_tokens": 4096,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
        }

        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            self._handle_http_error(exc, action_desc="Anthropic generation")

        try:
            content_blocks = data.get("content", [])
            content = content_blocks[0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            self._handle_http_error(
                ValueError(f"Malformed Anthropic API response payload structure: {exc}"),
                action_desc="Anthropic parsing",
            )

        return extract_and_parse_json(content)

    def test_connection(self) -> TestProviderResponse:
        """
        Send a lightweight ping to verify API key validity with Anthropic.
        """
        endpoint = self._get_endpoint()
        headers = {
            "x-api-key": self.config.api_key.strip(),
            "anthropic-version": self.ANTHROPIC_VERSION,
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "max_tokens": 5,
            "messages": [{"role": "user", "content": "ping"}],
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
                message="Anthropic Claude connection verified successfully.",
                latency_ms=round(latency, 1),
            )
        except Exception as exc:
            latency = (time.perf_counter() - start_time) * 1000.0
            try:
                self._handle_http_error(exc, action_desc="Anthropic connection test")
            except Exception as handled_exc:
                return TestProviderResponse(
                    success=False,
                    provider_type=self.provider_type,
                    model=self.config.model,
                    message=str(handled_exc),
                    latency_ms=round(latency, 1),
                )
