"""Node: write the script one outline section at a time, from the topic's supported facts. A
short is one section, written from its plan: from the long script's narration it comes from, or,
for a stand-alone short (a shorts-only topic), from the facts alone.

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
    ShortIdea,
    TokenUsage,
    VideoInput,
)
from graph.script_text import number_facts, words
from graph.state import ScriptContext, ScriptState, ScriptUpdate
from graph.tracing import run_name

NODE = "write_script"
PROMPT = load_prompt("write_section", version=2)
SHORT_PROMPT = load_prompt("write_short", version=2)
THINK = False  # the media spike: 1.7× the time with no gain for the script writer
WORDS_PER_MINUTE = 150
SCENE_WORDS = (30, 160)
# A short: about 25 to 60 seconds at WORDS_PER_MINUTE, in 2 to 4 short scenes.
SHORT_WORDS = (60, 150)
SHORT_SCENE_WORDS = (10, 60)
SHORT_SECTION = "Short"
HEADLINE_WORDS = 6
# Read aloud, these come out as "slash", "caret"…: the writer must spell things out instead.
UNSPOKEN = re.compile(r"[/^()\[\]=<>]")
UNSPOKEN_WORD = re.compile(r"\S*[/^()\[\]=<>]\S*")
# The progress bar's share for writing; checking coverage takes the rest.
WRITING_SHARE = 0.8


def section_rules(
    facts: int,
    target_words: int,
    revising: bool = False,
    scene_words: tuple[int, int] = SCENE_WORDS,
    most_words: int | None = None,
) -> Callable[[ScriptSection], str | None]:
    """What the schema can't check: lengths, spoken form and fact numbers. A revision
    may be asked to cut, so it has no minimum length for the section."""
    fewest, most = scene_words

    def check(section: ScriptSection) -> str | None:
        problems = []
        for n, scene in enumerate(section.scenes, start=1):
            count = words(scene.narration)
            if not fewest <= count <= most:
                problems.append(f"scene {n} has {count} words, needs {fewest} to {most}")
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
        if most_words is not None and total > most_words:
            problems.append(f"the narration has {total} words, at most {most_words}")
        return "; ".join(problems) or None

    return check


def short_rules(facts: int, revising: bool = False) -> Callable[[ScriptSection], str | None]:
    """A short's limits: 2 to 4 short scenes, 60 to 150 words in all (about 25 to 60 seconds)."""
    rules = section_rules(
        facts,
        target_words=SHORT_WORDS[0] * 2,  # its minimum is half the target
        revising=revising,
        scene_words=SHORT_SCENE_WORDS,
        most_words=SHORT_WORDS[1],
    )

    def check(section: ScriptSection) -> str | None:
        few = "a short has 2 to 4 scenes, not 1" if len(section.scenes) < 2 else None
        return "; ".join(filter(None, [rules(section), few])) or None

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
    if video.short is not None:
        return await write_short(state, runtime, video.short)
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


async def write_short(
    state: ScriptState, runtime: Runtime[ScriptContext], short: ShortIdea
) -> ScriptUpdate:
    """A short's script: one section of 2 to 4 scenes, opening on its hook."""
    video, facts = state["video"], state["facts"]
    models, send = runtime.context.models, runtime.stream_writer
    note, current = state.get("changes", ""), state.get("scenes", [])
    send(LogEvent(title=f"{'Revising' if note else 'Writing'} the short: {short.title}"))
    try:
        written, used = await ask_structured(
            models.structured(NODE, ScriptSection, think=THINK),
            ScriptSection,
            [
                HumanMessage(
                    short_prompt(video, short, facts, runtime.context.style_guide, note, current)
                )
            ],
            model_name=models.model_name(NODE),
            run_name=run_name(video.topic_id, video.video_id, NODE),
            check=short_rules(len(facts), revising=bool(note)),
        )
    except StructuredOutputError as error:
        if not note:
            raise  # a first draft has nothing to fall back on
        review = f"Couldn't revise the short; it's as you left it: edit it yourself ({error})"
        send(LogEvent(title=review))
        return {"scenes": current, "changes": "", "review_note": review, "usage": [error.usage]}
    send(ProgressEvent(value=WRITING_SHARE))
    scenes = [to_scene(SHORT_SECTION, scene, facts) for scene in written.scenes]
    return {"scenes": scenes, "changes": "", "review_note": "", "usage": [used]}


def short_prompt(
    video: VideoInput,
    short: ShortIdea,
    facts: list[ScriptFact],
    style_guide: str,
    note: str,
    current: list[ScriptScene],
) -> str:
    return SHORT_PROMPT.render(
        style_guide=style_guide,
        origin=short_origin(video),
        audience=video.audience,
        title=short.title,
        hook=short.hook,
        idea=short.idea,
        why=short.why,
        facts=number_facts(facts),
        ending=short_ending(video),
        changes=requested_changes(note, current),
    )


def short_origin(video: VideoInput) -> str:
    """Where a short comes from: its long video and the narration it reuses, or nothing else."""
    if video.stand_alone:
        return (
            f"It stands on its own: there is no long video. Topic: {video.topic_title}. Explain "
            "the idea fully here, from the facts below."
        )
    excerpt = "\n\n".join(video.excerpt) or "(none)"
    return (
        f'It comes from the YouTube video "{video.title}" (series: {video.topic_title}).\n\n'
        "The video's narration it comes from. Reuse its explanation, not its wording, and nothing "
        f"that points to other parts of the video:\n{excerpt}"
    )


def short_ending(video: VideoInput) -> str:
    if video.stand_alone:
        return "End on a line that lands the idea. Don't point to a longer video: there isn't one."
    return (
        "End on a line that lands the idea, then say in a few words that the full video is on "
        "the channel."
    )
