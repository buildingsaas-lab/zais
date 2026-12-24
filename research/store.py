"""The source store: each source saved once (by normalised URL) with its embedded chunks, linked
to the topics that use it, and searchable by meaning (pgvector)."""

import hashlib
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from langchain_core.embeddings import Embeddings
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.db.models import Source, SourceChunk, SourceKind, TopicSource
from research.chunks import chunk_text
from research.fetch import Page, normalise_url


@dataclass(frozen=True)
class StoredSource:
    id: str
    title: str
    url: str


@dataclass(frozen=True)
class Passage:
    """A chunk of a source's text, as quoted to the LLM."""

    source_id: str
    text: str


class SourceStore:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], embeddings: Embeddings):
        self._sessionmaker = sessionmaker
        self._embeddings = embeddings

    async def get(self, url: str) -> StoredSource | None:
        async with self._sessionmaker() as session:
            source = await session.scalar(select(Source).where(Source.url == normalise_url(url)))
        return _stored(source) if source else None

    async def save(self, kind: str, page: Page) -> StoredSource:
        """Embed and save a page; if another worker saved the same URL first, keep theirs."""
        texts = chunk_text(page.text)
        vectors = await self._embeddings.aembed_documents(texts)
        url = normalise_url(page.url)
        async with self._sessionmaker() as session:
            source_id = await session.scalar(
                insert(Source)
                .values(
                    url=url,
                    kind=SourceKind(kind),
                    title=page.title[:300],
                    content_hash=hashlib.sha256(page.text.encode()).hexdigest(),
                )
                .on_conflict_do_nothing(index_elements=["url"])
                .returning(Source.id)
            )
            if source_id is not None:
                session.add_all(
                    SourceChunk(source_id=source_id, position=i, text=text, embedding=vector)
                    for i, (text, vector) in enumerate(zip(texts, vectors, strict=True))
                )
            await session.commit()
        stored = await self.get(url)
        assert stored is not None
        return stored

    async def link(self, topic_id: str, source_id: str) -> None:
        """Put a source in the topic's research pack."""
        async with self._sessionmaker() as session:
            await session.execute(
                insert(TopicSource)
                .values(topic_id=uuid.UUID(topic_id), source_id=uuid.UUID(source_id))
                .on_conflict_do_nothing()
            )
            await session.commit()

    async def passages(self, source_ids: Sequence[str], query: str, k: int) -> list[Passage]:
        """The `k` chunks of these sources closest in meaning to `query`."""
        if not source_ids:
            return []
        vector = await self._embeddings.aembed_query(query)
        async with self._sessionmaker() as session:
            chunks = await session.scalars(
                select(SourceChunk)
                .where(SourceChunk.source_id.in_([uuid.UUID(i) for i in source_ids]))
                .order_by(SourceChunk.embedding.cosine_distance(vector))
                .limit(k)
            )
            return [Passage(source_id=str(c.source_id), text=c.text) for c in chunks]


def _stored(source: Source) -> StoredSource:
    return StoredSource(id=str(source.id), title=source.title, url=source.url)
