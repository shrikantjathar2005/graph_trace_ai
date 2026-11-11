"""
In-memory Credential Manager for BYOK Multi-Provider LLM Integration (Milestone 3.3).

ARCHITECTURE & SECURITY CONTRACT:
1. Local Single-User Design: The backend process stores at most ONE active LLM
   provider configuration in volatile process memory at any given time.
2. No Multi-User Credential Isolation: This design is strictly intended for local
   workstation development. The backend server must NOT be hosted as a multi-tenant
   public service.
3. Volatile Storage Only: User API keys are never written to disk, SQLite, or Neo4j.
4. Write-Only Masking: Keys are returned over API boundaries exclusively as masked
   representations (e.g. 'sk-...1234' or 'AIz...6789').
5. Atomic Configuration: Updates and resets are synchronized under an internal lock
   to prevent concurrent requests from observing partial or corrupted state.
6. Immediate Purge: Application shutdown or explicit user deletion immediately
   wipes the key and configuration from memory.
"""

from datetime import datetime, timezone
import threading
from typing import Optional

from src.llm.models import ProviderConfig, ProviderStatus, ProviderType


def mask_api_key(api_key: str) -> str:
    """
    Produce a safe, non-reversible masked version of an API key for UI verification.

    Examples:
        'sk-proj-abc1234567xyz' -> 'sk-...7xyz'
        'AIzaSyB123456789'     -> 'AIz...6789'
        'short'                -> 's...t'
    """
    if not api_key:
        return ""
    clean = api_key.strip()
    if len(clean) <= 6:
        return f"{clean[0]}...{clean[-1]}" if len(clean) > 1 else "***"
    prefix = clean[:3]
    suffix = clean[-4:]
    return f"{prefix}...{suffix}"


class CredentialManager:
    """
    Thread-safe, volatile credential manager for active LLM provider configuration.
    Local single-user design: holds one active ProviderConfig in backend memory.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._active_config: Optional[ProviderConfig] = None
        self._last_tested_at: Optional[str] = None
        self._last_test_success: Optional[bool] = None

    def set_config(self, config: ProviderConfig) -> None:
        """
        Atomically store active provider configuration in volatile process memory.
        """
        with self._lock:
            self._active_config = config
            self._last_tested_at = None
            self._last_test_success = None

    def get_config(self) -> Optional[ProviderConfig]:
        """
        Retrieve active provider configuration for internal LLM invocation.
        Never exposed directly across public API boundaries.
        """
        with self._lock:
            return self._active_config

    def clear_config(self) -> None:
        """
        Purge active configuration and credentials from volatile memory.
        """
        with self._lock:
            self._active_config = None
            self._last_tested_at = None
            self._last_test_success = None

    def record_test_result(self, success: bool) -> None:
        """
        Record timestamp and result of an explicit connectivity test.
        """
        with self._lock:
            self._last_tested_at = datetime.now(timezone.utc).isoformat()
            self._last_test_success = success

    def get_status(self) -> ProviderStatus:
        """
        Produce a safe, masked status report suitable for public API exposure.
        Full keys are never returned.
        """
        with self._lock:
            if self._active_config is None:
                return ProviderStatus(
                    is_configured=False,
                    provider_type=None,
                    masked_api_key=None,
                    model=None,
                    base_url=None,
                    last_tested_at=self._last_tested_at,
                    last_test_success=self._last_test_success,
                )

            return ProviderStatus(
                is_configured=True,
                provider_type=self._active_config.provider_type,
                masked_api_key=mask_api_key(self._active_config.api_key),
                model=self._active_config.model,
                base_url=self._active_config.base_url,
                last_tested_at=self._last_tested_at,
                last_test_success=self._last_test_success,
            )


# Global singleton credential manager
_global_credential_manager: Optional[CredentialManager] = None
_credential_lock = threading.Lock()


def get_credential_manager() -> CredentialManager:
    """
    Dependency provider for the application-wide in-memory CredentialManager.
    """
    global _global_credential_manager
    if _global_credential_manager is None:
        with _credential_lock:
            if _global_credential_manager is None:
                _global_credential_manager = CredentialManager()
    return _global_credential_manager


def reset_credential_manager() -> None:
    """
    Reset singleton instance (used in test teardown).
    """
    global _global_credential_manager
    with _credential_lock:
        if _global_credential_manager is not None:
            _global_credential_manager.clear_config()
        _global_credential_manager = None
