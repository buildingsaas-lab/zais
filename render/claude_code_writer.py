"""The scene writer that runs Claude Code headless (`claude -p`) in a one-scene project: it writes
the scene, runs the HyperFrames check, looks at its own frames and fixes what it sees.

It runs on the plan Claude Code is signed in with, never an API key (see graph/claude_code.py,
which it shares with the graph's nodes). It is fenced in: restricted mode (no user settings, hooks
or MCP servers; file tools only inside the project), and Bash only for the HyperFrames check and
snapshot.
"""

import re
import time
from pathlib import Path

from langchain_core.messages.ai import UsageMetadata

from graph.claude_code import (
    PROVIDER,
    ClaudeCode,
    ClaudeCodeFailed,
    ClaudeCodeUnavailable,
    usage_metadata,
)
from graph.prompts import load_prompt
from graph.schemas import TokenUsage
from render.hyperframes_backend import QUIET, VERSION
from render.theme import Theme
from render.writer import (
    LOOK_AT,
    SceneBrief,
    WriterFailed,
    WriterUnavailable,
    WrittenScene,
    brief_text,
    moments,
    scene_rules,
    task_text,
)

TIMEOUT_SECONDS = 25 * 60
BUDGET_USD = 4.0  # at API prices, per scene; on a plan this caps usage, not a bill


class ClaudeCodeWriter:
    def __init__(
        self,
        model: str,
        theme: Theme,
        cli: ClaudeCode | None = None,
        timeout: float = TIMEOUT_SECONDS,
        budget_usd: float = BUDGET_USD,
        hyperframes: str = VERSION,
    ) -> None:
        self.name = f"{PROVIDER}:{model}"
        self.model = model
        self.theme = theme
        self.cli = cli or ClaudeCode()
        self.timeout = timeout
        self.budget_usd = budget_usd
        self.hyperframes = f"npx hyperframes@{hyperframes}"

    async def available(self) -> str | None:
        return await self.cli.signed_in()

    async def write(self, brief: SceneBrief, project: Path, change: list[str]) -> WrittenScene:
        scene = project / "compositions" / f"{brief.id}.html"
        before = scene.read_text()
        started = time.perf_counter()
        try:
            result = await self.cli.run(
                self.arguments(brief, change), cwd=project, timeout=self.timeout, env=QUIET
            )
        except ClaudeCodeUnavailable as error:
            raise WriterUnavailable(str(error)) from error
        except ClaudeCodeFailed as error:
            raise WriterFailed(str(error)) from error
        html = scene.read_text()
        if html == before:
            raise WriterFailed("Claude Code finished without changing the scene file.")
        return WrittenScene(
            html=html,
            summary=_sentence(str(result.get("result") or "")),
            usage=_usage(self.name, usage_metadata(result.get("usage") or {})),
            seconds=round(time.perf_counter() - started, 1),
            list_price_usd=float(result.get("total_cost_usd") or 0.0),
        )

    def arguments(self, brief: SceneBrief, change: list[str]) -> list[str]:
        times = ",".join(f"{at:.2f}" for at in moments(brief.duration, LOOK_AT))
        check = f"{self.hyperframes} check --json"
        snapshot = f"{self.hyperframes} snapshot --at {times} --no-end"
        prompt = load_prompt("write_scene_agent", 1).render(
            brief=brief_text(brief),
            task=task_text(brief, change),
            id=brief.id,
            check=check,
            snapshot=snapshot,
        )
        allowed = ["Read", "Write", "Edit", "Glob", "Grep"]
        commands = [f"Bash({self.hyperframes} check:*)", f"Bash({self.hyperframes} snapshot:*)"]
        return [
            "-p",
            prompt,
            "--model",
            self.model,
            "--output-format",
            "json",
            "--restricted",
            "--tools",
            ",".join([*allowed, "Bash"]),
            "--allowedTools",
            *allowed,
            *commands,
            "--permission-mode",
            "dontAsk",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
            "--max-budget-usd",
            f"{self.budget_usd:.2f}",
            "--append-system-prompt",
            scene_rules(self.theme, brief.frame),
        ]


def _usage(name: str, usage: UsageMetadata) -> TokenUsage:
    return TokenUsage(
        model=name, input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"]
    )


# "I've written `compositions/s02.html`: a token runs…" → "A token runs…"
WROTE_FILE = re.compile(
    r"^(?:I(?:'ve| have) )?(?:written|wrote|updated|rewrote)\s+`?[\w./-]+`?\s*[:,—-]\s*", re.I
)


def _sentence(text: str, limit: int = 300) -> str:
    """The writer's reply, trimmed to its gist for the Render tab."""
    flat = WROTE_FILE.sub("", " ".join(text.split()))
    flat = flat[:1].upper() + flat[1:]
    return flat if len(flat) <= limit else flat[: limit - 1].rsplit(" ", 1)[0] + "…"
