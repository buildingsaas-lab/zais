"""Shared bits for the media spike: schemas, paths and the word aligner.

Throwaway code. The real versions go in graph/schemas.py and voice/timestamps.py.
"""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

from pydantic import BaseModel, Field

HERE = Path(__file__).parent
OUT = HERE / "out"
AUDIO = OUT / "audio"


# --- Script --------------------------------------------------------------------------------


class Claim(BaseModel):
    text: str = Field(description="The factual claim, as said in the narration")
    source_id: str = Field(description="Id of the source that backs the claim, e.g. s1")


class Scene(BaseModel):
    id: str = Field(description="scene-1, scene-2, ...")
    narration: str = Field(description="What the voiceover says. 25 to 60 words.")
    on_screen_text: str = Field(description="A short headline shown on screen, at most 6 words")
    claims: list[Claim]


class Script(BaseModel):
    title: str
    scenes: list[Scene]


# --- Timings -------------------------------------------------------------------------------


class WordTiming(BaseModel):
    scene_id: str
    index: int  # position of the word in the scene's narration
    word: str
    start: float  # seconds from the start of the scene's clip
    end: float
    matched: bool  # False when the time was interpolated, not measured


def script_words(narration: str) -> list[str]:
    """The words captions show, in the script's own spelling."""
    return narration.split()


def normalize(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def align(
    scene_id: str, words: list[str], heard: list[tuple[str, float, float]]
) -> list[WordTiming]:
    """Map timed words (from Kokoro or Whisper) back onto the script's words.

    Matched words take the heard time. Unmatched script words are spread evenly
    between their matched neighbours, so every script word gets a time.
    """
    a = [normalize(w) for w in words]
    b = [normalize(w) for w, _, _ in heard]
    times: list[tuple[float, float] | None] = [None] * len(words)
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            _, start, end = heard[block.b + k]
            times[block.a + k] = (start, end)

    matched = [t is not None for t in times]
    _fill_gaps(times, total=heard[-1][2] if heard else 0.0)
    return [
        WordTiming(scene_id=scene_id, index=i, word=w, start=t[0], end=t[1], matched=m)
        for i, (w, t, m) in enumerate(zip(words, times, matched, strict=True))
        if t is not None
    ]


def _fill_gaps(times: list[tuple[float, float] | None], total: float) -> None:
    i = 0
    while i < len(times):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(times) and times[j] is None:
            j += 1
        left = times[i - 1][1] if i > 0 and times[i - 1] else 0.0
        right = times[j][0] if j < len(times) and times[j] else total
        step = max(right - left, 0.0) / (j - i)
        for k in range(i, j):
            s = left + step * (k - i)
            times[k] = (s, s + step)
        i = j


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))


def read_json(path: Path) -> object:
    return json.loads(path.read_text())
