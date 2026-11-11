"""
OpenAI Provider Adapter for BYOK Integration (Milestone 3.3).
"""

import time
from typing import Any, Dict, List

import httpx

from src.llm.base_provider import BaseLLMProvider
from src.llm.models import DiscoveredModel, ProviderConfig, ProviderType, TestProviderResponse, TokenUsage
from src.llm.providers.common import extract_and_parse_json

# Presets known to GraphTrace AI for quick matching
_OPENAI_PRESET_IDS = {"gpt-4o", "gpt-4o-mini", "o3-mini", "gpt-4-turbo"}


class OpenAIProvider(BaseLLMProvider):
    """
    Adapter communicating with OpenAI's Chat Completions API.
    """

    DEFAULT_BASE_URL = "https://api.openai.com/v1"

    @property
    def provider_type(self) -> ProviderType:
        return ProviderType.OPENAI

    def _get_endpoint(self, path: str = "chat/completions") -> str:
        base = (self.config.base_url or self.DEFAULT_BASE_URL).rstrip("/")
        clean_path = path.lstrip("/")
        if base.endswith("/chat/completions") and path == "chat/completions":
            return base
        return f"{base}/{clean_path}"

    def generate(
        self,
        prompt: str,
        system_prompt: str,
        max_tokens: int = 4096,
    ) -> Dict[str, Any]:
        """
        Send evidence and instruction prompt to OpenAI and parse JSON response.
        """
        endpoint = self._get_endpoint("chat/completions")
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
            "max_tokens": max_tokens,
        }

        try:
            with httpx.Client(timeout=self.config.timeout_seconds, follow_redirects=False) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                self._verify_response_size(response)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            self._handle_http_error(exc, action_desc="OpenAI completion")

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            self._handle_http_error(
                ValueError(f"Malformed OpenAI API response payload structure: {exc}"),
                action_desc="OpenAI parsing",
            )

        parsed = extract_and_parse_json(content)

        # Attach usage metadata if reported by OpenAI
        usage = data.get("usage")
        if isinstance(usage, dict):
            prompt_tokens = usage.get("prompt_tokens", 0) or 0
            completion_tokens = usage.get("completion_tokens", 0) or 0
            total_tokens = usage.get("total_tokens", prompt_tokens + completion_tokens) or 0
            parsed["_usage"] = TokenUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
            )

        return parsed

    def test_connection(self) -> TestProviderResponse:
        """
        Send a lightweight ping to verify API key validity.
        """
        endpoint = self._get_endpoint("chat/completions")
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
            with httpx.Client(timeout=min(self.config.timeout_seconds, 15.0), follow_redirects=False) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                self._verify_response_size(response)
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

    def list_models(self) -> List[DiscoveredModel]:
        """
        Discover models accessible to this API key via GET /v1/models.
        """
        endpoint = self._get_endpoint("models")
        headers = {
            "Authorization": f"Bearer {self.config.api_key.strip()}",
        }

        try:
            with httpx.Client(timeout=min(self.config.timeout_seconds, 15.0), follow_redirects=False) as client:
                response = client.get(endpoint, headers=headers)
                self._verify_response_size(response)
                response.raise_for_status()
                data = response.json()

            results: List[DiscoveredModel] = []
            for item in data.get("data", []):
                mid = item.get("id")
                if mid and isinstance(mid, str):
                    results.append(
                        DiscoveredModel(
                            id=mid,
                            name=mid,
                            description=f"OpenAI model owned by {item.get('owned_by', 'openai')}",
                            is_preset=mid in _OPENAI_PRESET_IDS,
                        )
                    )
            return sorted(results, key=lambda m: (not m.is_preset, m.id))
        except Exception as exc:
            self._handle_http_error(exc, action_desc="OpenAI model discovery")
            return []
