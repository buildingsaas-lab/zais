import time
from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient
from redis import Redis as SyncRedis
from redis.asyncio import Redis

from workers import heartbeat
from workers.queue import connect_redis

pytestmark = [pytest.mark.redis]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def redis(redis_url: str) -> AsyncIterator[Redis]:
    client = connect_redis(redis_url)
    yield client
    await client.aclose()


@pytest.mark.anyio
async def test_a_worker_counts_until_its_heartbeat_goes_stale(redis: Redis) -> None:
    await heartbeat.beat(redis, "worker-a", now=1_000)

    assert await heartbeat.live_workers(redis, now=1_000 + heartbeat.STALE_SECONDS - 1) == 1
    assert await heartbeat.live_workers(redis, now=1_000 + heartbeat.STALE_SECONDS + 1) == 0


@pytest.mark.anyio
async def test_a_worker_that_stops_is_gone_at_once(redis: Redis) -> None:
    await heartbeat.beat(redis, "worker-a", now=1_000)
    await heartbeat.beat(redis, "worker-b", now=1_000)

    await heartbeat.stop_beating(redis, "worker-a")

    assert await heartbeat.live_workers(redis, now=1_001) == 1


@pytest.mark.db
def test_the_api_reports_live_workers(client: TestClient, sync_redis: SyncRedis) -> None:
    assert client.get("/workers").json() == {"alive": 0}

    sync_redis.zadd(heartbeat.HEARTBEATS_KEY, {"worker-a": time.time()})

    assert client.get("/workers").json() == {"alive": 1}
