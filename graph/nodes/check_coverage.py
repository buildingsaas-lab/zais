"""Node: check every narration sentence against the topic's checked facts. A sentence a fact
backs gets that fact as a claim, if the writer didn't cite it; one stating a fact no fact backs
is flagged for the reviewer, never passed as fact."""

from collections.abc import Callable

from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from api.schemas.jobs import LogEvent
from graph.llm import ask_structured
from graph.prompts import load_prompt
from graph.schemas import SceneClaim, ScriptFact, ScriptScene, SentenceChecks, TokenUsage
from graph.script_text import number_facts, sentences
from graph.state import ScriptContext, ScriptState, ScriptUpdate
from graph.tracing import run_name

NODE = "check_coverage"
PROMPT = load_prompt("check_coverage", version=2)
THINK = False


def every_sentence(count: int) -> Callable[[SentenceChecks], str | None]:
    def check(answer: SentenceChecks) -> str | None:
        missing = sorted(set(range(1, count + 1)) - {s.sentence for s in answer.sentences})
        return f"Give an answer for [N{missing[0]}] too." if missing else None

    return check


def with_claims(scene: ScriptScene, backing: list[ScriptFact]) -> list[SceneClaim]:
    """The scene's claims plus the facts backing its sentences that it didn't cite yet."""
    claims = list(scene.claims)
    for fact in backing:
        claim = SceneClaim(text=fact.claim, source_id=fact.source_id)
        if claim not in claims:
            claims.append(claim)
    return claims


async def check_coverage(state: ScriptState, runtime: Runtime[ScriptContext]) -> ScriptUpdate:
    video, scenes, facts = state["video"], state["scenes"], state["facts"]
    models = runtime.context.models
    checked: list[ScriptScene] = []
    usage: list[TokenUsage] = []
    for section in dict.fromkeys(scene.section for scene in scenes):
        group = [scene for scene in scenes if scene.section == section]
        lines = [(i, text) for i, scene in enumerate(group) for text in sentences(scene.narration)]
        prompt = PROMPT.render(
            facts=number_facts(facts),
            sentences="\n".join(f"[N{n}] {text}" for n, (_, text) in enumerate(lines, 1)),
        )
        answer, used = await ask_structured(
            models.structured(NODE, SentenceChecks, think=THINK),
            SentenceChecks,
            [HumanMessage(prompt)],
            model_name=models.model_name(NODE),
            run_name=run_name(video.topic_id, video.video_id, NODE),
            check=every_sentence(len(lines)),
        )
        usage.append(used)
        factual = {s.sentence: s.claim for s in answer.sentences if s.factual}
        for i, scene in enumerate(group):
            own = [(n, text) for n, (owner, text) in enumerate(lines, 1) if owner == i]
            backing = [
                facts[factual[n] - 1] for n, _ in own if 1 <= factual.get(n, 0) <= len(facts)
            ]
            flagged = [
                text for n, text in own if factual.get(n) == 0 or factual.get(n, 0) > len(facts)
            ]
            checked.append(
                scene.model_copy(
                    update={"claims": with_claims(scene, backing), "flagged_sentences": flagged}
                )
            )

    total = sum(len(scene.flagged_sentences) for scene in checked)
    added = sum(
        len(after.claims) - len(before.claims)
        for before, after in zip(scenes, checked, strict=True)
    )
    runtime.stream_writer(
        LogEvent(
            title=f"Claim coverage: {total} unsourced sentences flagged, {added} sources added"
        )
    )
    return {"scenes": checked, "usage": usage}
