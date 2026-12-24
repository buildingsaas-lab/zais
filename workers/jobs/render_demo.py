"""Dummy render: the critic loop fails once, fixes the frame and passes on try 2.

M8 replaces it with the real HyperFrames render and vision critic; the events stay the same.
"""

from api.schemas.jobs import RenderAttemptEvent
from api.status import Status
from workers.context import JobContext
from workers.jobs.moments import Moment, demo_usage, play

MAX_ATTEMPTS = 3


def moments(scene: int) -> list[Moment]:
    def attempt(number: int) -> RenderAttemptEvent:
        return RenderAttemptEvent(scene_position=scene, attempt=number, max_attempts=MAX_ATTEMPTS)

    return [
        Moment(
            "voice",
            1,
            "Voice synced",
            0.1,
            detail="All word timestamps from Kokoro, 0 gaps.",
            status=Status.DONE,
        ),
        Moment("render_1", 1, "Try 1 rendering", 0.3, [attempt(1)], status=Status.RUNNING),
        Moment(
            "critic_1",
            5,
            "Try 1 failed: code too small",
            0.5,
            detail="Frame 02:51, code reads at 14px on a 1080p frame. Raised to 18px.",
            usage=demo_usage(6_000, 400),
            status=Status.NEEDS_YOU,
        ),
        Moment(
            "render_2",
            1,
            "Try 2 rendering",
            0.6,
            [attempt(2)],
            detail="Composition hash changed, cached scenes reused.",
            status=Status.RUNNING,
        ),
        Moment(
            "critic_2",
            5,
            "Try 2 passed",
            1,
            detail="Sampled 24 frames; text readable, nothing cut off.",
            usage=demo_usage(6_000, 300),
            status=Status.DONE,
        ),
    ]


async def render_demo(ctx: JobContext) -> None:
    await play(ctx, moments(int(ctx.job.params.get("scene_position", 1))))
