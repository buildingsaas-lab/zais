from graph.rubric import MAX_VIDEOS, score_topic
from graph.tests.samples import SERIES, SINGLE, assessment


def test_a_wide_long_topic_becomes_a_series_sized_by_runtime() -> None:
    decision = score_topic(SERIES, target_minutes=25)

    assert (decision.format, decision.videos) == ("series", 3)  # 70 min / 25 = 2.8 → 3
    assert [s.name for s in decision.signals] == [
        "Topic breadth",
        "Prerequisites",
        "Estimated runtime",
        "Distinct outcomes",
    ]
    assert [s.value for s in decision.signals] == ["Wide", "3 concepts", "~70 min", "3"]


def test_a_narrow_short_topic_is_one_video() -> None:
    decision = score_topic(SINGLE, target_minutes=25)

    assert (decision.format, decision.videos) == ("single", 1)
    assert decision.total_score < 0.55


def test_a_broad_topic_that_fits_one_video_stays_single() -> None:
    decision = score_topic(assessment(minutes=28), target_minutes=25)

    assert decision.format == "single"


def test_scores_are_capped_at_one_and_videos_at_the_maximum() -> None:
    huge = assessment(breadth=1, prerequisites=9, minutes=300, outcomes=8)

    decision = score_topic(huge, target_minutes=10)

    assert all(s.score <= 1 for s in decision.signals)
    assert decision.total_score == 1
    assert decision.videos == MAX_VIDEOS
