"""Web search: the `SearchProvider` interface and its SearXNG backend."""

from typing import Protocol

import httpx
from pydantic import BaseModel


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str = ""


class SearchProvider(Protocol):
    async def search(self, query: str, k: int) -> list[SearchResult]: ...


class SearxngSearch:
    """Searches through the local SearXNG (`make infra`), which asks several engines at once."""

    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self._client = client
        self._base_url = base_url.rstrip("/")

    async def search(self, query: str, k: int) -> list[SearchResult]:
        response = await self._client.get(
            f"{self._base_url}/search", params={"q": query, "format": "json"}
        )
        response.raise_for_status()
        results = response.json().get("results", [])
        return [
            SearchResult(title=r.get("title", ""), url=r["url"], snippet=r.get("content") or "")
            for r in results[:k]
            if r.get("url")
        ]
