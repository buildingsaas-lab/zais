from collections.abc import AsyncIterator

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.db.models import EMBEDDING_SIZE, SourceChunk, Topic, TopicSource
from research.fetch import Page
from research.store import SourceStore
from research.tests.fakes import WordEmbeddings

pytestmark = [pytest.mark.db, pytest.mark.anyio]

PAGE = Page(
    url="https://www.example.com/guide/?utm_source=x",
    title="Guide",
    # Three paragraphs, three chunks: the filler is too long to share a chunk.
    text="Checkpoints save graph state.\n\n" + "filler " * 213 + "\n\nInterrupts pause a graph.",
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def store(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[SourceStore]:
    yield SourceStore(sessionmaker, WordEmbeddings(EMBEDDING_SIZE))


async def count(sessionmaker: async_sessionmaker[AsyncSession], model: type) -> int:
    async with sessionmaker() as session:
        return await session.scalar(select(func.count()).select_from(model)) or 0


async def test_a_page_is_saved_once_by_its_normalised_url(
    store: SourceStore, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    first = await store.save("web", PAGE)
    again = await store.save("web", PAGE.model_copy(update={"url": "https://example.com/guide"}))

    assert first == again
    assert first.url == "https://example.com/guide"
    assert await store.get("http://EXAMPLE.com/guide/") is None  # http is another page
    assert await store.get("https://example.com/guide?utm_medium=y") == first
    assert await count(sessionmaker, SourceChunk) == 3


async def test_passages_come_back_closest_in_meaning_first(store: SourceStore) -> None:
    source = await store.save("docs", PAGE)

    passages = await store.passages([source.id], "how do interrupts pause a graph", k=1)

    assert passages[0].text == "Interrupts pause a graph."


async def test_linking_a_source_to_a_topic_twice_keeps_one_link(
    store: SourceStore, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    async with sessionmaker() as session:
        topic = Topic(title="LangGraph", target_minutes=25)
        session.add(topic)
        await session.commit()
    source = await store.save("web", PAGE)

    await store.link(str(topic.id), source.id)
    await store.link(str(topic.id), source.id)

    assert await count(sessionmaker, TopicSource) == 1
