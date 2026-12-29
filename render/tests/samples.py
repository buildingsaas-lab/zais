"""Scenes for render tests: a scene Claude Code wrote (fixtures/scene.html), the title card, and
made-up word timings."""

from dataclasses import replace
from pathlib import Path

from render.composition import VideoScene
from render.frame import LANDSCAPE, Frame
from render.title_card import title_card
from render.writer import SceneBrief
from voice.timestamps import WordTiming

FIXTURE = Path(__file__).parent / "fixtures" / "scene.html"
FIXTURE_ID = "s03"  # the id it was written with
FIXTURE_CLIP = 24.875  # seconds: the voice clip it was written for
NARRATION = "Calling interrupt stops the node and hands the draft to the reviewer."


def timed(text: str, start: float = 0.0, per_word: float = 0.4) -> list[WordTiming]:
    """The words of `text`, one every `per_word` seconds from `start` (clip time)."""
    return [
        WordTiming(
            index=n,
            word=word,
            start=round(start + n * per_word, 3),
            end=round(start + n * per_word + per_word * 0.8, 3),
            source="heard",
        )
        for n, word in enumerate(text.split())
    ]


def written_scene(sid: str) -> str:
    """The stored Claude Code scene, as the scene `sid`."""
    return FIXTURE.read_text().replace(FIXTURE_ID, sid)


def written_video_scene(
    sid: str, section: str = "Intro", audio_key: str = "clips/w.wav"
) -> VideoScene:
    """The stored scene with a clip as long as the one it was written for."""
    scene = video_scene(sid, html=written_scene(sid), section=section, audio_key=audio_key)
    return replace(scene, clip_duration=FIXTURE_CLIP)


def video_scene(
    sid: str = "s01",
    html: str = "",
    section: str = "Intro",
    audio_key: str = "clips/a.wav",
    narration: str = NARRATION,
    frame: Frame = LANDSCAPE,
) -> VideoScene:
    """Scene `sid` ready to render: `html`, or else a title card in `frame`."""
    words = timed(narration)
    card = title_card(sid, section, "Pause for a person", 1.0, sid == "s01", frame)
    return VideoScene(
        section=section,
        headline="Pause for a person",
        html=html or card,
        audio_key=audio_key,
        clip_duration=words[-1].end + 0.3,
        words=words,
    )


def brief(sid: str = "s02", note: str = "") -> SceneBrief:
    return SceneBrief(
        id=sid,
        number=int(sid[1:]),
        count=3,
        topic_title="LangGraph human-in-the-loop",
        video_title="Pause for a person",
        section="Intro",
        headline="Pause for a person",
        previous="Why agents need a check",
        next="",
        suggested="diagram",
        narration=NARRATION,
        facts=["interrupt() pauses the graph until it is resumed."],
        words=timed(NARRATION),
        duration=5.0,
        note=note,
    )
