"""
Shared parsing and JSON extraction utilities for LLM provider responses.
"""

import json
import re
from typing import Any, Dict

from src.llm.exceptions import ProviderResponseError


def extract_and_parse_json(text: str) -> Dict[str, Any]:
    """
    Safely parse JSON from LLM output, extracting from markdown code fences if needed.

    Args:
        text: Raw response string from language model.

    Returns:
        Parsed dictionary.

    Raises:
        ProviderResponseError: If valid JSON cannot be found or parsed.
    """
    cleaned = text.strip()

    # Fast path: direct JSON string
    if cleaned.startswith("{") and cleaned.endswith("}"):
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    # Regex search for ```json ... ``` or ``` ... ```
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except Exception as e:
            raise ProviderResponseError(f"Failed to parse JSON inside markdown code fence: {e}")

    # Fallback search for outer curly braces
    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        candidate = cleaned[first_brace : last_brace + 1]
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except Exception as e:
            raise ProviderResponseError(f"Extracted candidate JSON block is malformed: {e}")

    raise ProviderResponseError(
        f"LLM did not return a valid JSON object. Output began with: {cleaned[:150]!r}"
    )
