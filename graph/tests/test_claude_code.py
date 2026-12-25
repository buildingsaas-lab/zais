"""Claude Code as a node's model, against a fake `claude` that never calls Claude."""

import json
import os
import stat
import sys
import time
from pathlib import Path
from typing import Any, Literal

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel

from graph.claude_code import (
    ChatClaudeCode,
    ClaudeCode,
    ClaudeCodeUnavailable,
    plan_environment,
    split_messages,
)
from graph.llm import ConfiguredModels, StructuredModel, ask_structured

pytestmark = pytest.mark.anyio

# Stands in for `claude -p`: records each call (arguments, stdin, folder, whether it saw the API
# key) to FAKE_CLAUDE_RECORD, then answers as FAKE_CLAUDE says: "answer", "invalid" (then a
# valid one), "limit", "signed-out" or "error".
FAKE_CLAUDE = """#!{python}
import json, os, sys
from pathlib import Path
record = Path(os.environ["FAKE_CLAUDE_RECORD"])
calls = json.loads(record.read_text()) if record.exists() else []
calls.append({{
    "argv": sys.argv[1:],
    "stdin": sys.stdin.read(),
    "cwd": os.getcwd(),
    "key": "ANTHROPIC_API_KEY" in os.environ,
}})
record.write_text(json.dumps(calls))
mode = os.environ.get("FAKE_CLAUDE", "answer")
if mode == "invalid" and len(calls) > 1:
    mode = "answer"
usage = {{"input_tokens": 3, "cache_creation_input_tokens": 1000, "output_tokens": 40}}
single = {{"verdict": "single", "reason": "One idea."}}
results = {{
    "answer": {{"is_error": False, "structured_output": single, "result": "", "usage": usage,
        "total_cost_usd": 0.01, "num_turns": 2}},
    "invalid": {{"is_error": False, "structured_output": {{"verdict": "many"}}, "usage": usage}},
    "limit": {{"is_error": True, "result": "Claude AI usage limit reached|{reset}"}},
    "signed-out": {{"is_error": True, "result": "Invalid API key · Please run /login"}},
    "error": {{"is_error": True, "result": "Something broke."}},
}}
print(json.dumps(results[mode]))
"""


class Verdict(BaseModel):
    verdict: Literal["single", "series"]
    reason: str


class FakeApi(ConfiguredModels):
    """The API stands in as one canned answer, so the fallback needs no network."""

    def _structured(
        self, provider: str, model: str, schema: type[BaseModel], think: bool
    ) -> StructuredModel:
        if provider != "anthropic":
            return super()._structured(provider, model, schema, think)
        raw = AIMessage(
            "{}", usage_metadata={"input_tokens": 7, "output_tokens": 5, "total_tokens": 12}
        )
        answer = Verdict(verdict="series", reason="From the API.")
        return RunnableLambda(lambda _: {"raw": raw, "parsed": answer, "parsing_error": None})


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "calls.json"
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(path))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    return path


@pytest.fixture
def cli(tmp_path: Path) -> ClaudeCode:
    script = tmp_path / "claude"
    reset = int(time.time()) + 3600
    script.write_text(FAKE_CLAUDE.format(python=sys.executable, reset=reset))
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return ClaudeCode(str(script))


def calls(record: Path) -> list[dict[str, Any]]:
    return list(json.loads(record.read_text())) if record.exists() else []


async def ask(models: ConfiguredModels) -> tuple[Verdict, Any]:
    return await ask_structured(
        models.structured("assess_topic", Verdict, think=False),
        Verdict,
        [SystemMessage("You size topics."), HumanMessage("Topic: interrupts")],
        model_name=models.model_name("assess_topic"),
        run_name="t/-/assess_topic",
    )


def models(cli: ClaudeCode, fallback: str = "anthropic") -> ConfiguredModels:
    by_node = {"assess_topic": "claude-code:claude-sonnet-5-5"}
    return FakeApi(by_node=by_node, claude_code=cli, claude_code_fallback=fallback)


async def test_a_node_answers_through_claude_code_on_the_plan(
    cli: ClaudeCode, record: Path
) -> None:
    answer, usage = await ask(models(cli))

    assert answer == Verdict(verdict="single", reason="One idea.")
    assert usage.model == "claude-code:claude-sonnet-5-5"  # priced at $0: the plan
    assert (usage.input_tokens, usage.output_tokens) == (1003, 40)
    [call] = calls(record)
    argv = call["argv"]
    assert argv[argv.index("--system-prompt") + 1] == "You size topics."
    assert argv[argv.index("--tools") + 1] == ""  # no tools at all
    assert "--restricted" in argv and "--strict-mcp-config" in argv
    assert "--no-session-persistence" in argv
    assert argv[argv.index("--effort") + 1] == "low"  # the node doesn't think
    schema = json.loads(argv[argv.index("--json-schema") + 1])
    assert schema["required"] == ["verdict", "reason"]
    assert call["stdin"] == "Topic: interrupts"
    assert call["key"] is False  # the API key never reaches Claude Code
    assert not (Path(call["cwd"]) / "CLAUDE.md").exists() and call["cwd"] != os.getcwd()


async def test_a_thinking_node_keeps_the_models_own_effort(cli: ClaudeCode, record: Path) -> None:
    model = ChatClaudeCode(model="claude-opus-5-5", effort=None, cli=cli)

    await model.ainvoke([HumanMessage("Write the script")])

    assert "--effort" not in calls(record)[0]["argv"]


async def test_an_invalid_answer_goes_back_with_the_error_and_the_answer(
    cli: ClaudeCode, record: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE", "invalid")

    answer, _ = await ask(models(cli))

    assert answer.verdict == "single"
    retry = calls(record)[1]["stdin"]
    assert retry.startswith("Topic: interrupts\n\nYour previous answer:\n")
    assert "That answer was invalid" in retry


@pytest.mark.parametrize("mode", ["limit", "signed-out"])
async def test_without_claude_code_the_node_falls_back_to_the_api(
    cli: ClaudeCode, record: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE", mode)

    answer, usage = await ask(models(cli))

    assert answer.reason == "From the API."
    assert usage.model == "anthropic:claude-sonnet-5-5"  # priced as the API, not the plan
    assert (usage.input_tokens, usage.output_tokens) == (7, 5)


async def test_out_of_usage_skips_claude_code_until_the_plan_resets(
    cli: ClaudeCode, record: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE", "limit")
    configured = models(cli)

    await ask(configured)
    await ask(configured)

    assert len(calls(record)) == 1  # the second ask went straight to the API
    assert cli.retry_at > time.time() and "out of usage until" in cli.unavailable


async def test_with_no_fallback_the_node_fails_with_why(
    cli: ClaudeCode, record: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE", "limit")

    with pytest.raises(ClaudeCodeUnavailable, match="out of usage"):
        await ask(models(cli, fallback=""))


def test_the_plan_environment_drops_only_the_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("PATH_MARKER", "kept")

    env = plan_environment({"EXTRA": "1"})

    assert "ANTHROPIC_API_KEY" not in env and env["PATH_MARKER"] == "kept" and env["EXTRA"] == "1"


def test_a_conversation_becomes_a_system_prompt_and_one_prompt() -> None:
    system, prompt = split_messages(
        [SystemMessage("Rules"), HumanMessage("Ask"), AIMessage("Wrong"), HumanMessage("Again")]
    )

    assert system == "Rules"
    assert prompt == "Ask\n\nYour previous answer:\nWrong\n\nAgain"
