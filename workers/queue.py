"""The job queue: one Redis Stream, read by workers as a consumer group.

A worker claims an entry, runs the job, then acks it. An entry a stopped worker never acked stays
pending, and the next worker to start takes it over (`reclaim`), so a crash doesn't lose a job.
Run one worker per machine: CLAUDE.md assumes one local model at a time.
"""

import uuid
from dataclasses import dataclass
from typing import cast

from redis.asyncio import Redis
from redis.exceptions import ResponseError

QUEUE_KEY = "jobs:queue"
GROUP = "workers"
CLAIM_BLOCK_MS = 5_000
# Blocking reads (claim here, `events.follow`) wait on the socket, so it must wait longer.
SOCKET_TIMEOUT_SECONDS = 30

# redis-py types its replies loosely. With decode_responses=True (RESP2) these are the shapes.
StreamEntry = tuple[str, dict[str, str]]
StreamRead = list[tuple[str, list[StreamEntry]]]
AutoClaim = tuple[str, list[StreamEntry], list[str]]


@dataclass(frozen=True)
class QueuedJob:
    entry_id: str
    job_id: uuid.UUID


def connect_redis(url: str) -> Redis:
    return Redis.from_url(url, decode_responses=True, socket_timeout=SOCKET_TIMEOUT_SECONDS)


def _queued(entry: StreamEntry) -> QueuedJob:
    entry_id, fields = entry
    return QueuedJob(entry_id=entry_id, job_id=uuid.UUID(fields["job_id"]))


async def ensure_group(redis: Redis) -> None:
    """Create the queue and its consumer group, once."""
    try:
        await redis.xgroup_create(QUEUE_KEY, GROUP, id="0", mkstream=True)
    except ResponseError as error:
        if "BUSYGROUP" not in str(error):
            raise


async def enqueue(redis: Redis, job_id: uuid.UUID) -> None:
    await redis.xadd(QUEUE_KEY, {"job_id": str(job_id)})


async def claim(redis: Redis, worker: str, block_ms: int = CLAIM_BLOCK_MS) -> QueuedJob | None:
    """The next queued job, waiting up to `block_ms`; None if nothing arrived."""
    response = cast(
        StreamRead,
        await redis.xreadgroup(GROUP, worker, {QUEUE_KEY: ">"}, count=1, block=block_ms),
    )
    if not response:
        return None
    _stream, entries = response[0]
    return _queued(entries[0])


async def reclaim(redis: Redis, worker: str) -> list[QueuedJob]:
    """Take over every job a stopped worker claimed but never finished."""
    _next, entries, _deleted = cast(
        AutoClaim,
        await redis.xautoclaim(QUEUE_KEY, GROUP, worker, min_idle_time=0, count=100),
    )
    return [_queued(entry) for entry in entries]


async def ack(redis: Redis, queued: QueuedJob) -> None:
    """The job is finished with (done, failed or paused): drop it from the queue."""
    await redis.xack(QUEUE_KEY, GROUP, queued.entry_id)
    await redis.xdel(QUEUE_KEY, queued.entry_id)
