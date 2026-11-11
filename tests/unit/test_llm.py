"""
Unit tests for Bring Your Own API Key (BYOK) Multi-Provider LLM Integration (Milestone 3.3).

Verifies credential security, in-memory isolation, write-only masking, SSRF validation,
provider adapters (OpenAI, Gemini, Anthropic, OpenAI-compatible), prompt construction,
citation integrity validation, and REST API routes.
All tests run 100% locally with zero external network access and zero paid charges.
"""

import json
from unittest.mock import MagicMock, patch
import pytest
import httpx
from fastapi.testclient import TestClient

from src.api.main import app
from src.api.dependencies import get_evidence_retriever, get_llm_service
from src.evidence.models import (
    CodeEntityEvidence,
    EvidenceBundle,
    EvidenceCertainty,
    EvidenceItem,
    EvidenceStatistics,
    EvidenceType,
    EvidenceVerificationStatus,
    SourceExcerptEvidence,
)
from src.llm import (
    CitationValidationError,
    ConfigureProviderRequest,
    CredentialManager,
    GroundedClaim,
    GroundedResponse,
    GroundingStatus,
    LLMExplainRequest,
    LLMService,
    PromptBuilder,
    ProviderAuthenticationError,
    ProviderConfig,
    ProviderNotConfiguredError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderStatus,
    ProviderTimeoutError,
    ProviderType,
    ResponseValidator,
    SecuritySSRFError,
    create_provider,
    get_credential_manager,
    get_provider_catalog,
    mask_api_key,
    reset_credential_manager,
    validate_base_url,
)
from src.llm.providers.anthropic import AnthropicProvider
from src.llm.providers.common import extract_and_parse_json
from src.llm.providers.gemini import GeminiProvider
from src.llm.providers.openai import OpenAIProvider
from src.llm.providers.openai_compatible import OpenAICompatibleProvider


@pytest.fixture(autouse=True)
def clean_credentials():
    """Ensure clean credential manager state for every test."""
    cm = get_credential_manager()
    cm.clear_config()
    yield cm
    cm.clear_config()


@pytest.fixture
def sample_evidence_bundle() -> EvidenceBundle:
    """Construct a deterministic test EvidenceBundle."""
    target = CodeEntityEvidence(
        entity_id="func_auth_123",
        name="authenticate_user",
        entity_type="Function",
        file_path="src/auth.py",
        start_line=10,
        end_line=35,
    )
    items = (
        EvidenceItem(
            id="ev-1",
            evidence_type=EvidenceType.TARGET_ENTITY,
            source_entity_id="func_auth_123",
            file_path="src/auth.py",
            start_line=10,
            end_line=35,
            verification_status=EvidenceVerificationStatus.NOT_APPLICABLE,
            certainty=EvidenceCertainty.DETERMINISTIC,
            confidence=1.0,
            explanation="Target function requested for explanation.",
            rank=1,
        ),
        EvidenceItem(
            id="ev-2",
            evidence_type=EvidenceType.REQUIREMENT_VERIFIED,
            source_entity_id="req_001",
            target_entity_id="func_auth_123",
            relationship_type="IMPLEMENTS",
            verification_status=EvidenceVerificationStatus.VERIFIED,
            certainty=EvidenceCertainty.HUMAN_VERIFIED,
            confidence=1.0,
            explanation="Verified human link to REQ-AUTH-001 (JWT Token Authentication).",
            rank=2,
        ),
        EvidenceItem(
            id="ev-3",
            evidence_type=EvidenceType.TEST_DIRECT_VERIFIED,
            source_entity_id="test_func_456",
            target_entity_id="func_auth_123",
            relationship_type="TESTED_BY",
            verification_status=EvidenceVerificationStatus.VERIFIED,
            certainty=EvidenceCertainty.HUMAN_VERIFIED,
            confidence=1.0,
            explanation="Verified unit test test_authenticate_valid_token.",
            rank=3,
        ),
    )
    excerpts = (
        SourceExcerptEvidence(
            entity_id="func_auth_123",
            file_path="src/auth.py",
            start_line=10,
            end_line=20,
            target_start_line=10,
            target_end_line=35,
            total_file_lines=50,
            content="def authenticate_user(token):\n    return verify_jwt(token)",
            source_hash="abc123hash",
        ),
    )
    return EvidenceBundle(
        request_id="req-test-bundle-001",
        repository_id="repo-test",
        snapshot_id="snap-test-01",
        target_entity_id="func_auth_123",
        target_entity=target,
        items=items,
        source_excerpts=excerpts,
        statistics=EvidenceStatistics(total_items=3, deterministic_count=1, human_verified_count=2),
    )


# ============================================================================
# 1. Credential Security & Masking Tests
# ============================================================================

def test_mask_api_key():
    """Verify write-only masking of sensitive API keys."""
    assert mask_api_key("sk-proj-1234567890abcdef") == "sk-...cdef"
    assert mask_api_key("AIzaSyB123456789") == "AIz...6789"
    assert mask_api_key("123456") == "1...6"
    assert mask_api_key("abc") == "a...c"
    assert mask_api_key("a") == "***"
    assert mask_api_key("") == ""


def test_credential_manager_memory_lifecycle(clean_credentials):
    """Verify credentials remain in memory only and return masked status."""
    cm = clean_credentials
    status = cm.get_status()
    assert not status.is_configured
    assert status.masked_api_key is None

    config = ProviderConfig(
        provider_type=ProviderType.OPENAI,
        api_key="sk-test-super-secret-key-12345",
        model="gpt-4o",
    )
    cm.set_config(config)

    # Active config internal retrieval
    assert cm.get_config().api_key == "sk-test-super-secret-key-12345"

    # Public status report never leaks the raw key
    safe_status = cm.get_status()
    assert safe_status.is_configured
    assert safe_status.provider_type == ProviderType.OPENAI
    assert safe_status.model == "gpt-4o"
    assert safe_status.masked_api_key == "sk-...2345"
    assert "super-secret" not in safe_status.masked_api_key
    assert "super-secret" not in json.dumps(safe_status.model_dump())

    # Clear configuration
    cm.clear_config()
    assert cm.get_config() is None
    assert not cm.get_status().is_configured


# ============================================================================
# 2. SSRF Protection Tests
# ============================================================================

def test_validate_base_url_allowed():
    """Verify safe base URLs pass validation."""
    assert validate_base_url("https://api.openai.com/v1") == "https://api.openai.com/v1"
    assert validate_base_url("https://api.groq.com/openai/v1/") == "https://api.groq.com/openai/v1"
    assert validate_base_url("http://127.0.0.1:11434") == "http://127.0.0.1:11434"
    assert validate_base_url("http://localhost:8000/v1") == "http://localhost:8000/v1"


def test_validate_base_url_ssrf_rejections():
    """Verify forbidden URLs are blocked with SecuritySSRFError."""
    # Cloud metadata endpoints
    with pytest.raises(SecuritySSRFError, match="cloud metadata service"):
        validate_base_url("http://169.254.169.254/latest/meta-data")

    with pytest.raises(SecuritySSRFError, match="cloud metadata service"):
        validate_base_url("http://metadata.google.internal/computeMetadata/v1")

    # Private IP ranges
    with pytest.raises(SecuritySSRFError, match="Private network address"):
        validate_base_url("http://10.0.0.1:8080")

    with pytest.raises(SecuritySSRFError, match="Private network address"):
        validate_base_url("http://192.168.1.100:5000")

    # Disallowed schemes
    with pytest.raises(SecuritySSRFError, match="Disallowed URL scheme"):
        validate_base_url("ftp://internal.server/api")

    with pytest.raises(SecuritySSRFError, match="Disallowed URL scheme"):
        validate_base_url("file:///etc/passwd")

    # Internal domains
    with pytest.raises(SecuritySSRFError, match="Internal domain name"):
        validate_base_url("http://service.corp.internal/v1")


# ============================================================================
# 3. Provider Adapters Tests (Mocked Transport)
# ============================================================================

def test_extract_and_parse_json():
    """Test extracting JSON from direct text or markdown fences."""
    # Plain JSON
    assert extract_and_parse_json('{"key": "value"}') == {"key": "value"}
    # Fenced JSON
    fenced = '```json\n{"summary": "Test summary", "claims": []}\n```'
    assert extract_and_parse_json(fenced) == {"summary": "Test summary", "claims": []}
    # Unfenced code block
    unfenced = '```\n{"result": 42}\n```'
    assert extract_and_parse_json(unfenced) == {"result": 42}
    # Text prefix
    prefixed = 'Here is the requested output:\n{"a": 1}\nThank you!'
    assert extract_and_parse_json(prefixed) == {"a": 1}

    with pytest.raises(ProviderResponseError):
        extract_and_parse_json("Not valid json at all")


def test_openai_provider_generation():
    """Verify OpenAI provider adapter handles payload and error responses."""
    config = ProviderConfig(
        provider_type=ProviderType.OPENAI,
        api_key="sk-test-openai",
        model="gpt-4o",
    )
    provider = OpenAIProvider(config)

    mock_resp = {
        "choices": [
            {
                "message": {
                    "content": json.dumps({
                        "summary": "Authenticates user JWT tokens.",
                        "claims": [{"claim_text": "Implements REQ-001.", "cited_evidence_ids": ["ev-2"]}],
                    })
                }
            }
        ]
    }

    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json=mock_resp, request=req)
        mock_client_cls.return_value = mock_client

        output = provider.generate("prompt", "system")
        assert output["summary"] == "Authenticates user JWT tokens."
        assert len(output["claims"]) == 1


def test_openai_provider_authentication_error():
    """Verify 401 raises ProviderAuthenticationError."""
    config = ProviderConfig(
        provider_type=ProviderType.OPENAI,
        api_key="sk-invalid",
        model="gpt-4o",
    )
    provider = OpenAIProvider(config)

    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        error_resp = httpx.Response(401, text="Incorrect API key provided", request=req)
        mock_client.post.return_value = error_resp
        mock_client_cls.return_value = mock_client

        with pytest.raises(ProviderAuthenticationError):
            provider.generate("prompt", "system")


def test_gemini_provider_generation():
    """Verify Gemini provider adapter formats request and parses response."""
    config = ProviderConfig(
        provider_type=ProviderType.GEMINI,
        api_key="AIzaSyTestKey",
        model="gemini-1.5-flash",
    )
    provider = GeminiProvider(config)

    mock_resp = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps({
                                "summary": "Gemini verified authentication.",
                                "claims": [],
                            })
                        }
                    ]
                }
            }
        ]
    }

    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent")
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json=mock_resp, request=req)
        mock_client_cls.return_value = mock_client

        output = provider.generate("prompt", "system")
        assert output["summary"] == "Gemini verified authentication."


def test_anthropic_provider_generation():
    """Verify Anthropic Claude provider adapter formats request and parses response."""
    config = ProviderConfig(
        provider_type=ProviderType.ANTHROPIC,
        api_key="sk-ant-test-key",
        model="claude-3-5-sonnet-20241022",
    )
    provider = AnthropicProvider(config)

    mock_resp = {
        "content": [
            {
                "type": "text",
                "text": json.dumps({
                    "summary": "Claude explanation.",
                    "claims": [{"claim_text": "Verified test coverage.", "cited_evidence_ids": ["ev-3"]}],
                }),
            }
        ]
    }

    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json=mock_resp, request=req)
        mock_client_cls.return_value = mock_client

        output = provider.generate("prompt", "system")
        assert output["summary"] == "Claude explanation."


def test_openai_compatible_provider():
    """Verify Generic OpenAI-Compatible provider with custom base URL."""
    config = ProviderConfig(
        provider_type=ProviderType.OPENAI_COMPATIBLE,
        api_key="custom-key",
        model="mistral-7b-instruct",
        base_url="http://127.0.0.1:8000/v1",
    )
    provider = OpenAICompatibleProvider(config)
    assert provider.validated_base_url == "http://127.0.0.1:8000/v1"

    mock_resp = {
        "choices": [
            {
                "message": {
                    "content": '{"summary": "Local server output.", "claims": []}'
                }
            }
        ]
    }

    req = httpx.Request("POST", "http://127.0.0.1:8000/v1/chat/completions")
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json=mock_resp, request=req)
        mock_client_cls.return_value = mock_client

        output = provider.generate("prompt", "system")
        assert output["summary"] == "Local server output."


# ============================================================================
# 4. Prompt Builder Tests
# ============================================================================

def test_prompt_builder(sample_evidence_bundle):
    """Verify prompt builder formats evidence items, excerpts, and instructions."""
    user_prompt, system_prompt = PromptBuilder.build_prompt(
        sample_evidence_bundle,
        user_question="How does this function verify tokens?",
    )

    # System prompt requirements
    assert "MANDATORY GROUNDING RULES" in system_prompt
    assert "cited_evidence_ids" in system_prompt

    # User prompt elements
    assert "authenticate_user" in user_prompt
    assert "src/auth.py" in user_prompt
    assert "ev-1" in user_prompt
    assert "ev-2" in user_prompt
    assert "ev-3" in user_prompt
    assert "How does this function verify tokens?" in user_prompt
    assert "def authenticate_user(token):" in user_prompt


# ============================================================================
# 5. Response Validator & Citation Integrity Tests
# ============================================================================

def test_response_validator_grounded(sample_evidence_bundle):
    """Verify claims citing valid evidence IDs are tagged as GROUNDED."""
    raw_output = {
        "summary": "This function handles user authentication.",
        "claims": [
            {
                "claim_text": "Implements REQ-AUTH-001 with human verification.",
                "cited_evidence_ids": ["ev-2"],
            },
            {
                "claim_text": "Exercised by test_authenticate_valid_token.",
                "cited_evidence_ids": ["ev-3"],
            },
        ],
        "unsupported_notes": "No performance benchmarks available.",
    }

    resp = ResponseValidator.validate_and_build_response(
        raw_output=raw_output,
        bundle=sample_evidence_bundle,
        provider_type=ProviderType.OPENAI,
        model_name="gpt-4o",
        user_question="Explain authentication.",
    )

    assert resp.summary == "This function handles user authentication."
    assert len(resp.claims) == 2
    assert resp.claims[0].grounding_status == GroundingStatus.GROUNDED
    assert resp.claims[1].grounding_status == GroundingStatus.GROUNDED
    assert resp.grounded_claims_count == 2
    assert resp.flagged_claims_count == 0
    assert resp.total_citations == 2
    assert resp.unsupported_notes == "No performance benchmarks available."
    assert resp.model_used == "openai:gpt-4o"


def test_response_validator_hallucinated_citations(sample_evidence_bundle):
    """Verify claims citing non-existent evidence IDs are flagged."""
    raw_output = {
        "summary": "Summary",
        "claims": [
            {
                "claim_text": "Validly supported claim.",
                "cited_evidence_ids": ["ev-1"],
            },
            {
                "claim_text": "Partially supported claim with unknown ID.",
                "cited_evidence_ids": ["ev-1", "ev-999"],
            },
            {
                "claim_text": "Completely hallucinated claim.",
                "cited_evidence_ids": ["ev-888", "fake-citation"],
            },
            {
                "claim_text": "Claim with zero citations.",
                "cited_evidence_ids": [],
            },
        ],
    }

    resp = ResponseValidator.validate_and_build_response(
        raw_output=raw_output,
        bundle=sample_evidence_bundle,
        provider_type=ProviderType.GEMINI,
        model_name="gemini-1.5-flash",
    )

    assert resp.claims[0].grounding_status == GroundingStatus.GROUNDED
    assert resp.claims[1].grounding_status == GroundingStatus.PARTIALLY_GROUNDED
    assert "ev-999" in resp.claims[1].validation_notes[0]

    assert resp.claims[2].grounding_status == GroundingStatus.FLAGGED
    assert "ev-888" in resp.claims[2].validation_notes[0]

    assert resp.claims[3].grounding_status == GroundingStatus.UNSUPPORTED
    assert resp.grounded_claims_count == 1
    assert resp.flagged_claims_count == 3


# ============================================================================
# 6. LLMService Orchestration Tests
# ============================================================================

def test_llm_service_workflow(sample_evidence_bundle):
    """Verify LLMService end-to-end orchestration with mocked provider and retriever."""
    retriever_mock = MagicMock()
    retriever_mock.retrieve_evidence.return_value = sample_evidence_bundle

    service = LLMService(
        credential_manager=get_credential_manager(),
        evidence_retriever=retriever_mock,
    )

    # 1. Initially unconfigured -> raises ProviderNotConfiguredError
    with pytest.raises(ProviderNotConfiguredError):
        service.explain_entity(LLMExplainRequest(target_entity_id="func_auth_123"))

    # 2. Configure provider
    config_req = ConfigureProviderRequest(
        provider_type=ProviderType.OPENAI,
        api_key="sk-test-valid-key-9999",
        model="gpt-4o",
    )
    status = service.configure_provider(config_req)
    assert status.is_configured
    assert status.masked_api_key == "sk-...9999"

    # 3. Explain entity
    mock_llm_resp = {
        "summary": "Verified user authentication module.",
        "claims": [
            {"claim_text": "Implements requirement REQ-001.", "cited_evidence_ids": ["ev-2"]}
        ],
    }
    with patch("src.llm.providers.openai.OpenAIProvider.generate", return_value=mock_llm_resp):
        response = service.explain_entity(
            LLMExplainRequest(
                target_entity_id="func_auth_123",
                question="What requirement does this implement?",
            )
        )
        assert response.summary == "Verified user authentication module."
        assert len(response.claims) == 1
        assert response.claims[0].grounding_status == GroundingStatus.GROUNDED
        assert response.total_citations == 1

    # 4. Clear configuration
    service.clear_configuration()
    assert not service.get_status().is_configured


# ============================================================================
# 7. REST API Endpoints Tests
# ============================================================================

def test_api_list_providers():
    """Verify GET /api/v1/llm/providers returns catalog."""
    client = TestClient(app)
    response = client.get("/api/v1/llm/providers")
    assert response.status_code == 200
    providers = response.json()
    assert len(providers) >= 4
    types = [p["provider_type"] for p in providers]
    assert "openai" in types
    assert "gemini" in types
    assert "anthropic" in types
    assert "openai_compatible" in types


def test_api_configure_and_status_lifecycle():
    """Verify POST and DELETE /api/v1/llm/providers/configure."""
    client = TestClient(app)

    # Clear initially
    client.delete("/api/v1/llm/providers/configure")
    res = client.get("/api/v1/llm/providers/status")
    assert res.status_code == 200
    assert not res.json()["is_configured"]

    # Configure
    conf_payload = {
        "provider_type": "openai",
        "api_key": "sk-proj-test123456789",
        "model": "gpt-4o",
    }
    res = client.post("/api/v1/llm/providers/configure", json=conf_payload)
    assert res.status_code == 200
    status_data = res.json()
    assert status_data["is_configured"]
    assert status_data["masked_api_key"] == "sk-...6789"
    assert "test12345" not in json.dumps(status_data)

    # Rejection of invalid SSRF base URL
    bad_conf = {
        "provider_type": "openai_compatible",
        "api_key": "any-key",
        "model": "custom-model",
        "base_url": "http://169.254.169.254/v1",
    }
    res_bad = client.post("/api/v1/llm/providers/configure", json=bad_conf)
    assert res_bad.status_code == 400
    assert "cloud metadata" in res_bad.json()["detail"].lower()

    # Clear
    res_del = client.delete("/api/v1/llm/providers/configure")
    assert res_del.status_code == 200
    res_stat = client.get("/api/v1/llm/providers/status")
    assert not res_stat.json()["is_configured"]


def test_api_explain_unconfigured():
    """Verify POST /api/v1/llm/explain returns 400 when unconfigured."""
    client = TestClient(app)
    client.delete("/api/v1/llm/providers/configure")

    res = client.post(
        "/api/v1/llm/explain",
        json={"target_entity_id": "func_any_123"},
    )
    assert res.status_code == 400
    assert "No active LLM provider configured" in res.json()["detail"]


def test_api_explain_successful(sample_evidence_bundle):
    """Verify POST /api/v1/llm/explain with configured provider and mocked inference."""
    client = TestClient(app)

    # 1. Configure provider
    client.post(
        "/api/v1/llm/providers/configure",
        json={
            "provider_type": "gemini",
            "api_key": "AIzaSyTestKey12345",
            "model": "gemini-1.5-flash",
        },
    )

    # 2. Mock EvidenceRetriever dependency and GeminiProvider generate
    mock_retriever = MagicMock()
    mock_retriever.retrieve_evidence.return_value = sample_evidence_bundle

    mock_llm_json = {
        "summary": "Function authenticate_user verifies tokens.",
        "claims": [
            {
                "claim_text": "Linked to REQ-AUTH-001.",
                "cited_evidence_ids": ["ev-2"],
            }
        ],
        "unsupported_notes": "None.",
    }

    app.dependency_overrides[get_evidence_retriever] = lambda: mock_retriever

    try:
        with patch("src.llm.providers.gemini.GeminiProvider.generate", return_value=mock_llm_json):
            res = client.post(
                "/api/v1/llm/explain",
                json={
                    "target_entity_id": "func_auth_123",
                    "question": "What does this do?",
                },
            )
            assert res.status_code == 200
            data = res.json()
            assert data["summary"] == "Function authenticate_user verifies tokens."
            assert len(data["claims"]) == 1
            assert data["claims"][0]["grounding_status"] == "grounded"
            assert data["provider_used"] == "gemini"
            assert data["model_used"] == "gemini:gemini-1.5-flash"
    finally:
        app.dependency_overrides.pop(get_evidence_retriever, None)


def test_provider_test_connection_methods():
    """Verify test_connection() for all supported provider types with mocked responses."""
    # 1. OpenAI
    openai_prov = OpenAIProvider(ProviderConfig(provider_type=ProviderType.OPENAI, api_key="sk-test", model="gpt-4o"))
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json={"choices": []}, request=req)
        mock_client_cls.return_value = mock_client
        res = openai_prov.test_connection()
        assert res.success
        assert res.latency_ms >= 0

    # 2. Gemini
    gemini_prov = GeminiProvider(ProviderConfig(provider_type=ProviderType.GEMINI, api_key="AIzaSy", model="gemini-1.5-flash"))
    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent")
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json={"candidates": []}, request=req)
        mock_client_cls.return_value = mock_client
        res = gemini_prov.test_connection()
        assert res.success

    # 3. Anthropic
    anthropic_prov = AnthropicProvider(ProviderConfig(provider_type=ProviderType.ANTHROPIC, api_key="sk-ant", model="claude-3-5-sonnet-20241022"))
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json={"content": []}, request=req)
        mock_client_cls.return_value = mock_client
        res = anthropic_prov.test_connection()
        assert res.success

    # 4. OpenAI-Compatible
    compat_prov = OpenAICompatibleProvider(ProviderConfig(provider_type=ProviderType.OPENAI_COMPATIBLE, api_key="key", model="m", base_url="http://127.0.0.1:8000/v1"))
    req = httpx.Request("POST", "http://127.0.0.1:8000/v1/chat/completions")
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json={"choices": []}, request=req)
        mock_client_cls.return_value = mock_client
        res = compat_prov.test_connection()
        assert res.success


def test_api_test_provider_endpoint():
    """Verify POST /api/v1/llm/providers/test executes connectivity test."""
    client = TestClient(app)

    # Configure provider
    client.post(
        "/api/v1/llm/providers/configure",
        json={"provider_type": "openai", "api_key": "sk-test-1234", "model": "gpt-4o"},
    )

    with patch("src.llm.providers.openai.OpenAIProvider.test_connection") as mock_test:
        from src.llm.models import TestProviderResponse
        mock_test.return_value = TestProviderResponse(
            success=True,
            provider_type=ProviderType.OPENAI,
            model="gpt-4o",
            message="OpenAI connection verified.",
            latency_ms=120.5,
        )

        res = client.post("/api/v1/llm/providers/test")
        assert res.status_code == 200
        data = res.json()
        assert data["success"]
        assert data["provider_type"] == "openai"
        assert data["latency_ms"] == 120.5

    # Check status recorded test outcome
    stat = client.get("/api/v1/llm/providers/status").json()
    assert stat["last_test_success"] is True
    assert stat["last_tested_at"] is not None


def test_api_explain_provider_error_mappings(sample_evidence_bundle):
    """Verify provider errors map to proper HTTP status codes."""
    client = TestClient(app)
    client.post(
        "/api/v1/llm/providers/configure",
        json={"provider_type": "openai", "api_key": "sk-test", "model": "gpt-4o"},
    )

    mock_retriever = MagicMock()
    mock_retriever.retrieve_evidence.return_value = sample_evidence_bundle
    app.dependency_overrides[get_evidence_retriever] = lambda: mock_retriever

    try:
        # 1. 401 Unauthorized
        with patch("src.llm.providers.openai.OpenAIProvider.generate", side_effect=ProviderAuthenticationError("Bad API key")):
            res = client.post("/api/v1/llm/explain", json={"target_entity_id": "func_auth_123"})
            assert res.status_code == 401

        # 2. 429 Too Many Requests
        with patch("src.llm.providers.openai.OpenAIProvider.generate", side_effect=ProviderRateLimitError("Quota exceeded")):
            res = client.post("/api/v1/llm/explain", json={"target_entity_id": "func_auth_123"})
            assert res.status_code == 429

        # 3. 504 Gateway Timeout
        with patch("src.llm.providers.openai.OpenAIProvider.generate", side_effect=ProviderTimeoutError("Timed out")):
            res = client.post("/api/v1/llm/explain", json={"target_entity_id": "func_auth_123"})
            assert res.status_code == 504

        # 4. 502 Bad Gateway
        with patch("src.llm.providers.openai.OpenAIProvider.generate", side_effect=ProviderResponseError("Corrupt response")):
            res = client.post("/api/v1/llm/explain", json={"target_entity_id": "func_auth_123"})
            assert res.status_code == 502
    finally:
        app.dependency_overrides.pop(get_evidence_retriever, None)


def test_prompt_builder_empty_bundle():
    """Verify PromptBuilder gracefully formats bundles with zero items or excerpts."""
    bundle = EvidenceBundle(
        request_id="req-empty",
        repository_id="repo-empty",
        snapshot_id="snap-empty",
        target_entity_id="entity_none",
        items=(),
        source_excerpts=(),
    )
    user_p, sys_p = PromptBuilder.build_prompt(bundle)
    assert "No specific evidence items retrieved." in user_p
    assert "No source excerpts available." in user_p
    assert "MANDATORY GROUNDING RULES" in sys_p


# ============================================================================
# 8. M3.3 Audit Verification Tests (Security, Leakage, Invariants, Citations)
# ============================================================================

def test_cross_provider_key_reuse_rejected():
    """Verify switching providers with KEEP_EXISTING key is strictly rejected."""
    service = LLMService()

    # 1. Configure initial OpenAI provider
    service.configure_provider(
        ConfigureProviderRequest(
            provider_type=ProviderType.OPENAI,
            api_key="sk-openai-original-key",
            model="gpt-4o",
        )
    )
    assert service.get_status().provider_type == ProviderType.OPENAI

    # 2. Attempt to switch to Anthropic reusing KEEP_EXISTING
    with pytest.raises(ValueError, match="Cannot reuse existing API key when changing provider"):
        service.configure_provider(
            ConfigureProviderRequest(
                provider_type=ProviderType.ANTHROPIC,
                api_key="KEEP_EXISTING",
                model="claude-3-5-sonnet-20241022",
            )
        )

    # 3. Verify original OpenAI configuration is preserved intact (atomic guarantee)
    status = service.get_status()
    assert status.provider_type == ProviderType.OPENAI
    assert status.model == "gpt-4o"
    assert status.masked_api_key == "sk-...-key"


def test_atomic_configuration_failure_preserves_previous():
    """Verify that submitting invalid configuration never corrupts active credentials."""
    service = LLMService()

    # Configure valid Gemini setup
    service.configure_provider(
        ConfigureProviderRequest(
            provider_type=ProviderType.GEMINI,
            api_key="AIzaSy12345678901234567890",
            model="gemini-2.0-flash",
        )
    )
    assert service.get_status().model == "gemini-2.0-flash"

    # Attempt to submit empty model ID
    with pytest.raises(ValueError, match="Model ID cannot be empty"):
        service.configure_provider(
            ConfigureProviderRequest(
                provider_type=ProviderType.GEMINI,
                api_key="new-key-123",
                model="   ",
            )
        )

    # Status must still be the previous valid configuration
    status = service.get_status()
    assert status.is_configured
    assert status.model == "gemini-2.0-flash"


def test_no_citation_manufacturing_on_missing_claims(sample_evidence_bundle):
    """Verify ResponseValidator never manufactures citations when LLM omits claims."""
    raw_output = {
        "summary": "This component performs authentication with token validation.",
        # Model returns no claims or claims is null/missing
    }

    response = ResponseValidator.validate_and_build_response(
        raw_output=raw_output,
        bundle=sample_evidence_bundle,
        provider_type=ProviderType.OPENAI,
        model_name="gpt-4o",
    )

    # Must contain 1 claim matching summary, but with ZERO cited IDs and UNSUPPORTED status
    assert len(response.claims) == 1
    claim = response.claims[0]
    assert claim.claim_text == "This component performs authentication with token validation."
    assert claim.cited_evidence_ids == []
    assert claim.grounding_status == GroundingStatus.UNSUPPORTED
    assert any("No evidence cited" in note for note in claim.validation_notes)
    assert response.grounded_claims_count == 0
    assert response.flagged_claims_count == 1


def test_ssrf_ipv4_mapped_ipv6_and_dns_rebinding():
    """Verify IPv4-mapped IPv6 addresses and DNS rebinding to private IPs are blocked."""
    # 1. IPv4-mapped IPv6 loopback blocked when loopback disabled
    with pytest.raises(SecuritySSRFError, match="Loopback IP"):
        validate_base_url("http://[::ffff:127.0.0.1]:8080/v1", allow_loopback=False)

    # 2. IPv4-mapped IPv6 cloud metadata blocked always
    with pytest.raises(SecuritySSRFError, match="cloud metadata IP"):
        validate_base_url("http://[::ffff:169.254.169.254]/v1", allow_loopback=True)

    # 3. IPv4-mapped IPv6 private network blocked
    with pytest.raises(SecuritySSRFError, match="Private network address"):
        validate_base_url("http://[::ffff:10.0.0.1]:8080/v1", allow_loopback=True)

    # 4. External endpoint with plain HTTP rejected
    with pytest.raises(SecuritySSRFError, match="must use secure HTTPS"):
        validate_base_url("http://custom-model-server.com/v1", allow_loopback=True)

    # 5. DNS rebinding: Domain resolving to a private IP is blocked
    def mock_private_dns(host, port):
        return ["10.10.10.10"]

    with pytest.raises(SecuritySSRFError, match="Private network address"):
        validate_base_url("https://malicious-rebinding.example.com", dns_resolver=mock_private_dns)

    # 6. DNS rebinding: Domain resolving to metadata IP is blocked
    def mock_meta_dns(host, port):
        return ["169.254.169.254"]

    with pytest.raises(SecuritySSRFError, match="cloud metadata IP"):
        validate_base_url("https://metadata-rebinding.example.com", dns_resolver=mock_meta_dns)


def test_response_size_cap_enforcement():
    """Verify responses exceeding MAX_RESPONSE_BYTES (10 MB) are rejected."""
    config = ProviderConfig(provider_type=ProviderType.OPENAI, api_key="sk-test", model="gpt-4o")
    provider = OpenAIProvider(config)

    # Simulated response with Content-Length header > 10MB
    huge_resp = httpx.Response(
        200,
        headers={"content-length": str(11 * 1024 * 1024)},
        content=b"small",
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )
    with pytest.raises(ProviderResponseError, match="exceeded maximum"):
        provider._verify_response_size(huge_resp)


def test_token_usage_parsing_all_providers():
    """Verify token usage metadata is parsed accurately across all provider adapters."""
    # 1. OpenAI
    openai_prov = OpenAIProvider(ProviderConfig(provider_type=ProviderType.OPENAI, api_key="sk-test", model="gpt-4o"))
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    payload = {
        "choices": [{"message": {"content": '{"summary": "test", "claims": []}'}}],
        "usage": {"prompt_tokens": 150, "completion_tokens": 40, "total_tokens": 190},
    }
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json=payload, request=req)
        mock_client_cls.return_value = mock_client
        res = openai_prov.generate("prompt", "sys")
        assert "_usage" in res
        usage = res["_usage"]
        assert usage.prompt_tokens == 150
        assert usage.completion_tokens == 40
        assert usage.total_tokens == 190

    # 2. Gemini
    gemini_prov = GeminiProvider(ProviderConfig(provider_type=ProviderType.GEMINI, api_key="AIzaSy", model="gemini-2.0-flash"))
    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent")
    payload = {
        "candidates": [{"content": {"parts": [{"text": '{"summary": "test", "claims": []}'}]}}],
        "usageMetadata": {"promptTokenCount": 200, "candidatesTokenCount": 60, "totalTokenCount": 260},
    }
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json=payload, request=req)
        mock_client_cls.return_value = mock_client
        res = gemini_prov.generate("prompt", "sys")
        assert "_usage" in res
        usage = res["_usage"]
        assert usage.prompt_tokens == 200
        assert usage.completion_tokens == 60
        assert usage.total_tokens == 260

    # 3. Anthropic
    anthropic_prov = AnthropicProvider(ProviderConfig(provider_type=ProviderType.ANTHROPIC, api_key="sk-ant", model="claude-3-5-sonnet-20241022"))
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    payload = {
        "content": [{"text": '{"summary": "test", "claims": []}'}],
        "usage": {"input_tokens": 300, "output_tokens": 80},
    }
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json=payload, request=req)
        mock_client_cls.return_value = mock_client
        res = anthropic_prov.generate("prompt", "sys")
        assert "_usage" in res
        usage = res["_usage"]
        assert usage.prompt_tokens == 300
        assert usage.completion_tokens == 80
        assert usage.total_tokens == 380


def test_privacy_source_excerpts_exclusion(sample_evidence_bundle):
    """Verify include_source_excerpts=False strictly omits code from prompt and reflects in response."""
    # 1. Prompt check
    user_p, _ = PromptBuilder.build_prompt(
        bundle=sample_evidence_bundle,
        include_source_excerpts=False,
    )
    assert "verify_jwt" not in user_p
    assert "def authenticate_user" not in user_p
    assert "Source code excerpts excluded by developer privacy setting" in user_p

    # 2. Response validator check
    raw_output = {"summary": "Metadata-only summary", "claims": []}
    res = ResponseValidator.validate_and_build_response(
        raw_output=raw_output,
        bundle=sample_evidence_bundle,
        provider_type=ProviderType.OPENAI,
        model_name="gpt-4o",
        source_excerpts_transmitted=False,
    )
    assert res.source_excerpts_transmitted is False


def test_error_sanitization_scrubs_secrets():
    """Verify sanitize_error_text scrubs bearer tokens and explicit API keys."""
    from src.llm.security import sanitize_error_text

    secret_key = "sk-proj-super-secret-123456789012345"
    raw_msg = f"Failed to authenticate with Bearer {secret_key}. Header: Authorization: Bearer {secret_key}"
    sanitized = sanitize_error_text(raw_msg, secret=secret_key)

    assert secret_key not in sanitized
    assert "[REDACTED_SECRET]" in sanitized or "[REDACTED_TOKEN]" in sanitized


def test_api_dynamic_model_discovery():
    """Verify GET /api/v1/llm/providers/models endpoint lists discovered models."""
    client = TestClient(app)

    # Configure provider
    client.post(
        "/api/v1/llm/providers/configure",
        json={"provider_type": "openai", "api_key": "sk-test-key", "model": "gpt-4o"},
    )

    from src.llm.models import DiscoveredModel
    mock_models = [
        DiscoveredModel(id="gpt-4o", display_name="GPT-4o"),
        DiscoveredModel(id="gpt-4o-mini", display_name="GPT-4o mini"),
        DiscoveredModel(id="o3-mini", display_name="o3-mini"),
    ]

    with patch("src.llm.providers.openai.OpenAIProvider.list_models", return_value=mock_models):
        res = client.get("/api/v1/llm/providers/models")
        assert res.status_code == 200
        data = res.json()
        assert len(data) == 3
        assert data[0]["id"] == "gpt-4o"
        assert data[2]["id"] == "o3-mini"


