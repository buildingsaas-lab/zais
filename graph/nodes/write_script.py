"""Node: write the script one outline section at a time, from the topic's supported facts.

Asked to revise, it rewrites each section from the reviewer's current draft and note.
"""

import re
from collections.abc import Callable

from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from api.schemas.jobs import LogEvent, ProgressEvent
from graph.llm import StructuredOutputError, ask_structured
from graph.prompts import load_prompt
from graph.schemas import (
    DraftScene,
    SceneClaim,
    ScriptFact,
    ScriptScene,
    ScriptSection,
    TokenUsage,
)
from graph.script_text import number_facts, words
from graph.state import ScriptContext, ScriptState, ScriptUpdate
from graph.tracing import run_name

NODE = "write_script"
PROMPT = load_prompt("write_section", version=2)
THINK = False  # the media spike: 1.7× the time with no gain for the script writer
WORDS_PER_MINUTE = 150
SCENE_WORDS = (30, 160)
HEADLINE_WORDS = 6
# Read aloud, these come out as "slash", "caret"…: the writer must spell things out instead.
UNSPOKEN = re.compile(r"[/^()\[\]=<>]")
UNSPOKEN_WORD = re.compile(r"\S*[/^()\[\]=<>]\S*")
# The progress bar's share for writing; checking coverage takes the rest.
WRITING_SHARE = 0.8


def section_rules(
    facts: int, target_words: int, revising: bool = False
) -> Callable[[ScriptSection], str | None]:
    """What the schema can't check: lengths, spoken form and fact numbers. A revision
    may be asked to cut, so it has no minimum length for the section."""

    def check(section: ScriptSection) -> str | None:
        problems = []
        for n, scene in enumerate(section.scenes, start=1):
            count = words(scene.narration)
            if not SCENE_WORDS[0] <= count <= SCENE_WORDS[1]:
                problems.append(
                    f"scene {n} has {count} words, needs {SCENE_WORDS[0]} to {SCENE_WORDS[1]}"
                )
            if found := UNSPOKEN_WORD.findall(scene.narration):
                quoted = ", ".join(f'"{word}"' for word in dict.fromkeys(found))
                problems.append(f"scene {n} narration has symbols a voice can't say: {quoted}")
            if words(scene.on_screen_text) > HEADLINE_WORDS:
                problems.append(f"scene {n} on_screen_text is over {HEADLINE_WORDS} words")
            if unknown := sorted({c.fact for c in scene.claims if c.fact > facts}):
                problems.append(
                    f"scene {n} cites [F{unknown[0]}], but there are only {facts} facts"
                )
        total = sum(words(scene.narration) for scene in section.scenes)
        if not revising and total < target_words // 2:
            problems.append(f"the section has {total} words, needs about {target_words}")
        return "; ".join(problems) or None

    return check


def requested_changes(note: str, draft: list[ScriptScene]) -> str:
    """For a revision: the reviewer's current draft of this section, then their note. It goes
    last in the prompt, so a small model acts on it instead of copying the draft."""
    if not note:
        return ""
    current = "\n\n".join(f"{scene.title}: {scene.narration}" for scene in draft)
    return (
        "This is a revision. The reviewer's current draft of this section, with their own edits:\n"
        f"{current or '(none)'}\n\n"
        f"The reviewer asked: {note}\n"
        "Rewrite the section so it does what they asked wherever it applies here. Anything they "
        "asked to cut must not appear again, even reworded. Keep the rest of their draft, "
        "including their edits."
    )


def to_scene(section: str, draft: DraftScene, facts: list[ScriptFact]) -> ScriptScene:
    claims = [
        SceneClaim(text=claim.text, source_id=facts[claim.fact - 1].source_id)
        for claim in draft.claims
    ]
    return ScriptScene(
        section=section,
        title=draft.title,
        narration=draft.narration.strip(),
        on_screen_text=draft.on_screen_text,
        visual=draft.visual,
        claims=claims,
    )


async def write_script(state: ScriptState, runtime: Runtime[ScriptContext]) -> ScriptUpdate:
    video, facts = state["video"], state["facts"]
    models, send = runtime.context.models, runtime.stream_writer
    note, current = state.get("changes", ""), state.get("scenes", [])
    sections = video.outline
    target = round(video.target_minutes * WORDS_PER_MINUTE / len(sections))
    doing = "Revising" if note else "Writing"
    send(LogEvent(title=f"{doing} {len(sections)} sections, ~{target} words each"))

    scenes: list[ScriptScene] = []
    usage: list[TokenUsage] = []
    kept: list[int] = []  # sections a revision couldn't rewrite
    for number, section in enumerate(sections, start=1):
        previous = scenes[-1].narration if scenes else "(nothing: this is the first section)"
        prompt = PROMPT.render(
            style_guide=runtime.context.style_guide,
            topic_title=video.topic_title,
            video_title=video.title,
            audience=video.audience,
            outcomes="; ".join(video.outcomes),
            outline="; ".join(sections),
            section=section,
            section_number=number,
            sections=len(sections),
            words=target,
            facts=number_facts(facts),
            covered="; ".join(scene.title for scene in scenes) or "(none yet)",
            previous=previous,
            changes=requested_changes(note, [s for s in current if s.section == section]),
        )
        draft = [s for s in current if s.section == section]
        try:
            written, used = await ask_structured(
                models.structured(NODE, ScriptSection, think=THINK),
                ScriptSection,
                [HumanMessage(prompt)],
                model_name=models.model_name(NODE),
                run_name=run_name(video.topic_id, video.video_id, f"{NODE}:{number}"),
                check=section_rules(len(facts), target, revising=bool(note)),
            )
        except StructuredOutputError as error:
            if not note:
                raise  # a first draft has nothing to fall back on: the job fails, with the reason
            # A revision keeps the reviewer's draft of this section rather than losing it.
            scenes += draft
            usage.append(error.usage)
            kept.append(number)
            send(LogEvent(title=f"Section {number} of {len(sections)} kept as it was: {error}"))
            continue
        scenes += [to_scene(section, scene, facts) for scene in written.scenes]
        usage.append(used)
        send(LogEvent(title=f"Section {number} of {len(sections)}: {section}"))
        send(ProgressEvent(value=WRITING_SHARE * number / len(sections)))
    which = ", ".join(map(str, kept))
    review_note = f"Couldn't revise section {which}; it's as you left it: edit it yourself"
    review_note = review_note if kept else ""
    return {"scenes": scenes, "changes": "", "review_note": review_note, "usage": usage}
