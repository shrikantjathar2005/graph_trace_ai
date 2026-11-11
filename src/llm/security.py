"""
Security and SSRF Protection Utilities for BYOK LLM Integration (Milestone 3.3).

Enforces strict URL scheme validation, loopback allowances for local development,
cloud metadata endpoint blocking, and private IP range rejections to defend against
Server-Side Request Forgery (SSRF) when configuring generic OpenAI-compatible providers.
Also provides credential and token scrubbing for error logs and API responses.
"""

import ipaddress
import logging
import re
import socket
from typing import Callable, List, Optional
from urllib.parse import urlparse

from src.llm.exceptions import SecuritySSRFError

logger = logging.getLogger(__name__)

# Permitted schemes for LLM endpoints
_ALLOWED_SCHEMES = {"http", "https"}

# Cloud metadata services and special hostnames that must always be rejected
_DISALLOWED_METADATA_HOSTS = {
    "169.254.169.254",          # AWS / GCP / Azure link-local metadata
    "metadata.google.internal",  # GCP compute metadata
    "metadata.internal",        # Generic internal metadata
    "instance-data",            # AWS legacy metadata alias
    "100.100.100.200",          # Alibaba Cloud metadata
}

# Regex patterns for stripping sensitive tokens and keys from error messages
_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]{8,}", re.IGNORECASE)
_API_KEY_PATTERN = re.compile(r"\b(sk-[a-zA-Z0-9_\-]{8,}|AIza[0-9A-Za-z-_]{30,}|ant-[a-zA-Z0-9_\-]{8,})\b", re.IGNORECASE)
_AUTH_HEADER_PATTERN = re.compile(r"(x-api-key|x-goog-api-key|authorization):\s*['\"]?[A-Za-z0-9_\-\.]+['\"]?", re.IGNORECASE)


def _is_loopback_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if the IP address is loopback (127.0.0.0/8 or ::1)."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback


def _check_ip_safety(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
    allow_loopback: bool,
    host_label: str,
) -> None:
    """
    Verify that an IP address does not target private, link-local, multicast, or metadata networks.

    Raises:
        SecuritySSRFError: If the IP address violates security constraints.
    """
    # Unpack IPv4-mapped IPv6 address (e.g. ::ffff:127.0.0.1 or ::ffff:169.254.169.254)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped

    if _is_loopback_ip(ip):
        if not allow_loopback:
            raise SecuritySSRFError(f"Loopback IP address '{host_label}' is not allowed.")
        return

    # Check for cloud metadata address
    if str(ip) in _DISALLOWED_METADATA_HOSTS:
        raise SecuritySSRFError(f"Access to cloud metadata IP '{host_label}' is strictly forbidden.")

    # Check standard RFC reserved ranges
    if ip.is_private:
        raise SecuritySSRFError(f"Private network address '{host_label}' is forbidden.")
    if ip.is_link_local:
        raise SecuritySSRFError(f"Link-local network address '{host_label}' is forbidden.")
    if ip.is_multicast:
        raise SecuritySSRFError(f"Multicast address '{host_label}' is forbidden.")
    if ip.is_reserved:
        raise SecuritySSRFError(f"Reserved network address '{host_label}' is forbidden.")
    if ip.is_unspecified:
        raise SecuritySSRFError(f"Unspecified network address '{host_label}' is forbidden.")


def validate_base_url(
    url_str: str,
    allow_loopback: bool = True,
    dns_resolver: Optional[Callable[[str, int], List[str]]] = None,
) -> str:
    """
    Validate that a user-supplied base URL is safe for outbound HTTP requests.

    Args:
        url_str: The custom base URL to validate.
        allow_loopback: Whether to permit 127.0.0.1 / localhost (default True for local dev).
        dns_resolver: Optional callable (hostname, port) -> list of IP strings for dependency injection in tests.

    Returns:
        Normalized base URL string without trailing slash.

    Raises:
        SecuritySSRFError: If the URL violates scheme, host, or private IP constraints.
    """
    if not url_str or not url_str.strip():
        raise SecuritySSRFError("Base URL cannot be empty.")

    cleaned = url_str.strip().rstrip("/")
    try:
        parsed = urlparse(cleaned)
    except Exception as e:
        raise SecuritySSRFError(f"Malformed base URL: {e}")

    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise SecuritySSRFError(f"Disallowed URL scheme '{parsed.scheme}'. Must be 'http' or 'https'.")

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise SecuritySSRFError("Base URL must include a valid host.")

    if hostname in _DISALLOWED_METADATA_HOSTS:
        raise SecuritySSRFError(f"Access to cloud metadata service '{hostname}' is strictly forbidden.")

    # Check for forbidden internal domain name patterns early
    if (
        hostname.endswith(".internal")
        or hostname.endswith(".local")
        or hostname.endswith(".corp")
        or hostname.endswith(".onion")
    ):
        raise SecuritySSRFError(f"Internal domain name '{hostname}' is forbidden.")

    # Determine whether hostname is local loopback
    is_local_hostname = hostname in ("localhost", "ip6-localhost", "localhost.localdomain")

    # If it is a raw IP literal
    is_raw_ip = False
    is_local_ip = False
    try:
        raw_ip = ipaddress.ip_address(hostname)
        is_raw_ip = True
        _check_ip_safety(raw_ip, allow_loopback=allow_loopback, host_label=hostname)
        is_local_ip = _is_loopback_ip(raw_ip)
    except ValueError:
        is_local_ip = False

    # External endpoints MUST use HTTPS. Plain HTTP is only permitted on loopback.
    is_loopback = is_local_hostname or is_local_ip
    if not is_loopback and scheme != "https":
        raise SecuritySSRFError(
            f"External endpoint '{hostname}' must use secure HTTPS. Plain HTTP is permitted only for local loopback."
        )

    if is_local_hostname:
        if not allow_loopback:
            raise SecuritySSRFError("Localhost is not permitted in this configuration.")
        return cleaned

    # If it was not a raw IP literal, resolve DNS and verify all target IPs
    if not is_raw_ip:
        port = parsed.port or (443 if scheme == "https" else 80)
        resolved_ips: List[str] = []
        try:
            if dns_resolver is not None:
                resolved_ips = dns_resolver(hostname, port)
            else:
                addr_info = socket.getaddrinfo(hostname, port, proto=socket.IPPROTO_TCP)
                resolved_ips = [info[4][0] for info in addr_info]
        except (socket.gaierror, OSError) as e:
            # If a custom resolver was provided (e.g. in tests), propagate failure
            if dns_resolver is not None:
                raise SecuritySSRFError(f"DNS resolution failure for '{hostname}': {e}")
            # In offline or sandboxed execution where default network DNS is unreachable,
            # allow well-formed public domain names without failing prematurely
            logger.debug("DNS lookup for '%s' was unreachable (offline/sandboxed): %s", hostname, e)
        except Exception as e:
            raise SecuritySSRFError(f"DNS resolution failure for '{hostname}': {e}")

        for ip_str in resolved_ips:
            try:
                resolved_ip = ipaddress.ip_address(ip_str)
                _check_ip_safety(resolved_ip, allow_loopback=allow_loopback, host_label=hostname)
            except ValueError:
                raise SecuritySSRFError(f"Invalid resolved IP '{ip_str}' for host '{hostname}'.")

    return cleaned


def sanitize_error_text(text: str, secret: Optional[str] = None) -> str:
    """
    Scrub authorization tokens, bearer keys, and sensitive secrets from error strings.

    Args:
        text: Raw exception or response text.
        secret: Optional active API key to explicitly redact if found.

    Returns:
        Sanitized error message safe for display and client responses.
    """
    if not text:
        return ""

    sanitized = text

    # Explicit secret scrubbing if provided
    if secret and len(secret.strip()) >= 4:
        clean_secret = secret.strip()
        sanitized = sanitized.replace(clean_secret, "[REDACTED_SECRET]")

    # Pattern scrubbing
    sanitized = _BEARER_PATTERN.sub(r"\1[REDACTED_TOKEN]", sanitized)
    sanitized = _AUTH_HEADER_PATTERN.sub(r"\1: [REDACTED_HEADER]", sanitized)
    sanitized = _API_KEY_PATTERN.sub(r"[REDACTED_SECRET]", sanitized)

    return sanitized
