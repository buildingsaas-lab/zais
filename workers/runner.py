"""Runs one queued job from start to a stop: done, failed, cancelled or paused over budget."""

import logging
import uuid
from collections.abc import Awaitable, Callable

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.db.base import utc_now
from api.db.models import Job, JobKind, StopReason
from api.schemas.jobs import JobStateEvent
from api.status import Status
from workers import events
from workers.context import Cancelled, JobContext, NeedsReview, OverBudget, Pause, Services
from workers.jobs.analyze_topic import analyze_topic
from workers.jobs.render import render_video
from workers.jobs.voiceover import make_voiceover
from workers.jobs.write_scenes import write_scenes
from workers.jobs.write_script import write_script

log = logging.getLogger(__name__)

Handler = Callable[[JobContext], Awaitable[None]]

HANDLERS: dict[JobKind, Handler] = {
    JobKind.ANALYZE_TOPIC: analyze_topic,
    JobKind.WRITE_SCRIPT: write_script,
    JobKind.VOICEOVER: make_voiceover,
    JobKind.WRITE_SCENES: write_scenes,
    JobKind.RENDER: render_video,
}

# A job is picked up while queued, or again after a worker stopped mid-run.
RUNNABLE = {Status.NOT_STARTED, Status.RUNNING}
# Media work needs the memory a loaded LLM holds: one local model at a time (CLAUDE.md). Writing
# scenes runs browsers for HyperFrames' checks and stills.
MEDIA_KINDS = {JobKind.VOICEOVER, JobKind.WRITE_SCENES, JobKind.RENDER}


async def run_job(
    job_id: uuid.UUID,
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    pause: Pause,
    services: Services,
) -> None:
    async with sessionmaker() as session:
        job = await session.get(Job, job_id)
        if job is None or job.status not in RUNNABLE:
            return  # deleted, or cancelled while it waited in the queue

        is_resume = job.started_at is not None
        job.status = Status.RUNNING
        job.started_at = job.started_at or utc_now()
        await session.commit()
        await _send_state(redis, job, "Resumed" if is_resume else "Started")

        try:
            if job.kind in MEDIA_KINDS:
                await services.models.unload()
            await HANDLERS[job.kind](JobContext(job, session, redis, pause, services))
        except Cancelled:
            await _stop(session, redis, job, Status.FAILED, StopReason.CANCELLED, "Cancelled")
        except NeedsReview:
            await _stop(
                session, redis, job, Status.NEEDS_YOU, StopReason.REVIEW, "Waiting for your review"
            )
        except OverBudget:
            spent = f"Spent ${job.cost_usd:.2f} of the ${job.budget_usd:.2f} budget"
            await _stop(session, redis, job, Status.NEEDS_YOU, StopReason.OVER_BUDGET, spent)
        except Exception as error:
            log.exception("Job %s failed", job.id)
            await session.rollback()
            await session.refresh(job)  # rollback expired it
            job.error = str(error) or type(error).__name__
            await _stop(session, redis, job, Status.FAILED, StopReason.ERROR, job.error)
        else:
            await _stop(session, redis, job, Status.DONE, StopReason.DONE, "Finished")


async def _stop(
    session: AsyncSession,
    redis: Redis,
    job: Job,
    status: Status,
    reason: StopReason,
    message: str,
) -> None:
    job.status = status
    job.stop_reason = reason
    if status != Status.NEEDS_YOU:  # a paused job isn't finished
        job.finished_at = utc_now()
    await session.commit()
    await _send_state(redis, job, message)


async def _send_state(redis: Redis, job: Job, message: str) -> None:
    event = JobStateEvent(status=job.status, stop_reason=job.stop_reason, message=message)
    await events.publish(redis, job.id, event)
