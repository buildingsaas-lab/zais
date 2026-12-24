"""Stand-ins for the research tools: no network, no LLM (CLAUDE.md: test with fakes)."""

import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass, field

from langchain_core.embeddings import Embeddings

from graph.schemas import SourceKind
from research.fetch import Page
from research.search import SearchResult
from research.store import Passage, SourceStore, StoredSource


@dataclass
class FakeResearch:
    """`sources[kind]` made-up sources per kind (default 2), with ids like `web-1`. Given a
    `store`, the sources are saved there instead: real ids, real passage search."""

    sources: dict[str, int] = field(default_factory=dict)
    store: SourceStore | None = None
    text: str = ""  # every made-up passage's text; default "What <id> says."
    gathered: list[tuple[str, str]] = field(default_factory=list)  # (kind, query)

    async def gather(
        self, topic_id: str, kind: SourceKind, query: str, k: int
    ) -> list[StoredSource]:
        self.gathered.append((kind, query))
        count = min(k, self.sources.get(kind, 2))
        pages = [
            Page(url=f"https://{kind}.test/{n}", title=f"{kind} source {n}", text=f"{kind} {n}")
            for n in range(1, count + 1)
        ]
        if self.store is None:
            return [
                StoredSource(id=f"{kind}-{n}", title=page.title, url=page.url)
                for n, page in enumerate(pages, start=1)
            ]
        found = [
            await self.store.get(page.url) or await self.store.save(kind, page) for page in pages
        ]
        for source in found:
            await self.store.link(topic_id, source.id)
        return found

    async def passages(self, source_ids: Sequence[str], query: str, k: int) -> list[Passage]:
        if self.store is not None:
            return await self.store.passages(source_ids, query, k)
        return [Passage(source_id=i, text=self.text or f"What {i} says.") for i in source_ids][:k]


@dataclass
class FakeSearch:
    results: list[SearchResult]

    async def search(self, query: str, k: int) -> list[SearchResult]:
        return self.results[:k]


class WordEmbeddings(Embeddings):
    """Bag-of-words vectors: texts that share words are close. Enough to test passage search."""

    def __init__(self, size: int) -> None:
        self.size = size

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * self.size
        for word in text.lower().split():
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % self.size] += 1
        length = math.sqrt(sum(x * x for x in vector)) or 1
        return [x / length for x in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]
