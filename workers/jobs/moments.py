"""Scripted runs for the dummy jobs: what happens at each moment, and what it costs."""

from dataclasses import dataclass, field

from api.schemas.jobs import JobEvent, LogEvent
from api.status import Status
from workers.budget import Usage
from workers.context import JobContext


@dataclass(frozen=True)
class Moment:
    step: str
    wait: float  # seconds after the previous moment
    title: str
    progress: float
    events: list[JobEvent] = field(default_factory=list)
    usage: Usage | None = None
    detail: str | None = None
    status: Status | None = None  # shown as the log line's dot


def demo_usage(input_tokens: int, output_tokens: int) -> Usage:
    return Usage(model="demo-cloud", input_tokens=input_tokens, output_tokens=output_tokens)


async def play(ctx: JobContext, moments: list[Moment]) -> None:
    """Send each moment's events in order, resuming after the last finished step."""
    remaining = ctx.remaining([moment.step for moment in moments])
    for moment in moments:
        if moment.step not in remaining:
            continue
        await ctx.wait(moment.wait)
        await ctx.send(
            LogEvent(title=moment.title, detail=moment.detail, status=moment.status), *moment.events
        )
        await ctx.checkpoint(moment.step, moment.progress, moment.usage)
