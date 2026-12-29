"""Stills of a written scene for the Render tab: a few frames, small enough to show in a strip."""

import asyncio
from pathlib import Path

from render.renderer import Renderer, RenderError
from render.writer import STILLS_AT, moments

LONGEST = 640  # px on the longer side: 640 wide for 16:9, 640 tall for 9:16


async def scene_stills(
    renderer: Renderer, project: Path, duration: float, folder: Path
) -> list[Path]:
    """JPEG stills of the one-scene project in `project`, at STILLS_AT shares of its length."""
    frames = await renderer.snapshot(project, moments(duration, STILLS_AT), folder / "frames")
    stills = []
    for number, frame in enumerate(frames):
        still = folder / f"still-{number}.jpg"
        await _shrink(frame, still)
        stills.append(still)
    return stills


async def _shrink(frame: Path, still: Path) -> None:
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-y", "-v", "error", "-i", str(frame),
        "-vf", f"scale='if(gt(iw,ih),{LONGEST},-2)':'if(gt(iw,ih),-2,{LONGEST})'",
        "-q:v", "4", str(still),
        stderr=asyncio.subprocess.PIPE,
    )  # fmt: skip
    _, err = await process.communicate()
    if process.returncode != 0:
        raise RenderError(f"ffmpeg couldn't make a still: {err.decode(errors='replace')[-300:]}")
