"""A scene writer for tests: each write returns the next scripted file, or raises."""

from dataclasses import dataclass, field
from pathlib import Path

from graph.schemas import TokenUsage
from render.writer import SceneBrief, WrittenScene

# A reply is a scene file (with "{id}" for the scene's id), or an exception to raise.
Reply = str | Exception


@dataclass
class ScriptedWriter:
    name: str = "claude-code:claude-opus-5-5"
    replies: list[Reply] = field(default_factory=list)
    default: str | None = None  # the reply once `replies` runs out; None means fail
    missing: str | None = None
    calls: list[tuple[str, list[str]]] = field(default_factory=list)  # (scene id, change)

    async def available(self) -> str | None:
        return self.missing

    async def write(self, brief: SceneBrief, project: Path, change: list[str]) -> WrittenScene:
        self.calls.append((brief.id, list(change)))
        reply = self.replies.pop(0) if self.replies else self.default
        if reply is None:
            raise AssertionError(f"No scripted reply left for {brief.id}")
        if isinstance(reply, Exception):
            raise reply
        html = reply.replace("{id}", brief.id)
        (project / "compositions" / f"{brief.id}.html").write_text(html)
        return WrittenScene(
            html=html,
            summary=f"Scene {brief.id} as scripted.",
            usage=TokenUsage(model=self.name, input_tokens=1000, output_tokens=500),
            seconds=60.0,
            list_price_usd=0.5,
        )
