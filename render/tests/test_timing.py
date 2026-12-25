"""Where scenes, captions and beats fall in time."""

import pytest

from render.tests.samples import timed
from render.timing import (
    LEAD_IN,
    TAIL,
    CaptionWord,
    beats,
    caption_groups,
    find_beat,
    place_scenes,
)


def test_scenes_sit_end_to_end_and_frame_0_shows_the_first_scene() -> None:
    placements, length = place_scenes([4.0, 6.0], gap=0.5)

    first, second = placements
    assert first.start == 0 and first.voice_start == LEAD_IN
    assert first.end == second.start == second.voice_start == LEAD_IN + 4.0 + 0.5
    assert length == pytest.approx(second.voice_start + 6.0 + TAIL)
    assert second.end == pytest.approx(length)


def test_one_caption_group_is_on_screen_at_a_time() -> None:
    words = [CaptionWord(w.word, w.start, w.end) for w in timed("one two three four five " * 4)]

    groups = caption_groups(words)

    assert all(3 <= len(group.words) <= 5 for group in groups)
    assert all(a.end <= b.start for a, b in zip(groups, groups[1:], strict=False))
    assert [w for group in groups for w in group.words] == words


def test_a_sentence_end_closes_a_group() -> None:
    words = [CaptionWord(w.word, w.start, w.end) for w in timed("It waits here. Then it resumes.")]

    assert [len(group.words) for group in caption_groups(words)] == [3, 3]


def test_a_beat_lands_when_the_narration_says_the_word() -> None:
    words = timed("First the writer drafts, then the review waits for you")

    assert find_beat(words, "Review waits") == words[6].start
    assert find_beat(words, "Nothing said") is None


def test_beats_follow_the_narration_and_stay_in_order() -> None:
    words = timed("the writer drafts then the review waits and the graph is approved", per_word=1)

    times = beats(words, ["Writer drafts", "Review waits", "Approved"], window=(0.9, 12.0))

    assert times == sorted(times)
    assert times[1] == words[5].start  # "review"
    assert times[0] == 1.0  # "writer", clamped into the window


def test_a_late_mention_does_not_crowd_the_rest_into_the_end() -> None:
    words = timed("a b c d e f g h i j k l m n o p q r node", per_word=1)

    times = beats(words, ["Node", "Second", "Third"], window=(0.0, 18.0))

    assert times[0] < 9  # "node" at 18 s is too late: the even share is used
    assert times == sorted(times)
