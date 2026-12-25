"""A renderer for tests: scripted check reports, and a real (tiny) MP4 made with ffmpeg so the
file checks run for real."""

import asyncio
import re
from pathlib import Path

from render.checks import SIZES
from render.renderer import CheckReport, OutputSettings


class FakeRenderer:
    name = "fake"

    def __init__(self, reports: list[CheckReport] | None = None, silent: bool = False) -> None:
        self.reports = list(reports or [])  # one per check, then every check passes
        self.silent = silent  # render a video with no voice, so the file checks fail
        self.checked: list[str] = []  # index.html of each project checked
        self.renders = 0

    async def check(self, project: Path) -> CheckReport:
        self.checked.append((project / "index.html").read_text())
        return self.reports.pop(0) if self.reports else CheckReport()

    async def render(self, project: Path, output: Path, settings: OutputSettings) -> None:
        self.renders += 1
        found = re.search(r'data-duration="([\d.]+)"', (project / "index.html").read_text())
        assert found, "index.html has no root duration"
        await make_video(output, float(found.group(1)), settings, silent=self.silent)


async def make_video(
    path: Path, duration: float, settings: OutputSettings, silent: bool = False
) -> None:
    """A test pattern with a tone: passes every file check unless `silent`."""
    width, height = SIZES[settings.resolution]
    tone = "anullsrc=r=48000:cl=mono" if silent else "sine=frequency=440:sample_rate=48000"
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate={settings.fps}",
        "-f", "lavfi", "-i", tone,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(path),
    )  # fmt: skip
    assert await process.wait() == 0, "ffmpeg couldn't make the test video"
