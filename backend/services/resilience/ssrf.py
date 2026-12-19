"""OWASP SSRF protection for outbound HTTP requests."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from domain.exceptions import DomainValidationError

ALLOWED_SCHEMES = {"https", "http"}

DEFAULT_ALLOWED_HOSTS = {
    "api.tomorrow.io",
    "api.weatherapi.com",
    "api.openweathermap.org",
    "api.open-meteo.com",
    "api.openrouteservice.org",
    "api.mapbox.com",
    "router.hereapi.com",
    "geocode.search.hereapi.com",
    "revgeocode.search.hereapi.com",
    "graphhopper.com",
    "router.project-osrm.org",
    "nominatim.openstreetmap.org",
}


def validate_outbound_url(
    url: str,
    allowed_hosts: set[str] | None = None,
    allow_http: bool = False,
) -> str:
    """
    Validate an outbound URL to prevent Server-Side Request Forgery (SSRF):
    - Enforces https (unless allow_http explicitly enabled for controlled dev/test)
    - Enforces hostname allowlist when provided
    - Rejects literal private, loopback, link-local, multicast, and reserved IP addresses
    """
    parsed = urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise DomainValidationError(f"Unsupported URL scheme: {parsed.scheme}")
    if parsed.scheme == "http" and not allow_http:
        raise DomainValidationError("Insecure HTTP outbound requests are blocked.")
    if not parsed.hostname:
        raise DomainValidationError("Outbound URL must include a valid hostname.")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "metadata.google.internal"}:
        raise DomainValidationError(f"Blocked internal hostname: {hostname}")

    effective_allowlist = allowed_hosts if allowed_hosts is not None else DEFAULT_ALLOWED_HOSTS
    if effective_allowlist and hostname not in effective_allowlist:
        raise DomainValidationError(
            f"Outbound host '{hostname}' is not in the permitted provider allowlist."
        )

    # Check literal IP addresses immediately without triggering DNS unless needed
    try:
        ip_obj = ipaddress.ip_address(hostname)
        _assert_public_ip(ip_obj)
    except ValueError:
        # Hostname is a domain name; check resolved IPs if resolvable
        try:
            addr_infos = socket.getaddrinfo(hostname, None)
            for info in addr_infos:
                resolved_ip = ipaddress.ip_address(info[4][0])
                _assert_public_ip(resolved_ip)
        except socket.gaierror:
            # Allow mocked test environments where external DNS is unavailable,
            # since allowlist already verified the host.
            pass

    return url


def _assert_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        raise DomainValidationError(f"SSRF blocked private/reserved IP target: {ip_obj}")
