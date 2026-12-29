"""The render critic's file checks, on videos made with ffmpeg."""

import shutil
from pathlib import Path

import pytest

from render.checks import check_video
from render.renderer import OutputSettings
from render.tests.fakes import make_video

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg (brew install ffmpeg)"),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_a_good_video_passes(tmp_path: Path) -> None:
    video = tmp_path / "video.mp4"
    await make_video(video, 4.0, OutputSettings())

    assert await check_video(video, 4.0, (1920, 1080), 30) == []


async def test_a_video_of_the_wrong_length_or_frame_rate_fails(tmp_path: Path) -> None:
    video = tmp_path / "video.mp4"
    await make_video(video, 4.0, OutputSettings())

    titles = [problem.title for problem in await check_video(video, 6.0, (1920, 1080), 60)]

    assert len(titles) == 2


async def test_a_video_with_no_voice_fails(tmp_path: Path) -> None:
    video = tmp_path / "video.mp4"
    await make_video(video, 4.0, OutputSettings(), silent=True)

    assert [p.title for p in await check_video(video, 4.0, (1920, 1080), 30)] == ["Voice missing"]
