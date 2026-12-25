"""The render critic's checks on a finished MP4, with ffprobe and ffmpeg. No vision model yet:
these catch the failures a person would see at once (wrong length, black frames, missing voice,
an empty first frame)."""

import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path

LENGTH_TOLERANCE = 0.2  # seconds
BLACK = "blackdetect=d=0.5:pix_th=0.08"  # true black, not the theme's charcoal
SILENCE = "silencedetect=n=-50dB:d=3"  # longer than any gap between scenes
FRAME_0_RANGE = 24  # luma spread below this means frame 0 is one flat colour
SIZES = {"1080p": (1920, 1080), "4k": (3840, 2160)}


@dataclass(frozen=True)
class Problem:
    title: str
    detail: str


async def check_video(path: Path, duration: float, resolution: str, fps: int) -> list[Problem]:
    problems = await _streams(path, duration, resolution, fps)
    if problems:
        return problems  # the rest only makes sense on a file with both streams
    log = await _ffmpeg(path, "-af", SILENCE, "-vf", BLACK)
    for start, length in re.findall(
        r"black_start:([\d.]+) black_end:[\d.]+ black_duration:([\d.]+)", log
    ):
        problems.append(
            Problem("Black frames", f"{float(length):.1f} s of black from {float(start):.1f} s.")
        )
    for start, length in re.findall(
        r"silence_start: ([\d.]+)[\s\S]*?silence_duration: ([\d.]+)", log
    ):
        problems.append(
            Problem("Voice missing", f"{float(length):.1f} s of silence from {float(start):.1f} s.")
        )
    spread = await _frame_0_spread(path)
    if spread < FRAME_0_RANGE:
        problems.append(
            Problem("Frame 0 is empty", "The first frame is one flat colour; it is the thumbnail.")
        )
    return problems


async def _streams(path: Path, duration: float, resolution: str, fps: int) -> list[Problem]:
    out = await _run(
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,width,height,avg_frame_rate",
        "-of",
        "json",
        str(path),
    )
    info = json.loads(out or "{}")
    streams = {s.get("codec_type"): s for s in info.get("streams", [])}
    problems = []
    if "video" not in streams or "audio" not in streams:
        missing = [kind for kind in ("video", "audio") if kind not in streams]
        return [Problem("Stream missing", f"The file has no {' or '.join(missing)}.")]
    length = float(info.get("format", {}).get("duration", 0))
    if abs(length - duration) > LENGTH_TOLERANCE:
        problems.append(Problem("Wrong length", f"{length:.2f} s, expected {duration:.2f} s."))
    video = streams["video"]
    if (video.get("width"), video.get("height")) != SIZES[resolution]:
        problems.append(
            Problem(
                "Wrong size", f"{video.get('width')}×{video.get('height')}, expected {resolution}."
            )
        )
    rate = video.get("avg_frame_rate", "0/1")
    numerator, _, denominator = rate.partition("/")
    if denominator and abs(int(numerator) / int(denominator) - fps) > 0.5:
        problems.append(Problem("Wrong frame rate", f"{rate} fps, expected {fps}."))
    return problems


async def _frame_0_spread(path: Path) -> int:
    log = await _ffmpeg(path, "-frames:v", "1", "-vf", "signalstats,metadata=print")
    low = re.search(r"lavfi\.signalstats\.YMIN=(\d+)", log)
    high = re.search(r"lavfi\.signalstats\.YMAX=(\d+)", log)
    return int(high.group(1)) - int(low.group(1)) if low and high else 0


async def _ffmpeg(path: Path, *args: str) -> str:
    """Run ffmpeg over the file without writing anything; its log is the answer."""
    return await _run(
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(path), *args, "-f", "null", "-", log=True
    )


async def _run(*command: str, log: bool = False) -> str:
    process = await asyncio.create_subprocess_exec(
        *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await process.communicate()
    return (err if log else out).decode(errors="replace")
