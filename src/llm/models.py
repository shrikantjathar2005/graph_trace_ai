"""
Domain and Data Transfer Models for BYOK Multi-Provider LLM Integration (Milestone 3.3).

Defines immutable models for provider configurations, credential statuses,
grounded claims, structured responses, token usage, and provider catalog metadata.

Note: GraphTrace AI implements a local single-user design. Credential state is held
in volatile backend process memory and is not designed for multi-tenant isolation.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class ProviderType(str, Enum):
    """
    Supported LLM provider types for Bring Your Own API Key (BYOK) integration.
    """
    OPENAI = "openai"
    GEMINI = "gemini"
    ANTHROPIC = "anthropic"
    OPENAI_COMPATIBLE = "openai_compatible"


class GroundingStatus(str, Enum):
    """
    Referential citation verification status of an assertion against retrieved evidence.

    NOTE ON EPISTEMIC MEANING:
    This status evaluates citation referential integrity (whether the cited
    evidence ID actually exists in the retrieved EvidenceBundle), NOT automated
    proof of semantic entailment.
    - GROUNDED: All cited evidence IDs exist in the retrieved EvidenceBundle.
    - PARTIALLY_GROUNDED: Some cited IDs exist, but unrecognized IDs were also cited.
    - FLAGGED: All cited IDs are non-existent (hallucinated citations).
    - UNSUPPORTED: The model made an assertion without citing any evidence ID.
    """
    GROUNDED = "grounded"
    PARTIALLY_GROUNDED = "partially_grounded"
    UNSUPPORTED = "unsupported"
    FLAGGED = "flagged"


class ModelPreset(BaseModel):
    """
    Recommended model metadata for a provider.
    Presets represent curated suggestions and do not guarantee that every user's
    API account has permission or quota for that specific model.
    """
    model_config = ConfigDict(frozen=True)

    id: str = Field(..., description="Unique model identifier used in API requests.")
    name: str = Field(..., description="Human-readable display name.")
    description: str = Field(..., description="Model capability description.")
    context_window: int = Field(..., description="Maximum context window in tokens.")
    is_default: bool = Field(False, description="Whether this is the recommended default preset.")


class DiscoveredModel(BaseModel):
    """
    Model information discovered directly from the provider API.
    """
    model_config = ConfigDict(frozen=True)

    id: str = Field(..., description="Unique model identifier.")
    name: Optional[str] = Field(None, description="Human-readable display name if reported.")
    description: Optional[str] = Field(None, description="Model description if available.")
    is_preset: bool = Field(False, description="Whether this model is in GraphTrace recommended presets.")


class ProviderCatalogItem(BaseModel):
    """
    Catalog entry describing a supported LLM provider.
    """
    model_config = ConfigDict(frozen=True)

    provider_type: ProviderType = Field(..., description="Provider identifier enum.")
    name: str = Field(..., description="Display name.")
    description: str = Field(..., description="Summary of provider and billing model.")
    docs_url: str = Field(..., description="Documentation link for obtaining an API key.")
    requires_base_url: bool = Field(False, description="Whether a custom base URL is required.")
    default_base_url: Optional[str] = Field(None, description="Default API endpoint if standard.")
    default_models: List[ModelPreset] = Field(default_factory=list, description="Curated recommended presets.")


class ProviderConfig(BaseModel):
    """
    Runtime provider configuration held in process memory.
    Local single-user design: holds at most one active provider configuration per process.
    """
    model_config = ConfigDict(frozen=True)

    provider_type: ProviderType = Field(..., description="Active provider type.")
    api_key: str = Field(..., min_length=1, description="Raw API key held in process memory only.")
    model: str = Field(..., min_length=1, description="Target model identifier.")
    base_url: Optional[str] = Field(None, description="Custom base URL for generic OpenAI-compatible.")
    timeout_seconds: float = Field(30.0, ge=5.0, le=120.0, description="HTTP request timeout.")


class ProviderStatus(BaseModel):
    """
    Safe provider status report (write-only credentials; raw key is never exposed).
    """
    model_config = ConfigDict(frozen=True)

    is_configured: bool = Field(..., description="Whether a provider is currently active.")
    provider_type: Optional[ProviderType] = Field(None, description="Configured provider type.")
    masked_api_key: Optional[str] = Field(None, description="Masked key representation, e.g. sk-...1234.")
    model: Optional[str] = Field(None, description="Selected model identifier.")
    base_url: Optional[str] = Field(None, description="Configured base URL.")
    last_tested_at: Optional[str] = Field(None, description="ISO timestamp of last connection test.")
    last_test_success: Optional[bool] = Field(None, description="Result of last connection test.")


class ConfigureProviderRequest(BaseModel):
    """
    Request payload to set or update active LLM provider credentials.
    """
    model_config = ConfigDict(extra="forbid")

    provider_type: ProviderType = Field(..., description="Target provider type.")
    api_key: str = Field(..., min_length=1, description="User-supplied API key.")
    model: str = Field(..., min_length=1, description="Model ID to invoke.")
    base_url: Optional[str] = Field(None, description="Optional custom base URL.")
    timeout_seconds: Optional[float] = Field(30.0, ge=5.0, le=120.0, description="Timeout in seconds.")


class TestProviderRequest(BaseModel):
    """
    Optional payload for on-demand connection testing.
    If fields are omitted, the currently configured provider in memory is tested.
    """
    model_config = ConfigDict(extra="forbid")

    provider_type: Optional[ProviderType] = Field(None, description="Provider type to test.")
    api_key: Optional[str] = Field(None, description="API key to test (uses active if omitted).")
    model: Optional[str] = Field(None, description="Model to test (uses active if omitted).")
    base_url: Optional[str] = Field(None, description="Base URL to test.")


class TestProviderResponse(BaseModel):
    """
    Result of a provider connectivity test.
    """
    model_config = ConfigDict(frozen=True)

    success: bool = Field(..., description="Whether the connectivity test succeeded.")
    provider_type: ProviderType = Field(..., description="Tested provider type.")
    model: str = Field(..., description="Tested model.")
    message: str = Field(..., description="Human-readable status or error description.")
    latency_ms: float = Field(..., ge=0.0, description="Round-trip test latency in milliseconds.")


class TokenUsage(BaseModel):
    """
    Token usage metadata reported by the upstream provider.
    Does NOT calculate monetary spending or guarantee billing limits.
    """
    model_config = ConfigDict(frozen=True)

    prompt_tokens: Optional[int] = Field(None, ge=0, description="Input/prompt tokens consumed.")
    completion_tokens: Optional[int] = Field(None, ge=0, description="Generated output tokens consumed.")
    total_tokens: Optional[int] = Field(None, ge=0, description="Total tokens consumed.")


class LLMExplainRequest(BaseModel):
    """
    Request to generate an evidence-grounded explanation for a code entity.
    """
    model_config = ConfigDict(extra="forbid")

    target_entity_id: str = Field(..., min_length=1, description="Target entity ID to explain.")
    snapshot_id: Optional[str] = Field(None, description="Target snapshot ID (inferred if omitted).")
    repository_id: Optional[str] = Field(None, description="Repository ID (inferred if omitted).")
    question: Optional[str] = Field(
        None,
        description="Specific question about the entity (e.g. 'How is authentication enforced?').",
    )
    max_depth: int = Field(3, ge=1, le=5, description="Evidence retrieval depth.")
    max_evidence_items: int = Field(60, ge=10, le=200, description="Maximum evidence items to retrieve.")
    include_heuristic: bool = Field(False, description="Whether to include heuristic evidence.")
    include_source_excerpts: bool = Field(
        True,
        description="Whether to transmit source code excerpts to external provider. Set False for metadata-only transmission.",
    )
    max_output_tokens: Optional[int] = Field(
        4096,
        ge=100,
        le=8192,
        description="Maximum generation token budget requested from provider.",
    )


class GroundedClaim(BaseModel):
    """
    A single factual statement extracted from LLM output with evidence citations.
    """
    model_config = ConfigDict(frozen=True)

    claim_text: str = Field(..., description="The factual statement or assertion.")
    cited_evidence_ids: List[str] = Field(
        default_factory=list,
        description="Evidence item IDs cited as proof for this claim.",
    )
    grounding_status: GroundingStatus = Field(
        GroundingStatus.GROUNDED,
        description="Citation referential integrity status against the retrieved EvidenceBundle.",
    )
    validation_notes: List[str] = Field(
        default_factory=list,
        description="Notices regarding missing citations or non-existent evidence IDs.",
    )


class GroundedResponse(BaseModel):
    """
    Structured, evidence-grounded explanation response returned to the client.
    """
    model_config = ConfigDict(frozen=True)

    target_entity_id: str = Field(..., description="Target code entity analyzed.")
    snapshot_id: str = Field(..., description="Snapshot ID analyzed.")
    repository_id: str = Field(..., description="Repository ID analyzed.")
    retrieval_request_id: str = Field(..., description="ID of the authoritative EvidenceBundle.")
    question: Optional[str] = Field(None, description="Developer query that was answered.")
    summary: str = Field(..., description="High-level grounded explanation summary.")
    claims: List[GroundedClaim] = Field(default_factory=list, description="Granular cited claims.")
    unsupported_notes: Optional[str] = Field(
        None,
        description="Notes on missing evidence or questions unanswerable with available facts.",
    )
    model_used: str = Field(..., description="Provider and model used (e.g. openai:gpt-4o).")
    provider_used: ProviderType = Field(..., description="Provider type used.")
    total_citations: int = Field(..., ge=0, description="Total evidence citations across all claims.")
    grounded_claims_count: int = Field(..., ge=0, description="Count of fully grounded claims.")
    flagged_claims_count: int = Field(..., ge=0, description="Count of flagged or ungrounded claims.")
    token_usage: Optional[TokenUsage] = Field(None, description="Reported token consumption if provided.")
    latency_ms: Optional[float] = Field(None, ge=0.0, description="Round-trip inference duration in milliseconds.")
    source_excerpts_transmitted: bool = Field(True, description="Whether raw source code was transmitted.")
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO 8601 generation timestamp.",
    )
