"""
Provider Registry and Factory for BYOK Multi-Provider LLM Integration (Milestone 3.3).
"""

from typing import List

from src.llm.base_provider import BaseLLMProvider
from src.llm.models import ModelPreset, ProviderCatalogItem, ProviderConfig, ProviderType
from src.llm.providers.anthropic import AnthropicProvider
from src.llm.providers.gemini import GeminiProvider
from src.llm.providers.openai import OpenAIProvider
from src.llm.providers.openai_compatible import OpenAICompatibleProvider


_CATALOG: List[ProviderCatalogItem] = [
    ProviderCatalogItem(
        provider_type=ProviderType.OPENAI,
        name="OpenAI",
        description="OpenAI official API. Recommended presets provided; any valid OpenAI model ID can also be entered manually.",
        docs_url="https://platform.openai.com/api-keys",
        requires_base_url=False,
        default_base_url="https://api.openai.com/v1",
        default_models=[
            ModelPreset(
                id="gpt-4o",
                name="GPT-4o (Recommended)",
                description="High-intelligence flagship model for complex code reasoning.",
                context_window=128000,
                is_default=True,
            ),
            ModelPreset(
                id="gpt-4o-mini",
                name="GPT-4o mini",
                description="Fast and cost-efficient model for focused explanations.",
                context_window=128000,
                is_default=False,
            ),
            ModelPreset(
                id="o3-mini",
                name="o3-mini",
                description="High-speed reasoning model specialized for coding and STEM.",
                context_window=200000,
                is_default=False,
            ),
            ModelPreset(
                id="gpt-4-turbo",
                name="GPT-4 Turbo",
                description="Broad general knowledge and code analysis capabilities.",
                context_window=128000,
                is_default=False,
            ),
        ],
    ),
    ProviderCatalogItem(
        provider_type=ProviderType.GEMINI,
        name="Google Gemini",
        description="Google Gemini via AI Studio API. High-throughput and massive context; any Gemini model ID can be entered manually.",
        docs_url="https://aistudio.google.com/app/apikey",
        requires_base_url=False,
        default_base_url="https://generativelanguage.googleapis.com/v1beta",
        default_models=[
            ModelPreset(
                id="gemini-2.0-flash",
                name="Gemini 2.0 Flash (Recommended)",
                description="Next-generation multimodal performance, exceptional speed and low latency.",
                context_window=1000000,
                is_default=True,
            ),
            ModelPreset(
                id="gemini-1.5-flash",
                name="Gemini 1.5 Flash",
                description="Fast, multimodal, cost-effective reasoning with 1M context window.",
                context_window=1000000,
                is_default=False,
            ),
            ModelPreset(
                id="gemini-1.5-pro",
                name="Gemini 1.5 Pro",
                description="Advanced reasoning over large evidence contexts with up to 2M context window.",
                context_window=2000000,
                is_default=False,
            ),
        ],
    ),
    ProviderCatalogItem(
        provider_type=ProviderType.ANTHROPIC,
        name="Anthropic Claude",
        description="Anthropic Claude API. Excellent code comprehension and strict instruction following; any Claude model ID can be entered manually.",
        docs_url="https://console.anthropic.com/settings/keys",
        requires_base_url=False,
        default_base_url="https://api.anthropic.com/v1",
        default_models=[
            ModelPreset(
                id="claude-3-5-sonnet-20241022",
                name="Claude 3.5 Sonnet (Recommended)",
                description="State-of-the-art coding and architecture reasoning.",
                context_window=200000,
                is_default=True,
            ),
            ModelPreset(
                id="claude-3-5-haiku-20241022",
                name="Claude 3.5 Haiku",
                description="Rapid response times with high accuracy.",
                context_window=200000,
                is_default=False,
            ),
            ModelPreset(
                id="claude-3-opus-20240229",
                name="Claude 3 Opus",
                description="Deep nuanced analysis of complex software systems.",
                context_window=200000,
                is_default=False,
            ),
        ],
    ),
    ProviderCatalogItem(
        provider_type=ProviderType.OPENAI_COMPATIBLE,
        name="Generic OpenAI-Compatible",
        description="Any custom endpoint exposing the OpenAI Chat Completions specification (Groq, Together, Mistral, vLLM, LM Studio, etc.). Custom model names are fully supported.",
        docs_url="https://platform.openai.com/docs/api-reference",
        requires_base_url=True,
        default_base_url=None,
        default_models=[
            ModelPreset(
                id="custom",
                name="Custom Model",
                description="Specify your model name as required by your endpoint.",
                context_window=32768,
                is_default=True,
            ),
        ],
    ),
]


def get_provider_catalog() -> List[ProviderCatalogItem]:
    """
    Retrieve static metadata catalog of supported providers and model presets.
    """
    return list(_CATALOG)


def create_provider(config: ProviderConfig) -> BaseLLMProvider:
    """
    Factory function instantiating the appropriate provider adapter for the given configuration.
    """
    if config.provider_type == ProviderType.OPENAI:
        return OpenAIProvider(config)
    elif config.provider_type == ProviderType.GEMINI:
        return GeminiProvider(config)
    elif config.provider_type == ProviderType.ANTHROPIC:
        return AnthropicProvider(config)
    elif config.provider_type == ProviderType.OPENAI_COMPATIBLE:
        return OpenAICompatibleProvider(config)
    else:
        raise ValueError(f"Unsupported provider type: {config.provider_type}")
