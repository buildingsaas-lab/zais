"""When things happen: scenes laid end to end, caption groups, and beats tied to spoken words."""

from dataclasses import dataclass

from voice.timestamps import WordTiming, normalize

LEAD_IN = 0.3  # seconds of picture before the first word
TAIL = 0.8  # seconds held after the last word
# Caption groups: 3 to 5 words, broken at sentence ends and pauses.
GROUP_WORDS = (3, 5)
PAUSE = 0.15
GROUP_OPEN = 0.05  # a group appears this long before its first word
GROUP_HOLD = 0.12  # and stays this long after its last
# Words too common to tie a beat to.
STOPWORDS = frozenset(
    ["a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do", "does", "for", "from"]
    + ["has", "have", "how", "if", "in", "into", "is", "it", "its", "of", "on", "or", "so"]
    + ["than", "that", "the", "then", "this", "to", "was", "we", "what", "when", "where"]
    + ["which", "while", "who", "why", "will", "with", "you", "your"]
)


@dataclass(frozen=True)
class ScenePlacement:
    """Where a scene sits in the video, in seconds."""

    start: float  # when the scene's picture appears
    voice_start: float  # when its clip starts playing
    length: float  # how long the picture stays

    @property
    def end(self) -> float:
        return self.start + self.length


def place_scenes(durations: list[float], gap: float) -> tuple[list[ScenePlacement], float]:
    """Lay clips end to end with `gap` between them. Scene 1 starts at 0 s, so frame 0 is never
    empty, and each scene's picture lasts until the next one starts. Returns the placements and
    the video's length."""
    placements = []
    voice_start = LEAD_IN
    for number, duration in enumerate(durations):
        start = 0.0 if number == 0 else voice_start
        is_last = number == len(durations) - 1
        end = voice_start + duration + (TAIL if is_last else gap)
        placements.append(ScenePlacement(start=start, voice_start=voice_start, length=end - start))
        voice_start = end
    return placements, voice_start


@dataclass(frozen=True)
class CaptionWord:
    text: str
    start: float  # video time
    end: float


@dataclass(frozen=True)
class CaptionGroup:
    words: list[CaptionWord]
    start: float
    end: float


def caption_groups(words: list[CaptionWord]) -> list[CaptionGroup]:
    """Groups of 3 to 5 words, one on screen at a time: each group ends by the next one's start."""
    chunks: list[list[CaptionWord]] = []
    current: list[CaptionWord] = []
    for number, word in enumerate(words):
        current.append(word)
        following = words[number + 1] if number + 1 < len(words) else None
        sentence_end = word.text.rstrip("\"'”’)").endswith((".", "?", "!", ":"))
        paused = following is not None and following.start - word.end >= PAUSE
        full = len(current) >= GROUP_WORDS[1]
        can_break = len(current) >= GROUP_WORDS[0] or following is None
        if following is None or full or ((sentence_end or paused) and can_break):
            chunks.append(current)
            current = []
    groups = []
    for number, chunk in enumerate(chunks):
        start = max(chunk[0].start - GROUP_OPEN, 0.0)
        end = chunk[-1].end + GROUP_HOLD
        if number + 1 < len(chunks):
            end = min(end, max(chunks[number + 1][0].start - GROUP_OPEN, start + 0.1))
        groups.append(CaptionGroup(words=chunk, start=start, end=end))
    return groups


def content_words(text: str) -> list[str]:
    """The words of `text` worth matching against the narration, normalised."""
    found = [normalize(word) for word in text.replace("_", " ").replace(".", " ").split()]
    return [word for word in found if len(word) >= 3 and word not in STOPWORDS]


def find_beat(words: list[WordTiming], text: str, after: float = 0.0) -> float | None:
    """When the narration first says a content word of `text`, after `after` seconds (scene
    time). None if it never does."""
    wanted = set(content_words(text))
    for word in words:
        if word.start >= after and normalize(word.word) in wanted:
            return word.start
    return None


def beats(words: list[WordTiming], texts: list[str], window: tuple[float, float]) -> list[float]:
    """A time for each of `texts`, in order, inside `window`: when the narration mentions it,
    else its even share of the window. A mention only counts while it leaves room for the texts
    after it, so one late match can't crowd the rest into the last second."""
    first, last = window
    step = (last - first) / max(len(texts), 1)
    times: list[float] = []
    searched_to = 0.0
    for number, text in enumerate(texts):
        even = first + number * step
        latest = first + (number + 1.5) * step
        heard = find_beat(words, text, after=searched_to)
        chosen = heard if heard is not None and heard <= latest else even
        chosen = max(chosen, first, times[-1] + 0.3 if times else first)
        times.append(round(chosen, 3))
        searched_to = chosen + 0.01
    return times
