"""Fetch a web page and keep its readable text (trafilatura drops menus, ads and footers)."""

import asyncio
import ipaddress
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
import trafilatura
from pydantic import BaseModel

MAX_BYTES = 4_000_000  # bigger pages are skipped
MAX_TEXT_CHARS = 40_000  # what is kept of a page's text
READABLE_TYPES = ("text/html", "text/plain", "application/xhtml+xml")
TRACKING_PARAMS = ("utm_", "ref", "fbclid", "gclid")
USER_AGENT = "Mozilla/5.0 (compatible; ZaisResearch/0.1)"
TIMEOUT_SECONDS = 15


class Page(BaseModel):
    """A readable document: a web page, a repository README or a paper abstract."""

    url: str
    title: str
    text: str


def normalise_url(url: str) -> str:
    """One spelling per page, so a page found twice is stored once."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    if parts.port and parts.port not in (80, 443):
        host = f"{host}:{parts.port}"
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query)
        if not key.lower().startswith(TRACKING_PARAMS)
    ]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), host, path, urlencode(query), ""))


def is_public_web_url(url: str) -> bool:
    """Only http(s) pages on public hosts: never this machine or the local network."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or not host or host == "localhost":
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return not host.endswith((".local", ".internal", ".localhost"))
    return address.is_global


class BlockedURL(httpx.HTTPError):
    """A request (or a redirect) to this machine or the local network."""


async def _only_public_hosts(request: httpx.Request) -> None:
    if not is_public_web_url(str(request.url)):
        raise BlockedURL(f"Not a public web address: {request.url.host}")


def web_client() -> httpx.AsyncClient:
    """The client for reading the web: follows redirects, but never to a private address."""
    return httpx.AsyncClient(
        follow_redirects=True,
        timeout=TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT},
        event_hooks={"request": [_only_public_hosts]},
    )


async def fetch_page(client: httpx.AsyncClient, url: str) -> Page | None:
    """The page's title and main text, or None if it can't be read (blocked, too big, not text)."""
    if not is_public_web_url(url):
        return None
    try:
        async with client.stream("GET", url) as response:
            content_type = response.headers.get("content-type", "")
            if response.status_code != 200 or not content_type.startswith(READABLE_TYPES):
                return None
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    return None
            final_url = str(response.url)
    except httpx.HTTPError:
        return None
    html = body.decode(response.encoding or "utf-8", errors="replace")
    return await asyncio.to_thread(_readable, final_url, html)


def _readable(url: str, html: str) -> Page | None:
    document = trafilatura.bare_extraction(html, url=url, with_metadata=True)
    text = (getattr(document, "text", None) or "").strip()
    if not text:
        return None
    title = getattr(document, "title", None) or url
    return Page(url=url, title=title, text=text[:MAX_TEXT_CHARS])
