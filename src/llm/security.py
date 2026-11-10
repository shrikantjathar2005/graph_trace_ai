"""
Security and SSRF protection for custom LLM provider base URLs (Milestone 3.3).

Validates user-provided URLs to prevent Server-Side Request Forgery (SSRF),
access to internal cloud metadata services, and unauthorized internal network probing.
"""

import ipaddress
import socket
from urllib.parse import urlparse

from src.llm.exceptions import SecuritySSRFError

# Cloud metadata services and link-local addresses to block strictly
_DISALLOWED_HOSTS = {
    "169.254.169.254",
    "metadata.google.internal",
    "metadata.internal",
    "100.100.100.200",
}

_ALLOWED_SCHEMES = {"http", "https"}


def validate_base_url(url_str: str, allow_loopback: bool = True) -> str:
    """
    Validate that a user-supplied base URL is safe for outbound requests.

    Args:
        url_str: The custom base URL to validate.
        allow_loopback: Whether to permit 127.0.0.1 / localhost (default True for local dev).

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

    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        raise SecuritySSRFError(f"Disallowed URL scheme '{parsed.scheme}'. Must be 'http' or 'https'.")

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise SecuritySSRFError("Base URL must include a valid host.")

    if hostname in _DISALLOWED_HOSTS:
        raise SecuritySSRFError(f"Access to cloud metadata service '{hostname}' is strictly forbidden.")

    # Check IP addresses directly
    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_loopback:
            if not allow_loopback:
                raise SecuritySSRFError("Loopback addresses are not permitted in this configuration.")
            return cleaned
        if ip.is_link_local:
            raise SecuritySSRFError(f"Link-local address '{hostname}' is forbidden.")
        if ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            raise SecuritySSRFError(f"Special IP address '{hostname}' is forbidden.")
        if ip.is_private:
            raise SecuritySSRFError(
                f"Private network address '{hostname}' is forbidden to protect internal infrastructure."
            )
    except ValueError:
        # Not a raw IP literal; check hostname keywords
        if hostname in ("localhost", "ip6-localhost", "localhost.localdomain"):
            if not allow_loopback:
                raise SecuritySSRFError("Localhost is not permitted in this configuration.")
            return cleaned

        if hostname.endswith(".internal") or hostname.endswith(".local"):
            raise SecuritySSRFError(f"Internal domain name '{hostname}' is forbidden.")

    return cleaned
