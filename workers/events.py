"""Each job's events: one Redis Stream per job, appended by whoever changes the job.

The stream ids double as SSE ids, so a browser that reconnects carries on from the last event it
saw. A finished job's stream is kept for a week.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import cast

from redis.asyncio import Redis

from api.schemas.jobs import JobEvent, JobEventRecord, JobStateEvent, job_event_adapter
from api.status import Status
from workers.queue import StreamEntry, StreamRead

KEEP_AFTER_FINISH = timedelta(days=7)
MAX_EVENTS = 5000
FOLLOW_BLOCK_MS = 15_000
FINAL_STATUSES = {Status.DONE, Status.FAILED}


def events_key(job_id: uuid.UUID) -> str:
    return f"jobs:{job_id}:events"


def is_final(event: JobEvent) -> bool:
    """The last event a job sends: it is done or failed."""
    return isinstance(event, JobStateEvent) and event.status in FINAL_STATUSES


def _record(entry: StreamEntry) -> JobEventRecord:
    entry_id, fields = entry
    return JobEventRecord(id=entry_id, event=job_event_adapter.validate_json(fields["event"]))


async def publish(redis: Redis, job_id: uuid.UUID, event: JobEvent) -> str:
    key = events_key(job_id)
    entry_id = cast(
        str,
        await redis.xadd(
            key, {"event": event.model_dump_json()}, maxlen=MAX_EVENTS, approximate=True
        ),
    )
    if is_final(event):
        await redis.expire(key, KEEP_AFTER_FINISH)
    return entry_id


async def history(redis: Redis, job_id: uuid.UUID) -> list[JobEventRecord]:
    """Every event the job has sent so far, oldest first."""
    entries = cast(list[StreamEntry], await redis.xrange(events_key(job_id)))
    return [_record(entry) for entry in entries]


async def follow(
    redis: Redis, job_id: uuid.UUID, after: str = "0-0", block_ms: int = FOLLOW_BLOCK_MS
) -> AsyncIterator[JobEventRecord]:
    """Events after `after`, as they arrive; stops after the final one."""
    key = events_key(job_id)
    last_id = after
    while True:
        response = cast(StreamRead, await redis.xread({key: last_id}, block=block_ms))
        for _stream, entries in response:
            for entry in entries:
                record = _record(entry)
                last_id = record.id
                yield record
                if is_final(record.event):
                    return
