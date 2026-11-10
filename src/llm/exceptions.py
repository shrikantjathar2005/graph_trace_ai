"""
Exception hierarchy for BYOK Multi-Provider LLM Integration (Milestone 3.3).
"""


class LLMError(Exception):
    """Base exception for all LLM module operations."""
    pass


class ProviderNotConfiguredError(LLMError):
    """Raised when an LLM operation is requested but no provider is configured."""
    pass


class ProviderAuthenticationError(LLMError):
    """Raised when provider rejects credentials (HTTP 401/403)."""
    pass


class ProviderRateLimitError(LLMError):
    """Raised when provider rate limit is exceeded (HTTP 429)."""
    pass


class ProviderTimeoutError(LLMError):
    """Raised when request to provider times out."""
    pass


class ProviderResponseError(LLMError):
    """Raised when provider returns an unexpected response status or invalid format."""
    pass


class CitationValidationError(LLMError):
    """Raised when LLM citations cannot be validated or format is fundamentally corrupt."""
    pass


class SecuritySSRFError(LLMError):
    """Raised when a custom base URL fails security or SSRF validation."""
    pass
