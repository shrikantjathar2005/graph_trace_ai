"""
Google Gemini Provider Adapter for BYOK Integration (Milestone 3.3).
"""

import time
from typing import Any, Dict

import httpx

from src.llm.base_provider import BaseLLMProvider
from src.llm.models import ProviderConfig, ProviderType, TestProviderResponse
from src.llm.providers.common import extract_and_parse_json


class GeminiProvider(BaseLLMProvider):
    """
    Adapter communicating with Google's Gemini Generative Language API (v1beta).
    """

    DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    @property
    def provider_type(self) -> ProviderType:
        return ProviderType.GEMINI

    def _get_endpoint(self, model: str) -> str:
        base = (self.config.base_url or self.DEFAULT_BASE_URL).rstrip("/")
        # Endpoint: {base}/models/{model}:generateContent
        clean_model = model.replace("models/", "")
        return f"{base}/models/{clean_model}:generateContent"

    def generate(self, prompt: str, system_prompt: str) -> Dict[str, Any]:
        """
        Send evidence and instruction prompt to Gemini API and parse JSON output.
        """
        endpoint = self._get_endpoint(self.config.model)
        headers = {
            "x-goog-api-key": self.config.api_key.strip(),
            "Content-Type": "application/json",
        }
        payload = {
            "systemInstruction": {
                "parts": [{"text": system_prompt}]
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}]
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.1,
            },
        }

        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            self._handle_http_error(exc, action_desc="Gemini generation")

        try:
            candidates = data.get("candidates", [])
            parts = candidates[0]["content"]["parts"]
            content = parts[0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            self._handle_http_error(
                ValueError(f"Malformed Gemini API response payload structure: {exc}"),
                action_desc="Gemini parsing",
            )

        return extract_and_parse_json(content)

    def test_connection(self) -> TestProviderResponse:
        """
        Send a lightweight ping to verify API key validity with Gemini.
        """
        endpoint = self._get_endpoint(self.config.model)
        headers = {
            "x-goog-api-key": self.config.api_key.strip(),
            "Content-Type": "application/json",
        }
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": "ping"}]
                }
            ],
            "generationConfig": {
                "maxOutputTokens": 5,
            },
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
                message="Google Gemini connection verified successfully.",
                latency_ms=round(latency, 1),
            )
        except Exception as exc:
            latency = (time.perf_counter() - start_time) * 1000.0
            try:
                self._handle_http_error(exc, action_desc="Gemini connection test")
            except Exception as handled_exc:
                return TestProviderResponse(
                    success=False,
                    provider_type=self.provider_type,
                    model=self.config.model,
                    message=str(handled_exc),
                    latency_ms=round(latency, 1),
                )
