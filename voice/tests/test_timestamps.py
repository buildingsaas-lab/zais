import pytest

from voice.timestamps import (
    TimingError,
    WordTiming,
    check_timings,
    heard_share,
    script_words,
    word_timings,
)
from voice.tts import TimedWord


def timed(*words: tuple[str, float, float]) -> list[TimedWord]:
    return [TimedWord(text, start, end) for text, start, end in words]


def spans(timings: list[WordTiming]) -> list[tuple[float, float, str]]:
    return [(round(t.start, 2), round(t.end, 2), t.source) for t in timings]


def test_words_whisper_heard_take_its_times() -> None:
    words = script_words("Graphs pause, then resume.")
    heard = timed(
        ("Graphs", 0.0, 0.4), ("pause,", 0.5, 0.9), ("then", 1.0, 1.2), ("resume.", 1.3, 1.9)
    )
    spoken = timed(
        ("Graphs", 0.05, 0.45), ("pause", 0.5, 0.95), ("then", 1.0, 1.25), ("resume", 1.3, 2.0)
    )

    timings = word_timings(words, heard, spoken, duration=2.0)

    assert [t.word for t in timings] == ["Graphs", "pause,", "then", "resume."]
    assert spans(timings) == [
        (0.0, 0.4, "heard"),
        (0.5, 0.9, "heard"),
        (1.0, 1.2, "heard"),
        (1.3, 1.9, "heard"),
    ]


def test_a_word_whisper_spelt_differently_takes_the_engines_time() -> None:
    words = script_words("Blue colours scatter")
    heard = timed(("Blue", 0.0, 0.3), ("colors", 0.4, 0.8), ("scatter", 0.9, 1.4))
    spoken = timed(("Blue", 0.0, 0.3), ("colours", 0.42, 0.85), ("scatter", 0.9, 1.4))

    timings = word_timings(words, heard, spoken, duration=1.5)

    assert spans(timings)[1] == (0.42, 0.85, "tts")
    assert timings[1].word == "colours"  # the script's spelling, for captions


def test_the_engines_time_is_moved_onto_whispers_clock() -> None:
    # Whisper hears "graph", not "graph's", and its clock runs ~0.2 s ahead of the engine's.
    words = script_words("the graph's state")
    heard = timed(("the", 1.0, 1.2), ("graph", 1.25, 1.6), ("state", 1.68, 2.0))
    spoken = timed(("the", 1.2, 1.4), ("graph's", 1.4, 1.85), ("state", 1.85, 2.2))

    timings = word_timings(words, heard, spoken, duration=2.5)

    assert spans(timings) == [(1.0, 1.2, "heard"), (1.2, 1.68, "tts"), (1.68, 2.0, "heard")]


def test_a_word_nobody_timed_is_spread_between_its_neighbours() -> None:
    words = script_words("one two three four")
    heard = timed(("one", 0.0, 0.2), ("four", 1.0, 1.2))

    timings = word_timings(words, heard, spoken=[], duration=1.2)

    assert spans(timings) == [
        (0.0, 0.2, "heard"),
        (0.2, 0.6, "guess"),
        (0.6, 1.0, "guess"),
        (1.0, 1.2, "heard"),
    ]


def test_an_engine_time_out_of_place_is_not_used() -> None:
    words = script_words("alpha beta gamma")
    heard = timed(("alpha", 0.0, 0.3), ("gamma", 0.6, 0.9))
    spoken = timed(("alpha", 0.0, 0.3), ("beta", 2.0, 2.3), ("gamma", 0.6, 0.9))

    timings = word_timings(words, heard, spoken, duration=2.5)

    assert spans(timings)[1] == (0.3, 0.6, "guess")


def test_with_nothing_heard_the_engines_times_are_used() -> None:
    words = script_words("quiet clip")
    spoken = timed(("quiet", 0.1, 0.4), (",", 0.4, 0.4), ("clip", 0.5, 0.8))

    timings = word_timings(words, heard=[], spoken=spoken, duration=1.0)

    assert spans(timings) == [(0.1, 0.4, "tts"), (0.5, 0.8, "tts")]
    assert heard_share(timings) == 0


def test_heard_share() -> None:
    words = script_words("a b c d")
    timings = word_timings(words, timed(("a", 0, 0.1), ("b", 0.1, 0.2), ("c", 0.2, 0.3)), [], 0.4)

    assert heard_share(timings) == 0.75


def test_check_timings_accepts_words_in_order() -> None:
    timings = word_timings(
        script_words("in order"), timed(("in", 0, 0.2), ("order", 0.3, 0.6)), [], 0.6
    )

    check_timings(timings, duration=0.6)


def test_check_timings_rejects_words_out_of_order() -> None:
    timings = [
        WordTiming(index=0, word="late", start=1.0, end=1.2, source="heard"),
        WordTiming(index=1, word="early", start=0.2, end=0.4, source="heard"),
    ]

    with pytest.raises(TimingError, match="Word 2"):
        check_timings(timings, duration=2.0)


def test_check_timings_rejects_words_past_the_end_of_the_clip() -> None:
    timings = [WordTiming(index=0, word="long", start=0.5, end=3.0, source="heard")]

    with pytest.raises(TimingError, match="outside the clip"):
        check_timings(timings, duration=2.0)
