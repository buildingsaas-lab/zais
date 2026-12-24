"""Starting, cancelling and resuming jobs. The work itself happens in `workers/`."""

import uuid
from typing import Any

from fastapi import HTTPException, status
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.base import utc_now
from api.db.models import Job, JobKind, StopReason
from api.schemas.jobs import JobDetail, JobStateEvent, JobSummary, UsageEvent
from api.status import Status
from workers import events, queue


async def start_job(
    session: AsyncSession,
    redis: Redis,
    kind: JobKind,
    budget_usd: float,
    topic_id: uuid.UUID | None = None,
    params: dict[str, Any] | None = None,
    video_id: uuid.UUID | None = None,
) -> Job:
    """Save the job, then queue it; the worker picks it up from there."""
    job = Job(
        kind=kind,
        topic_id=topic_id,
        video_id=video_id,
        budget_usd=budget_usd,
        params=params or {},
    )
    session.add(job)
    await session.commit()
    await events.publish(redis, job.id, JobStateEvent(status=job.status, message="Queued"))
    await queue.enqueue(redis, job.id)
    return job


async def get_job(session: AsyncSession, job_id: uuid.UUID) -> Job:
    job = await session.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


async def latest_job(session: AsyncSession, topic_id: uuid.UUID, kind: JobKind) -> Job | None:
    return await session.scalar(
        select(Job)
        .where(Job.topic_id == topic_id, Job.kind == kind)
        .order_by(Job.created_at.desc())
        .limit(1)
    )


async def latest_video_job(session: AsyncSession, video_id: uuid.UUID, kind: JobKind) -> Job | None:
    return await session.scalar(
        select(Job)
        .where(Job.video_id == video_id, Job.kind == kind)
        .order_by(Job.created_at.desc())
        .limit(1)
    )


def is_waiting_for_review(job: Job | None) -> bool:
    return job is not None and (job.status, job.stop_reason) == (
        Status.NEEDS_YOU,
        StopReason.REVIEW,
    )


def script_status(job: Job | None) -> Status:
    """The script stage follows its latest job: writing, waiting for review, approved."""
    if job is None:
        return Status.NOT_STARTED
    if job.status == Status.NOT_STARTED:
        return Status.RUNNING  # queued again after a review answer: still working
    return job.status


async def answer_review(
    session: AsyncSession, redis: Redis, job: Job, action: str, note: str, max_revisions: int
) -> None:
    """Queue a job waiting for review again, with the reviewer's answer for the graph."""
    if not is_waiting_for_review(job):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Nothing is waiting for review")
    if action == "revise" and job.params.get("revisions", 0) >= max_revisions:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"Changes were already requested {max_revisions} times: edit or approve",
        )
    job.params = {**job.params, "review": {"action": action, "note": note}}
    job.status = Status.NOT_STARTED
    job.stop_reason = None
    await session.commit()
    message = "Approved, finishing" if action == "approve" else "Changes requested, queued"
    await events.publish(redis, job.id, JobStateEvent(status=job.status, message=message))
    await queue.enqueue(redis, job.id)


async def job_detail(redis: Redis, job: Job) -> JobDetail:
    summary = JobSummary.model_validate(job)
    return JobDetail(**summary.model_dump(), events=await events.history(redis, job.id))


async def cancel_job(session: AsyncSession, redis: Redis, job: Job) -> None:
    """A running job stops at its next step; a queued or paused one stops now."""
    if job.status in events.FINAL_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Job has already finished")
    if job.status == Status.RUNNING:
        job.cancel_requested = True
        await session.commit()
        return
    job.status = Status.FAILED
    job.stop_reason = StopReason.CANCELLED
    job.finished_at = utc_now()
    await session.commit()
    event = JobStateEvent(status=job.status, stop_reason=job.stop_reason, message="Cancelled")
    await events.publish(redis, job.id, event)


async def resume_job(session: AsyncSession, redis: Redis, job: Job, budget_usd: float) -> None:
    """Queue a job that paused over budget again, with a higher budget."""
    if job.stop_reason != StopReason.OVER_BUDGET or job.status != Status.NEEDS_YOU:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Job isn't paused over budget")
    if budget_usd <= job.cost_usd:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Budget must be more than the ${job.cost_usd:.2f} already spent",
        )
    job.budget_usd = budget_usd
    job.status = Status.NOT_STARTED
    job.stop_reason = None
    await session.commit()
    await events.publish(
        redis,
        job.id,
        UsageEvent(
            input_tokens=job.input_tokens,
            output_tokens=job.output_tokens,
            cost_usd=job.cost_usd,
            budget_usd=job.budget_usd,
        ),
    )
    message = f"Budget raised to ${budget_usd:.2f}, queued again"
    await events.publish(redis, job.id, JobStateEvent(status=job.status, message=message))
    await queue.enqueue(redis, job.id)
