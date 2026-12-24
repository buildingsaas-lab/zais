"""Word timings for a clip, in the script's own words and spelling.

We know the words already, so this is alignment, not open transcription. Each script word gets:
1. the time Whisper heard it at ("heard"),
2. else the engine's own time for it, moved onto Whisper's clock, when it fits ("tts"),
3. else an even share of the gap between its neighbours ("guess").
"""

import difflib
import re
from typing import Literal

from pydantic import BaseModel

from voice.tts import TimedWord

# Below this share of words heard, the clip may not say its script: someone should listen.
MIN_HEARD_SHARE = 0.8
# Seconds two sources may disagree by (Whisper sits ~50 ms from Kokoro, at worst ~400 ms).
TOLERANCE = 0.15

Span = tuple[float, float]
Source = Literal["heard", "tts", "guess"]


class WordTiming(BaseModel):
    index: int  # position of the word in the scene's narration
    word: str  # as the script spells it, punctuation included
    start: float  # seconds from the start of the clip
    end: float
    source: Source


class TimingError(ValueError):
    """The timings can't be right: out of order, or outside the clip."""


def script_words(narration: str) -> list[str]:
    """The words captions show, in the script's spelling."""
    return narration.split()


def word_timings(
    words: list[str], heard: list[TimedWord], spoken: list[TimedWord], duration: float
) -> list[WordTiming]:
    """Time every script word: what Whisper heard, else what the engine said, else a guess."""
    heard_spans = match(words, heard)
    spoken_spans = match(words, spoken)
    spans = list(heard_spans)
    sources: list[Source] = ["heard" if span else "guess" for span in spans]

    for i, spoken_span in enumerate(spoken_spans):
        if spans[i] is not None or spoken_span is None:
            continue
        moved = _onto_heard(spoken_span, i, heard_spans, spoken_spans, duration)
        low = _end_before(spans, i)
        high = _start_after(spans, i, duration)
        if moved and low - TOLERANCE <= moved[0] and moved[1] <= high + TOLERANCE:
            start = min(max(moved[0], low), high)  # clamped so the words stay in order
            spans[i] = (start, min(max(moved[1], start), high))
            sources[i] = "tts"

    filled = _fill_gaps(spans, duration)
    return [
        WordTiming(
            index=i, word=word, start=min(start, duration), end=min(end, duration), source=source
        )
        for i, (word, (start, end), source) in enumerate(zip(words, filled, sources, strict=True))
    ]


def match(words: list[str], timed: list[TimedWord]) -> list[Span | None]:
    """Each script word's span among the timed words, where they line up."""
    timed = [word for word in timed if normalize(word.text)]  # drop punctuation tokens
    script = [normalize(word) for word in words]
    times = [normalize(word.text) for word in timed]
    spans: list[Span | None] = [None] * len(words)
    matcher = difflib.SequenceMatcher(a=script, b=times, autojunk=False)
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            word = timed[block.b + k]
            spans[block.a + k] = (word.start, word.end)
    return spans


def normalize(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def check_timings(timings: list[WordTiming], duration: float) -> None:
    """Raise TimingError unless the words run in order and sit inside the clip."""
    previous = 0.0
    for timing in timings:
        label = f"Word {timing.index + 1} ({timing.word!r})"
        if timing.start < previous - TOLERANCE:
            raise TimingError(f"{label} is timed before the word ahead of it")
        if timing.end < timing.start or timing.start < 0 or timing.end > duration + TOLERANCE:
            raise TimingError(f"{label} is timed outside the clip")
        previous = timing.start


def heard_share(timings: list[WordTiming]) -> float:
    """How much of the script Whisper heard in the clip."""
    return sum(timing.source == "heard" for timing in timings) / len(timings) if timings else 0


def _onto_heard(
    span: Span,
    i: int,
    heard_spans: list[Span | None],
    spoken_spans: list[Span | None],
    duration: float,
) -> Span | None:
    """The engine's span for word i, moved onto Whisper's clock. The two clocks drift apart by
    up to a few hundred ms, so the span is scaled between the nearest words both of them timed."""
    both = [
        (j, heard, spoken)
        for j, (heard, spoken) in enumerate(zip(heard_spans, spoken_spans, strict=True))
        if heard and spoken
    ]
    left = next(((h[1], s[1]) for j, h, s in reversed(both) if j < i), (0.0, 0.0))
    right = next(((h[0], s[0]) for j, h, s in both if j > i), (duration, duration))
    (heard_from, spoken_from), (heard_to, spoken_to) = left, right
    start, end = span
    if spoken_to <= spoken_from or heard_to < heard_from:
        return None
    if start < spoken_from - TOLERANCE or end > spoken_to + TOLERANCE:
        return None  # out of place even on the engine's own clock
    scale = (heard_to - heard_from) / (spoken_to - spoken_from)

    def move(time: float) -> float:
        return heard_from + (min(max(time, spoken_from), spoken_to) - spoken_from) * scale

    return move(start), move(end)


def _end_before(spans: list[Span | None], i: int) -> float:
    return next((span[1] for span in reversed(spans[:i]) if span), 0.0)


def _start_after(spans: list[Span | None], i: int, duration: float) -> float:
    return next((span[0] for span in spans[i + 1 :] if span), duration)


def _fill_gaps(spans: list[Span | None], duration: float) -> list[Span]:
    """Spread each run of untimed words evenly between its timed neighbours."""
    filled: list[Span] = []
    i = 0
    while i < len(spans):
        span = spans[i]
        if span is not None:
            filled.append(span)
            i += 1
            continue
        j = i
        while j < len(spans) and spans[j] is None:
            j += 1
        low = filled[-1][1] if filled else 0.0
        high = _start_after(spans, j - 1, duration)
        step = max(high - low, 0.0) / (j - i)
        filled += [(low + step * k, low + step * (k + 1)) for k in range(j - i)]
        i = j
    return filled
