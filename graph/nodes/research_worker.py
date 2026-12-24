"""Node (one per research question, in parallel): gather sources, then the LLM pulls facts out of
the passages that best answer the question. Every fact names the source it came from."""

from collections.abc import Callable

from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from api.schemas.jobs import LogEvent, ResearchWorkerEvent
from api.status import Status
from graph.llm import ask_structured
from graph.prompts import load_prompt
from graph.schemas import ExtractedFacts, ResearchFact
from graph.state import GraphContext, ResearchTask, TopicUpdate
from graph.tracing import run_name
from research.store import Passage, StoredSource

NODE = "research_worker"
PROMPT = load_prompt("research_facts", version=1)
THINK = False
SOURCES_PER_QUESTION = 3
PASSAGES_PER_QUESTION = 6

WORKER_NAMES = {"web": "Web search", "docs": "Docs", "github": "GitHub", "paper": "Papers"}


def quote_sources(sources: list[StoredSource], passages: list[Passage]) -> str:
    """Each source as `[S#] title (url)`, followed by its passages."""
    blocks = []
    for number, source in enumerate(sources, start=1):
        texts = [passage.text for passage in passages if passage.source_id == source.id]
        if texts:
            blocks.append(f"[S{number}] {source.title} ({source.url})\n" + "\n...\n".join(texts))
    return "\n\n".join(blocks)


def known_sources(count: int) -> Callable[[ExtractedFacts], str | None]:
    """Rejects facts that cite a source number that wasn't given."""

    def check(extracted: ExtractedFacts) -> str | None:
        unknown = sorted({f.source for f in extracted.facts if f.source > count})
        return f"There are only {count} sources; no [S{unknown[0]}]." if unknown else None

    return check


async def research_worker(task: ResearchTask, runtime: Runtime[GraphContext]) -> TopicUpdate:
    topic, question = task["topic"], task["question"]
    models, research = runtime.context.models, runtime.context.research
    name = WORKER_NAMES[question.kind]
    send = runtime.stream_writer

    def progress(status: Status, value: float, note: str) -> None:
        send(ResearchWorkerEvent(name=name, status=status, progress=value, note=note))

    progress(Status.RUNNING, 0.2, f"Searching: {question.search_query}")
    sources = await research.gather(
        topic.topic_id, question.kind, question.search_query, SOURCES_PER_QUESTION
    )
    if not sources:
        progress(Status.DONE, 1, "No sources found")
        send(LogEvent(title=f"{name} worker found no sources"))
        return {"facts": [], "source_ids": [], "usage": []}

    progress(Status.RUNNING, 0.6, f"Reading {len(sources)} sources")
    passages = await research.passages(
        [source.id for source in sources], question.question, PASSAGES_PER_QUESTION
    )
    prompt = PROMPT.render(question=question.question, sources=quote_sources(sources, passages))
    extracted, usage = await ask_structured(
        models.structured(NODE, ExtractedFacts, think=THINK),
        ExtractedFacts,
        [HumanMessage(prompt)],
        model_name=models.model_name(NODE),
        run_name=run_name(topic.topic_id, None, f"{NODE}:{question.kind}"),
        check=known_sources(len(sources)),
    )
    facts = [
        ResearchFact(
            kind=question.kind,
            question=question.question,
            claim=fact.claim,
            source_id=sources[fact.source - 1].id if fact.source else None,
        )
        for fact in extracted.facts
    ]
    progress(Status.DONE, 1, f"{len(sources)} sources · {len(facts)} facts")
    send(LogEvent(title=f"{name} worker: {len(facts)} facts from {len(sources)} sources"))
    return {"facts": facts, "source_ids": [source.id for source in sources], "usage": [usage]}
