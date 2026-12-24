"""What the graph's research nodes use: gather sources for a question, and find the passages
behind a claim. `LiveResearch` does it for real; tests pass a fake with the same methods."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import httpx

from graph.schemas import SourceKind
from research.fetch import Page, fetch_page
from research.github import find_repositories
from research.papers import find_papers
from research.search import SearchProvider, SearchResult
from research.store import Passage, SourceStore, StoredSource


class Research(Protocol):
    async def gather(
        self, topic_id: str, kind: SourceKind, query: str, k: int
    ) -> list[StoredSource]: ...

    async def passages(self, source_ids: Sequence[str], query: str, k: int) -> list[Passage]: ...


def _looks_like_docs(result: SearchResult) -> bool:
    url = result.url.lower()
    return "://docs." in url or "/docs" in url or "/reference" in url or "readthedocs" in url


@dataclass
class LiveResearch:
    client: httpx.AsyncClient
    search: SearchProvider
    store: SourceStore
    github_token: str = ""

    async def gather(
        self, topic_id: str, kind: SourceKind, query: str, k: int
    ) -> list[StoredSource]:
        """Up to `k` sources for the question, saved and added to the topic's research pack.
        Pages already in the store are reused, not fetched again."""
        if kind == "github":
            found = await self._save_all(
                kind, await find_repositories(self.client, query, k, self.github_token)
            )
        elif kind == "paper":
            found = await self._save_all(kind, await find_papers(self.client, query, k))
        else:
            found = await self._from_search(kind, query, k)
        for source in found:
            await self.store.link(topic_id, source.id)
        return found

    async def passages(self, source_ids: Sequence[str], query: str, k: int) -> list[Passage]:
        return await self.store.passages(source_ids, query, k)

    async def _from_search(self, kind: SourceKind, query: str, k: int) -> list[StoredSource]:
        if kind == "docs":
            results = await self.search.search(f"{query} documentation", 3 * k)
            results.sort(key=lambda result: not _looks_like_docs(result))
        else:
            results = await self.search.search(query, 3 * k)
        found: list[StoredSource] = []
        for result in results:
            if len(found) == k:
                break
            stored = await self.store.get(result.url)
            if stored is None:
                page = await fetch_page(self.client, result.url)
                stored = await self.store.save(kind, page) if page else None
            if stored and stored.id not in {s.id for s in found}:
                found.append(stored)
        return found

    async def _save_all(self, kind: SourceKind, pages: list[Page]) -> list[StoredSource]:
        return [
            await self.store.get(page.url) or await self.store.save(kind, page) for page in pages
        ]
