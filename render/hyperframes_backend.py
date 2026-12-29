"""HyperFrames backend: runs the pinned CLI (`npx hyperframes@<version>`) on a composition.

Telemetry and update checks are off, so nothing about a video leaves the machine.
"""

import asyncio
import json
import os
from pathlib import Path
from typing import Any

from render.renderer import CheckReport, Finding, OutputSettings, RenderError

VERSION = "0.10.68"
QUALITY = {"draft": "draft", "standard": "looks", "high": "delivery"}
# The CLI's presets, by resolution and orientation.
PRESETS = {
    ("1080p", "landscape"): "landscape",
    ("4k", "landscape"): "landscape-4k",
    ("1080p", "portrait"): "portrait",
    ("4k", "portrait"): "portrait-4k",
}
QUIET = {"HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1"}
# The check's report sections that hold findings.
SECTIONS = ("lint", "runtime", "layout", "contrast", "craft", "audio", "motion")


class HyperFramesRenderer:
    name = "hyperframes"

    def __init__(self, version: str = VERSION) -> None:
        self.version = version

    async def check(self, project: Path) -> CheckReport:
        code, out, err = await self._run(project, "check", "--json")
        try:
            report = json.loads(out)
        except json.JSONDecodeError as error:
            raise RenderError(
                f"hyperframes check gave no report (exit {code}): {err[-500:]}"
            ) from error
        return parse_check(report)

    async def render(self, project: Path, output: Path, settings: OutputSettings) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        code, out, err = await self._run(
            project,
            "render",
            "--json",
            "--quality",
            QUALITY[settings.quality],
            "--fps",
            str(settings.fps),
            "--resolution",
            PRESETS[settings.resolution, settings.orientation],
            "--output",
            str(output.resolve()),  # the CLI runs in the project folder
        )
        if code != 0 or not output.exists():
            raise RenderError(f"hyperframes render failed (exit {code}): {(out or err)[-800:]}")

    async def snapshot(self, project: Path, times: list[float], folder: Path) -> list[Path]:
        at = ",".join(f"{time:.2f}" for time in times)
        code, out, err = await self._run(
            project, "snapshot", "--at", at, "--no-end", "-o", str(folder.resolve())
        )
        frames = sorted(folder.glob("frame-*.png"))
        if code != 0 or len(frames) != len(times):
            raise RenderError(f"hyperframes snapshot failed (exit {code}): {(err or out)[-500:]}")
        return frames

    async def _run(self, project: Path, *args: str) -> tuple[int, str, str]:
        process = await asyncio.create_subprocess_exec(
            "npx",
            "--yes",
            f"hyperframes@{self.version}",
            *args,
            cwd=project,
            env={**os.environ, **QUIET},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await process.communicate()
        except asyncio.CancelledError:
            process.kill()  # a cancelled job stops its render too
            await process.wait()
            raise
        return process.returncode or 0, out.decode(errors="replace"), err.decode(errors="replace")


def parse_check(report: dict[str, Any]) -> CheckReport:
    findings = []
    for section in SECTIONS:
        for item in (report.get(section) or {}).get("findings", []):
            severity = item.get("severity")
            if severity not in ("error", "warning"):
                continue
            source = str(item.get("sourceFile") or "")
            scene = Path(source).stem if source.startswith("compositions/") else None
            findings.append(
                Finding(
                    severity=severity,
                    code=str(item.get("code", section)),
                    message=str(item.get("message", "")),
                    scene=scene,
                )
            )
    return CheckReport(findings=findings)
