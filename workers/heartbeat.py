"""Worker heartbeats: each worker says it is alive every few seconds, so the app can tell
"queued, a worker will pick it up" from "queued, but no worker is running".

Heartbeats live in one Redis sorted set: member = worker name, score = time of its last beat.
"""

import asyncio
import logging
import time

from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

HEARTBEATS_KEY = "workers:heartbeats"
BEAT_SECONDS = 10
# A worker that hasn't beaten for this long counts as gone.
STALE_SECONDS = 30

log = logging.getLogger("workers")


async def beat(redis: Redis, name: str, now: float | None = None) -> None:
    now = time.time() if now is None else now
    await redis.zadd(HEARTBEATS_KEY, {name: now})
    await redis.zremrangebyscore(HEARTBEATS_KEY, "-inf", now - STALE_SECONDS)


async def live_workers(redis: Redis, now: float | None = None) -> int:
    """How many workers have beaten recently."""
    now = time.time() if now is None else now
    return int(await redis.zcount(HEARTBEATS_KEY, now - STALE_SECONDS, "+inf"))


async def keep_beating(redis: Redis, name: str) -> None:
    """Beat until cancelled, carrying on through Redis hiccups. Runs beside the job loop, so a
    long job doesn't make the worker look gone."""
    while True:
        try:
            await beat(redis, name)
        except (RedisConnectionError, RedisTimeoutError):
            log.warning("Couldn't send a heartbeat; trying again in %s s", BEAT_SECONDS)
        await asyncio.sleep(BEAT_SECONDS)


async def stop_beating(redis: Redis, name: str) -> None:
    """A worker shutting down cleanly says so straight away."""
    await redis.zrem(HEARTBEATS_KEY, name)
