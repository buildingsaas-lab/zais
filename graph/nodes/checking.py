"""Checking facts against their sources, shared by both fact-check rounds."""

from langchain_core.messages import HumanMessage

from graph.llm import Models, ask_structured
from graph.prompts import load_prompt
from graph.schemas import ClaimVerdicts, FactCheck, ResearchFact, TokenUsage
from graph.tracing import run_name
from research.researcher import Research

PROMPT = load_prompt("fact_check", version=1)
NODE = "fact_check"
THINK = False
BATCH_SIZE = 5  # facts per LLM call
PASSAGES_PER_FACT = 2


async def check_facts(
    facts: list[ResearchFact],
    *,
    models: Models,
    research: Research,
    topic_id: str,
    check_round: int,
) -> tuple[list[FactCheck], list[TokenUsage]]:
    """A verdict for every fact, in order. A fact with no source is unsourced without asking."""
    checks: list[FactCheck | None] = [None] * len(facts)
    usages = []
    sourced = [i for i, fact in enumerate(facts) if fact.source_id]
    for i, fact in enumerate(facts):
        if not fact.source_id:
            checks[i] = FactCheck(
                verdict="unsourced", reason="No source given", source_id=None, round=check_round
            )
    for start in range(0, len(sourced), BATCH_SIZE):
        batch = sourced[start : start + BATCH_SIZE]
        verdicts, usage = await _check_batch(
            [facts[i] for i in batch], models, research, topic_id, check_round
        )
        usages.append(usage)
        for i, check in zip(batch, verdicts, strict=True):
            checks[i] = check
    return [check for check in checks if check is not None], usages


async def _check_batch(
    facts: list[ResearchFact],
    models: Models,
    research: Research,
    topic_id: str,
    check_round: int,
) -> tuple[list[FactCheck], TokenUsage]:
    blocks = []
    for number, fact in enumerate(facts, start=1):
        assert fact.source_id
        passages = await research.passages([fact.source_id], fact.claim, PASSAGES_PER_FACT)
        excerpts = "\n...\n".join(passage.text for passage in passages) or "(no text)"
        blocks.append(f"[F{number}] {fact.claim}\nExcerpts from its source:\n{excerpts}")
    answer, usage = await ask_structured(
        models.structured(NODE, ClaimVerdicts, think=THINK),
        ClaimVerdicts,
        [HumanMessage(PROMPT.render(claims="\n\n".join(blocks)))],
        model_name=models.model_name(NODE),
        run_name=run_name(topic_id, None, f"{NODE}:round{check_round}"),
    )
    by_number = {verdict.fact: verdict for verdict in answer.verdicts}
    checks = []
    for number, fact in enumerate(facts, start=1):
        verdict = by_number.get(number)
        checks.append(
            FactCheck(
                verdict=verdict.verdict if verdict else "unsourced",
                reason=verdict.reason if verdict else "Not checked",
                source_id=fact.source_id,
                round=check_round,
            )
        )
    return checks, usage
