import uuid
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis

from workers import events, queue

pytestmark = [pytest.mark.redis, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def redis(redis_url: str) -> AsyncIterator[Redis]:
    client = queue.connect_redis(redis_url)
    await queue.ensure_group(client)
    yield client
    await client.aclose()


async def test_jobs_are_claimed_in_order_and_once(redis: Redis) -> None:
    first, second = uuid.uuid4(), uuid.uuid4()
    await queue.enqueue(redis, first)
    await queue.enqueue(redis, second)

    claimed = [await queue.claim(redis, "a", block_ms=10) for _ in range(3)]

    assert [job.job_id if job else None for job in claimed] == [first, second, None]


async def test_a_job_left_unfinished_by_a_stopped_worker_is_reclaimed(redis: Redis) -> None:
    job_id = uuid.uuid4()
    await queue.enqueue(redis, job_id)
    await queue.claim(redis, "stopped-worker", block_ms=10)  # claimed, never acked

    reclaimed = await queue.reclaim(redis, "new-worker")

    assert [job.job_id for job in reclaimed] == [job_id]


async def test_an_acked_job_leaves_the_queue(redis: Redis) -> None:
    await queue.enqueue(redis, uuid.uuid4())
    claimed = await queue.claim(redis, "a", block_ms=10)
    assert claimed is not None

    await queue.ack(redis, claimed)

    assert await queue.reclaim(redis, "b") == []
    assert await redis.xlen(queue.QUEUE_KEY) == 0


async def test_ensure_group_can_run_twice(redis: Redis) -> None:
    await queue.ensure_group(redis)


def test_redis_waits_longer_than_any_blocking_read() -> None:
    # redis-py times out socket reads after 5 s by default, which cut blocking reads short.
    client = queue.connect_redis("redis://localhost:6379/15")
    timeout = client.connection_pool.connection_kwargs["socket_timeout"]

    assert timeout > queue.CLAIM_BLOCK_MS / 1000
    assert timeout > events.FOLLOW_BLOCK_MS / 1000
