"""Claude Code as a chat model: each call runs `claude -p` headless, on the plan Claude Code is
signed in with, never an API key.

ANTHROPIC_API_KEY is taken out of its environment (with the key set, Claude Code bills the key).
A node's call runs in an empty folder with the node's own system prompt in place of Claude Code's,
no tools, no user settings, hooks or MCP servers, and no saved session; the prompt goes on stdin.
A structured answer uses `--json-schema`, so Claude Code checks it against the schema first.
"""

import asyncio
import json
import os
import re
import shutil
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel, ConfigDict, Field, ValidationError

PROVIDER = "claude-code"
AT_ONCE = 4  # Claude Code processes at once: research asks up to 4 questions in parallel
TIMEOUT_SECONDS = 10 * 60
RETRY_AFTER_SECONDS = 10 * 60  # out of usage, and Claude Code didn't say until when
# What Claude Code says when the plan has no usage left, or it isn't signed in.
OUT_OF_USAGE = re.compile(r"usage limit|hit your limit|limit reached|rate.?limit", re.I)
SIGNED_OUT = re.compile(r"/login|not logged in|invalid api key|authentication", re.I)
RESETS_AT = re.compile(r"\|(\d{10})\b")  # "Claude AI usage limit reached|1767225600"
NOT_SIGNED_IN = "Claude Code isn't signed in: run `claude` once and sign in with your plan."


class ClaudeCodeUnavailable(Exception):
    """Claude Code can't answer now: not installed, not signed in, or the plan is out of usage."""


class ClaudeCodeFailed(Exception):
    """Claude Code ran, but this call failed."""


def plan_environment(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """This process's environment without the API key, so Claude Code uses the signed-in plan."""
    env = {key: value for key, value in os.environ.items() if key != "ANTHROPIC_API_KEY"}
    return {**env, **(extra or {})}


@dataclass
class ClaudeCode:
    """The `claude` command, shared by every call in a worker: how many run at once, and, once
    the plan is out of usage, until when not to try again."""

    command: str = "claude"
    at_once: int = AT_ONCE
    unavailable: str = ""
    retry_at: float = 0.0
    _slots: asyncio.Semaphore = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._slots = asyncio.Semaphore(self.at_once)

    async def signed_in(self) -> str | None:
        """None when Claude Code can run; else why it can't."""
        if shutil.which(self.command) is None:
            return "Claude Code isn't installed on this machine."
        code, out, _ = await _run([self.command, "auth", "status"], Path.cwd(), None, 60, {})
        try:
            status = json.loads(out)
        except json.JSONDecodeError:
            return f"Claude Code didn't say whether it is signed in (exit {code})."
        return None if status.get("loggedIn") else NOT_SIGNED_IN

    async def run(
        self,
        arguments: list[str],
        *,
        cwd: Path,
        prompt: str | None = None,
        timeout: float = TIMEOUT_SECONDS,
        env: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """Run `claude` with `arguments` (and `prompt` on stdin); its JSON result."""
        if time.time() < self.retry_at:
            raise ClaudeCodeUnavailable(self.unavailable)
        if shutil.which(self.command) is None:
            raise ClaudeCodeUnavailable("Claude Code isn't installed on this machine.")
        async with self._slots:
            code, out, err = await _run([self.command, *arguments], cwd, prompt, timeout, env)
        try:
            result = json.loads(out)
        except json.JSONDecodeError as error:
            message = (err or out)[-400:]
            self._stop_if_unavailable(message)
            raise ClaudeCodeFailed(
                f"Claude Code gave no result (exit {code}): {message}"
            ) from error
        if not isinstance(result, dict):
            raise ClaudeCodeFailed(f"Claude Code gave an unexpected result (exit {code})")
        if result.get("is_error"):
            message = str(result.get("result") or result.get("subtype") or err)[-400:]
            self._stop_if_unavailable(message)
            raise ClaudeCodeFailed(f"Claude Code failed: {message}")
        return result

    def _stop_if_unavailable(self, message: str) -> None:
        if OUT_OF_USAGE.search(message):
            reset = RESETS_AT.search(message)
            self.retry_at = int(reset.group(1)) if reset else time.time() + RETRY_AFTER_SECONDS
            until = time.strftime("%H:%M", time.localtime(self.retry_at))
            self.unavailable = f"Your Claude plan is out of usage until {until}."
            raise ClaudeCodeUnavailable(self.unavailable)
        if SIGNED_OUT.search(message):
            raise ClaudeCodeUnavailable(NOT_SIGNED_IN)


class ChatClaudeCode(BaseChatModel):
    """A chat model that answers through Claude Code (see the module docstring)."""

    model: str
    effort: str | None = None  # "low" when the node thinks less; None keeps the model's default
    cli: ClaudeCode = Field(default_factory=ClaudeCode, exclude=True)
    timeout: float = TIMEOUT_SECONDS

    model_config = ConfigDict(arbitrary_types_allowed=True)

    @property
    def _llm_type(self) -> str:
        return PROVIDER

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"model": self.model, "effort": self.effort}

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        raise NotImplementedError("Claude Code answers asynchronously: use ainvoke.")

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        schema: dict[str, Any] | None = kwargs.get("json_schema")
        system, prompt = split_messages(messages)
        with tempfile.TemporaryDirectory(prefix="zais-claude-") as folder:
            result = await self.cli.run(
                self.arguments(system, schema),
                cwd=Path(folder),
                prompt=prompt,
                timeout=self.timeout,
            )
        answer = result.get("structured_output")
        if schema is not None and answer is not None:
            content = json.dumps(answer)
        else:
            content = str(result.get("result") or "")
        message = AIMessage(
            content=content,
            usage_metadata=usage_metadata(result.get("usage") or {}),
            response_metadata={
                "model_name": self.model,
                "list_price_usd": float(result.get("total_cost_usd") or 0.0),
                "turns": result.get("num_turns"),
            },
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    def arguments(self, system: str, schema: dict[str, Any] | None) -> list[str]:
        arguments = [
            "-p",
            "--model",
            self.model,
            "--output-format",
            "json",
            "--system-prompt",
            system or "Answer the request.",
            "--tools",
            "",
            "--restricted",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
        ]
        if self.effort:
            arguments += ["--effort", self.effort]
        if schema is not None:
            arguments += ["--json-schema", json.dumps(schema)]
        return arguments

    def with_structured_output(
        self,
        schema: dict[str, Any] | type,
        *,
        include_raw: bool = False,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, dict[str, Any] | BaseModel]:
        """Answers as `schema` (a Pydantic model): `{"raw", "parsed", "parsing_error"}` with
        `include_raw`, as LangChain's own models do."""
        if not (isinstance(schema, type) and issubclass(schema, BaseModel)):
            raise TypeError("Claude Code's structured output takes a Pydantic model.")
        model: type[BaseModel] = schema

        def parse(raw: BaseMessage) -> dict[str, Any]:
            try:
                parsed = model.model_validate_json(raw.text)
            except ValidationError as error:
                return {"raw": raw, "parsed": None, "parsing_error": error}
            return {"raw": raw, "parsed": parsed, "parsing_error": None}

        answer = self.bind(json_schema=model.model_json_schema()) | RunnableLambda(parse)
        if include_raw:
            return answer
        return answer | RunnableLambda(lambda result: result["parsed"])


def split_messages(messages: list[BaseMessage]) -> tuple[str, str]:
    """The system prompt, and the rest as one prompt: a retry's earlier answer is quoted back."""
    system = "\n\n".join(m.text for m in messages if isinstance(m, SystemMessage))
    turns = [
        f"Your previous answer:\n{m.text}" if isinstance(m, AIMessage) else m.text
        for m in messages
        if not isinstance(m, SystemMessage)
    ]
    return system, "\n\n".join(turns) or "Answer."


def usage_metadata(usage: Mapping[str, Any]) -> UsageMetadata:
    """Claude Code's token counts; input counts what was read from and written to the cache."""
    read = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    input_tokens = sum(int(usage.get(key) or 0) for key in read)
    output_tokens = int(usage.get("output_tokens") or 0)
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


async def _run(
    command: list[str],
    cwd: Path,
    prompt: str | None,
    timeout: float,
    env: Mapping[str, str] | None,
) -> tuple[int, str, str]:
    process = await asyncio.create_subprocess_exec(
        *command,
        cwd=cwd,
        env=plan_environment(env),
        stdin=asyncio.subprocess.DEVNULL if prompt is None else asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(
            process.communicate(None if prompt is None else prompt.encode()), timeout
        )
    except TimeoutError as error:
        await _kill(process)
        raise ClaudeCodeFailed(f"Claude Code took longer than {timeout / 60:.0f} min") from error
    except asyncio.CancelledError:
        await _kill(process)  # a cancelled job stops its Claude Code calls too
        raise
    return process.returncode or 0, out.decode(errors="replace"), err.decode(errors="replace")


async def _kill(process: asyncio.subprocess.Process) -> None:
    if process.returncode is None:
        process.kill()
        await process.wait()
