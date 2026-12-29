"""The scene writer that asks a chat model through its API: one call writes or changes the scene
file. It can't look at frames; the job checks what it wrote and sends the errors back.

The fallback when Claude Code can't write: it bills the API key per token (workers/budget.py).
"""

import re
import time
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from graph.prompts import load_prompt
from graph.schemas import TokenUsage
from render.theme import Theme
from render.writer import (
    SceneBrief,
    WriterFailed,
    WriterUnavailable,
    WrittenScene,
    brief_text,
    scene_rules,
    task_text,
)

HTML_BLOCK = re.compile(r"```html\s*\n(.*?)```", re.S)


class ModelSceneWriter:
    def __init__(
        self, name: str, model: BaseChatModel, theme: Theme, missing: str | None = None
    ) -> None:
        """`name` is the model's `provider:model`; `missing` says what it needs and lacks (an
        API key), so it is skipped instead of failing every scene."""
        self.name = name
        self.model = model
        self.theme = theme
        self.missing = missing

    async def available(self) -> str | None:
        return self.missing

    async def write(self, brief: SceneBrief, project: Path, change: list[str]) -> WrittenScene:
        if self.missing:
            raise WriterUnavailable(self.missing)
        scene = project / "compositions" / f"{brief.id}.html"
        current = f"\nThe scene file now:\n```html\n{scene.read_text()}\n```\n" if change else ""
        ask = load_prompt("write_scene_model", 1).render(
            brief=brief_text(brief), task=task_text(brief, change), current=current
        )
        started = time.perf_counter()
        try:
            reply = await self.model.ainvoke(
                [SystemMessage(scene_rules(self.theme, brief.frame)), HumanMessage(ask)],
                config={"run_name": brief.run_name},
            )
        except Exception as error:  # the provider's own errors: network, overload, auth
            raise WriterFailed(f"{self.name} failed: {error}") from error
        if not isinstance(reply, AIMessage):
            raise WriterFailed(f"{self.name} gave no message")
        html = scene_html(reply.text)
        if html is None:
            raise WriterFailed(f"{self.name} didn't return the scene in an html block")
        scene.write_text(html)
        usage = reply.usage_metadata or {"input_tokens": 0, "output_tokens": 0}
        return WrittenScene(
            html=html,
            summary=summary(reply.text),
            usage=TokenUsage(
                model=self.name,
                input_tokens=usage["input_tokens"],
                output_tokens=usage["output_tokens"],
            ),
            seconds=round(time.perf_counter() - started, 1),
        )


def summary(text: str, limit: int = 300) -> str:
    """The sentence before the html block: what the scene shows."""
    before = " ".join(text.split("```", 1)[0].split())
    return before if len(before) <= limit else before[: limit - 1].rsplit(" ", 1)[0] + "…"


def scene_html(text: str) -> str | None:
    """The scene file in a reply: its html block, or the reply itself if it is the file."""
    if found := HTML_BLOCK.search(text):
        return found.group(1).strip() + "\n"
    stripped = text.strip()
    return stripped + "\n" if stripped.startswith("<template") else None
