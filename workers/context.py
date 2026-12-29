"""What a job handler gets: a way to send events, wait, and record each finished step."""

import uuid
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from langgraph.checkpoint.base import BaseCheckpointSaver
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import get_settings
from api.db.base import utc_now
from api.db.models import Job, JobKind, VoiceProvider
from api.jobs import start_job
from api.schemas.jobs import JobEvent, ProgressEvent, UsageEvent
from api.storage import MediaStore
from graph.llm import Models
from render.renderer import Renderer
from render.writer import SceneWriter
from research.researcher import Research
from voice.transcribe import Transcriber
from voice.tts import TTSProvider
from workers import events
from workers.budget import Usage

Pause = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class Services:
    """Long-lived things the worker sets up once and hands to every job."""

    checkpointer: BaseCheckpointSaver[str]
    models: Models
    research: Research
    media: MediaStore
    # Voiceover: a speech engine per provider, and the transcriber that times every clip.
    voices: Mapping[VoiceProvider, TTSProvider]
    transcriber: Transcriber
    # Render: the backend, and the folder its projects and videos are written in.
    renderer: Renderer
    work_dir: Path
    # Who writes each scene's file, in the order they are tried (render/writer.py).
    scene_writers: Sequence[SceneWriter] = ()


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

    async def start_next(self, kind: JobKind) -> None:
        """Queue the job that follows this one, for the same topic and video."""
        budget = get_settings().job_budget_usd
        job = self.job
        await start_job(
            self.session, self._redis, kind, budget, topic_id=job.topic_id, video_id=job.video_id
        )

    async def start(self, kind: JobKind, video_id: uuid.UUID) -> None:
        """Queue a job for another video of this topic, such as a short this job made."""
        budget = get_settings().job_budget_usd
        await start_job(
            self.session, self._redis, kind, budget, topic_id=self.job.topic_id, video_id=video_id
        )

    async def cancel_requested(self) -> bool:
        """Has someone asked the job to stop? For long steps that can't wait for a checkpoint."""
        await self.session.refresh(self.job, ["cancel_requested"])
        return self.job.cancel_requested

    async def wait(self, seconds: float) -> None:
        await self._pause(seconds)

    def remaining(self, steps: Sequence[str]) -> list[str]:
        """The steps still to run: all, or those after the last step a paused job finished."""
        if self.job.step is None:
            return list(steps)
        return list(steps[steps.index(self.job.step) + 1 :])

    async def checkpoint(
        self, step: str, progress: float, usage: Usage | Sequence[Usage] | None = None
    ) -> None:
        """Record a finished step and what it spent (on one model or several), then stop if
        cancelled or over budget."""
        job = self.job
        await self.session.refresh(job, ["cancel_requested"])
        job.step = step
        job.progress = progress
        spent = [usage] if isinstance(usage, Usage) else list(usage or [])
        for each in spent:
            job.input_tokens += each.input_tokens
            job.output_tokens += each.output_tokens
            job.cost_usd += each.cost_usd
        await self.session.commit()

        await self.send(ProgressEvent(value=progress))
        if spent:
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
