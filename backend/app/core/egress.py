"""Destination guard for private-mode HTTP clients.

Every client that can carry document text in private mode must come from `private_client`. The
host is checked again on each request, so an absolute URL passed to a client cannot leave the
allow-list either.
"""
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings


class EgressDenied(RuntimeError):
    """The destination is not an allow-listed inference host. Never retried."""


def _allowed_hosts() -> set[str]:
    return {str(host).strip("[]").lower() for host in get_settings().PRIVATE_ALLOWED_INFERENCE_HOSTS}


def check_destination(url: str) -> str:
    """Return the URL unchanged, or raise EgressDenied. Messages never repeat the URL."""
    try:
        parts = urlsplit(str(url))
        host = parts.hostname
        _ = parts.port  # raises ValueError when out of range
    except ValueError as exc:
        raise EgressDenied("The inference address is not a valid URL") from exc
    if parts.scheme not in {"http", "https"}:
        raise EgressDenied("The inference address must use http or https")
    if "@" in parts.netloc:
        raise EgressDenied("The inference address must not contain credentials")
    if not host or host.lower() not in _allowed_hosts():
        raise EgressDenied("The inference host is not in PRIVATE_ALLOWED_INFERENCE_HOSTS")
    return str(url)


async def _check_request(request: httpx.Request) -> None:
    check_destination(str(request.url))


def private_client(
    base_url: str, timeout: float | httpx.Timeout, *, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """An httpx client restricted to allow-listed hosts. `transport` exists for tests."""
    check_destination(base_url)
    return httpx.AsyncClient(
        base_url=base_url,
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,  # HTTP_PROXY and .netrc must not divert or decorate the request
        event_hooks={"request": [_check_request]},
        transport=transport,
    )
