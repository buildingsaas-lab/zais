"""Scenes for render tests: one of each design, with made-up word timings."""

from graph.schemas import ChartBar, FlowEdge, SceneVisualPlan
from render.composition import VideoScene
from voice.timestamps import WordTiming

SOURCE_ID = "e80c2ef9-a247-4116-b612-1b8fd406d881"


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


PLANS: dict[str, tuple[str, SceneVisualPlan]] = {
    "title": (
        "Today we pause a graph and wait for a person to answer.",
        SceneVisualPlan(design="title", emphasis="pause"),
    ),
    "points": (
        "Three things matter: the checkpointer, the thread id, and the resume command.",
        SceneVisualPlan(
            design="points", points=["The checkpointer", "The thread id", "The resume command"]
        ),
    ),
    "code": (
        "Calling interrupt stops the node and hands the draft to the reviewer.",
        SceneVisualPlan(
            design="code",
            code=[
                "def review(state):",
                "    answer = interrupt(state['draft'])",
                "    return answer",
            ],
        ),
    ),
    "code_focus": (
        "The thread id in the config is what lets the graph find its place again.",
        SceneVisualPlan(
            design="code_focus",
            code=[
                'config = {"configurable": {"thread_id": job_id}}',
                "graph.invoke(inputs, config)",
                "graph.invoke(Command(resume=answer), config)",
            ],
            focus=[1, 3],
        ),
    ),
    "diff": (
        "Instead of input we call interrupt, so the worker never blocks.",
        SceneVisualPlan(
            design="diff",
            code_before=["def review(state):", "    answer = input('ok?')", "    return answer"],
            code=["def review(state):", "    answer = interrupt(state)", "    return answer"],
        ),
    ),
    "flow": (
        "The writer drafts, the review waits for you, and a rejection loops back to the writer.",
        SceneVisualPlan(
            design="flow",
            nodes=["Writer drafts", "Review waits", "Approved"],
            edges=[
                FlowEdge(source=1, target=2),
                FlowEdge(source=2, target=3, label="approve"),
                FlowEdge(source=2, target=1, label="reject"),
            ],
        ),
    ),
    "chart": (
        "Resuming took 40 milliseconds against 900 for a fresh run.",
        SceneVisualPlan(
            design="chart",
            unit="ms",
            bars=[
                ChartBar(label="Resume", value=40, source_id=SOURCE_ID),
                ChartBar(label="Fresh run", value=900, source_id=SOURCE_ID),
            ],
        ),
    ),
}


def video_scene(design: str, section: str = "Intro", audio_key: str = "clips/a.wav") -> VideoScene:
    narration, plan = PLANS[design]
    words = timed(narration)
    return VideoScene(
        section=section,
        headline=f"The {design} scene",
        plan=plan,
        audio_key=audio_key,
        clip_duration=words[-1].end + 0.3,
        words=words,
        sources={SOURCE_ID: "LangGraph docs: interrupts"},
    )
