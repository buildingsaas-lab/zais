"""Every design passes the real HyperFrames check: the templates keep to its contract (type
size, contrast, layout, motion). Opt-in, as it runs the CLI through npx:
`uv run pytest -m hyperframes`."""

import math
import struct
import wave
from pathlib import Path

import pytest

from render.composition import compose
from render.hyperframes_backend import HyperFramesRenderer
from render.tests.samples import PLANS, video_scene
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


async def test_every_design_passes_the_check(tmp_path: Path) -> None:
    scenes = [
        video_scene(design, section="Intro" if n < 3 else "Detail", audio_key=f"clips/{n}.wav")
        for n, design in enumerate(PLANS)
    ]
    composition = compose(scenes, BUILDING_SAAS, gap=0.4)
    clips = {}
    for scene in scenes:
        clips[scene.audio_key] = tmp_path / Path(scene.audio_key).name
        tone(clips[scene.audio_key], scene.clip_duration)
    composition.write(tmp_path / "project", clips)

    report = await HyperFramesRenderer().check(tmp_path / "project")

    assert report.errors == []
