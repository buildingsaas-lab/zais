"""The single-video-or-series rubric: plain code, so the call is explainable and testable.

Each criterion becomes a 0-1 score; the weighted total decides the format, and the estimated
runtime over the target length decides how many videos.
"""

import math

from graph.schemas import DecisionSignal, TopicAssessment, TopicDecision

WEIGHTS = {"breadth": 0.3, "prerequisites": 0.2, "runtime": 0.3, "outcomes": 0.2}
SERIES_THRESHOLD = 0.55
# A topic must need clearly more than one video's worth of time to become a series.
SERIES_MIN_LENGTH = 1.25
MAX_VIDEOS = 6
# Counts at or above these score 1.
FULL_PREREQUISITES = 4
FULL_OUTCOMES = 4


def _ratio(value: float, full: float) -> float:
    return round(min(value / full, 1.0), 2)


def score_topic(assessment: TopicAssessment, target_minutes: int) -> TopicDecision:
    minutes = assessment.estimated_minutes
    scores = {
        "breadth": round(assessment.breadth.score, 2),
        "prerequisites": _ratio(len(assessment.prerequisites), FULL_PREREQUISITES),
        "runtime": _ratio(minutes, 2 * target_minutes),
        "outcomes": _ratio(len(assessment.outcomes), FULL_OUTCOMES),
    }
    total = round(sum(WEIGHTS[name] * score for name, score in scores.items()), 2)
    is_series = total >= SERIES_THRESHOLD and minutes > SERIES_MIN_LENGTH * target_minutes
    videos = min(max(math.ceil(minutes / target_minutes), 2), MAX_VIDEOS) if is_series else 1

    prerequisites = len(assessment.prerequisites)
    signals = [
        DecisionSignal(
            name="Topic breadth", value=assessment.breadth.label, score=scores["breadth"]
        ),
        DecisionSignal(
            name="Prerequisites", value=f"{prerequisites} concepts", score=scores["prerequisites"]
        ),
        DecisionSignal(name="Estimated runtime", value=f"~{minutes} min", score=scores["runtime"]),
        DecisionSignal(
            name="Distinct outcomes", value=str(len(assessment.outcomes)), score=scores["outcomes"]
        ),
    ]
    reason = (
        f"{assessment.breadth.label} topic, {prerequisites} prerequisites, "
        f"~{minutes} min of material"
    )
    return TopicDecision(
        format="series" if is_series else "single",
        videos=videos,
        reason=reason,
        total_score=total,
        signals=signals,
    )
