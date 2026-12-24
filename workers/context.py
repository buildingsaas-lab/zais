"""What a job handler gets: a way to send events, wait, and record each finished step."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from langgraph.checkpoint.base import BaseCheckpointSaver
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.base import utc_now
from api.db.models import Job
from api.schemas.jobs import JobEvent, ProgressEvent, UsageEvent
from graph.llm import Models
from research.researcher import Research
from workers import events
from workers.budget import Usage

Pause = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class Services:
    """Long-lived things the worker sets up once and hands to every job."""

    checkpointer: BaseCheckpointSaver[str]
    models: Models
    research: Research


class Cancelled(Exception):
    """Someone asked the job to stop."""


class OverBudget(Exception):
    """The job spent more than its budget; it pauses until someone raises the budget."""


class NeedsReview(Exception):
    """The job's work waits for a person's review; their answer queues it again."""


class JobContext:
    def __init__(
        self,
        job: Job,
        session: AsyncSession,
        redis: Redis,
        pause: Pause,
        services: Services,
    ) -> None:
        self.job = job
        self.session = session
        self.services = services
        self._redis = redis
        self._pause = pause

    async def send(self, *job_events: JobEvent) -> None:
        """Publish events, stamped with the time they are sent."""
        for event in job_events:
            stamped = event.model_copy(update={"at": utc_now()})
            await events.publish(self._redis, self.job.id, stamped)

    async def wait(self, seconds: float) -> None:
        await self._pause(seconds)

    def remaining(self, steps: Sequence[str]) -> list[str]:
        """The steps still to run: all, or those after the last step a paused job finished."""
        if self.job.step is None:
            return list(steps)
        return list(steps[steps.index(self.job.step) + 1 :])

    async def checkpoint(self, step: str, progress: float, usage: Usage | None = None) -> None:
        """Record a finished step and what it spent, then stop if cancelled or over budget."""
        job = self.job
        await self.session.refresh(job, ["cancel_requested"])
        job.step = step
        job.progress = progress
        if usage:
            job.input_tokens += usage.input_tokens
            job.output_tokens += usage.output_tokens
            job.cost_usd += usage.cost_usd
        await self.session.commit()

        await self.send(ProgressEvent(value=progress))
        if usage:
            await self.send(
                UsageEvent(
                    input_tokens=job.input_tokens,
                    output_tokens=job.output_tokens,
                    cost_usd=job.cost_usd,
                    budget_usd=job.budget_usd,
                )
            )
        if job.cancel_requested:
            raise Cancelled
        if job.cost_usd > job.budget_usd:
            raise OverBudget
