"""A video of written scenes passes the real HyperFrames check: the title card, a scene Claude
Code wrote, and Zais's own frame (captions, wipes, logo) keep to its contract. Opt-in, as it runs
the CLI through npx: `uv run pytest -m hyperframes`."""

import asyncio
import math
import struct
import wave
from pathlib import Path

import pytest

from render.composition import compose, compose_scene
from render.frame import PORTRAIT
from render.hyperframes_backend import HyperFramesRenderer
from render.logo import VideoLogo
from render.stills import scene_stills
from render.tests.samples import video_scene, written_video_scene
from render.theme import BUILDING_SAAS

pytestmark = [pytest.mark.hyperframes, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def tone(path: Path, seconds: float) -> None:
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(24000)
        samples = (
            int(8000 * math.sin(n * 440 * 2 * math.pi / 24000)) for n in range(int(seconds * 24000))
        )
        out.writeframes(b"".join(struct.pack("<h", s) for s in samples))


async def test_written_scenes_pass_the_check(tmp_path: Path) -> None:
    scenes = [
        video_scene("s01", section="Intro", audio_key="clips/1.wav"),
        written_video_scene("s02", section="Detail", audio_key="clips/2.wav"),
    ]
    composition = compose(scenes, BUILDING_SAAS, gap=0.4, logo=VideoLogo(file=BUILDING_SAAS.mark))
    clips = {}
    for scene in scenes:
        clips[scene.audio_key] = tmp_path / Path(scene.audio_key).name
        tone(clips[scene.audio_key], scene.clip_duration)
    composition.write(tmp_path / "project", clips)

    report = await HyperFramesRenderer().check(tmp_path / "project")

    assert report.errors == []


async def test_a_scene_on_its_own_gives_its_stills(tmp_path: Path) -> None:
    scenes = [video_scene("s01"), written_video_scene("s02", audio_key="c/2.wav")]
    project = compose_scene(scenes, 2, BUILDING_SAAS, gap=0.4)
    clip = tmp_path / "2.wav"
    tone(clip, scenes[1].clip_duration)
    project.write(tmp_path / "scene", {"c/2.wav": clip})

    stills = await scene_stills(
        HyperFramesRenderer(), tmp_path / "scene", project.duration, tmp_path
    )

    assert [still.name for still in stills] == ["still-0.jpg", "still-1.jpg", "still-2.jpg"]
    assert all(still.stat().st_size > 1000 for still in stills)


async def test_a_short_in_its_9_16_frame_passes_the_check_with_upright_stills(
    tmp_path: Path,
) -> None:
    scenes = [
        video_scene("s01", section="Short", audio_key="clips/1.wav", frame=PORTRAIT),
        video_scene("s02", section="Ending", audio_key="clips/2.wav", frame=PORTRAIT),
    ]
    clips = {"logos/wide.png": await _wordmark(tmp_path / "wide.png")}
    for scene in scenes:
        clips[scene.audio_key] = tmp_path / Path(scene.audio_key).name
        tone(clips[scene.audio_key], scene.clip_duration)
    logo = VideoLogo(media_key="logos/wide.png", size="large")
    short = compose(scenes, BUILDING_SAAS, gap=0.4, frame=PORTRAIT, logo=logo)
    short.write(tmp_path / "short", clips)
    one = compose_scene(scenes, 1, BUILDING_SAAS, gap=0.4, frame=PORTRAIT)
    one.write(tmp_path / "scene", {"clips/1.wav": clips["clips/1.wav"]})

    report = await HyperFramesRenderer().check(tmp_path / "short")
    stills = await scene_stills(HyperFramesRenderer(), tmp_path / "scene", one.duration, tmp_path)
    (frame,) = await HyperFramesRenderer().snapshot(tmp_path / "short", [1.0], tmp_path / "frame")

    assert report.errors == []
    assert (await _size(stills[0])) == (360, 640)  # upright, 640 on the longer side
    # The 960×132 wordmark fills the large box's width, 320 px, against its right edge (x 1008).
    assert _lime(await _pixel(frame, 1000, 210)) and _lime(await _pixel(frame, 700, 210))
    assert not _lime(await _pixel(frame, 1000, 260))  # 44 px tall: the box's height is not filled


def _lime(pixel: tuple[int, int, int]) -> bool:
    """#b3ee07, give or take the colour conversion."""
    return all(abs(got - want) <= 8 for got, want in zip(pixel, (179, 238, 7), strict=True))


async def _wordmark(path: Path) -> Path:
    """A wide logo, like a wordmark: a lime 960×132 PNG."""
    await _ffmpeg("-f", "lavfi", "-i", "color=c=0xb3ee07:s=960x132", "-frames:v", "1", str(path))
    return path


async def _pixel(image: Path, x: int, y: int) -> tuple[int, int, int]:
    out = await _ffmpeg(
        "-i", str(image), "-vf", f"crop=1:1:{x}:{y}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
    )  # fmt: skip
    red, green, blue = out[:3]
    return red, green, blue


async def _ffmpeg(*args: str) -> bytes:
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-v", "error", "-y", *args, stdout=asyncio.subprocess.PIPE
    )
    out, _ = await process.communicate()
    assert process.returncode == 0
    return out


async def _size(image: Path) -> tuple[int, int]:
    process = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "csv=p=0", str(image),
        stdout=asyncio.subprocess.PIPE,
    )  # fmt: skip
    out, _ = await process.communicate()
    width, height = out.decode().strip().split(",")
    return int(width), int(height)
