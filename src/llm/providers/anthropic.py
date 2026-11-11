"""
Anthropic Claude Provider Adapter for BYOK Integration (Milestone 3.3).
"""

import time
from typing import Any, Dict, List

import httpx

from src.llm.base_provider import BaseLLMProvider
from src.llm.models import DiscoveredModel, ProviderConfig, ProviderType, TestProviderResponse, TokenUsage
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

    def generate(self, prompt: str, system_prompt: str, max_tokens: int = 4096) -> Dict[str, Any]:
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
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
        }

        try:
            with httpx.Client(timeout=self.config.timeout_seconds, follow_redirects=False) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                self._verify_response_size(response)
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

        parsed = extract_and_parse_json(content)

        # Parse usage dictionary if present
        usage = data.get("usage", {})
        if usage and isinstance(usage, dict):
            prompt_tokens = usage.get("input_tokens", 0)
            completion_tokens = usage.get("output_tokens", 0)
            parsed["_usage"] = TokenUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            )

        return parsed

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
            with httpx.Client(timeout=min(self.config.timeout_seconds, 15.0), follow_redirects=False) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                self._verify_response_size(response)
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

    def list_models(self) -> List[DiscoveredModel]:
        """
        Query Anthropic /v1/models endpoint to retrieve available models.
        Falls back to curated recommended presets if the endpoint returns 404 or is unavailable.
        """
        base = (self.config.base_url or self.DEFAULT_BASE_URL).rstrip("/")
        if base.endswith("/messages"):
            base = base[:-9]
        endpoint = f"{base}/models"
        headers = {
            "x-api-key": self.config.api_key.strip(),
            "anthropic-version": self.ANTHROPIC_VERSION,
            "Content-Type": "application/json",
        }

        try:
            with httpx.Client(timeout=min(self.config.timeout_seconds, 15.0), follow_redirects=False) as client:
                response = client.get(endpoint, headers=headers)
                self._verify_response_size(response)
                if response.status_code == 200:
                    data = response.json()
                    models: List[DiscoveredModel] = []
                    for m in data.get("data", []):
                        if isinstance(m, dict) and "id" in m:
                            models.append(
                                DiscoveredModel(
                                    id=m["id"],
                                    display_name=m.get("display_name", m["id"]),
                                    description="Anthropic Claude model",
                                )
                            )
                    if models:
                        return models
        except Exception:
            # Fall back to curated presets
            pass

        # Curated fallback
        return [
            DiscoveredModel(
                id="claude-3-5-sonnet-20241022",
                display_name="Claude 3.5 Sonnet (Latest)",
                description="State-of-the-art coding and architecture reasoning (preset).",
            ),
            DiscoveredModel(
                id="claude-3-5-haiku-20241022",
                display_name="Claude 3.5 Haiku",
                description="Rapid response times with high accuracy (preset).",
            ),
            DiscoveredModel(
                id="claude-3-opus-20240229",
                display_name="Claude 3 Opus",
                description="Deep nuanced analysis of complex software systems (preset).",
            ),
        ]
