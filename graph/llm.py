"""Chat models per node, and structured answers that are validated and retried.

Which model a node uses comes from config (`MODEL_ANALYZE`, ...), as `provider:model`:
`claude-code:claude-opus-5-5` (Claude Code on its signed-in plan, graph/claude_code.py),
`anthropic:claude-opus-5-5` (the API) or `ollama:qwen3:8b` (local). Nodes ask for a model by node
name and never name one themselves. A Claude Code node falls back to the same model through
`claude_code_fallback` (the API) while Claude Code can't answer.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

import ollama
from langchain.chat_models import init_chat_model
from langchain.embeddings import init_embeddings
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel

from graph.claude_code import PROVIDER as CLAUDE_CODE
from graph.claude_code import ChatClaudeCode, ClaudeCode, ClaudeCodeUnavailable
from graph.schemas import TokenUsage

# A model wrapped by `with_structured_output(..., include_raw=True)`:
# it answers {"raw": AIMessage, "parsed": Schema | None, "parsing_error": Exception | None}.
StructuredModel = Runnable[LanguageModelInput, dict[str, Any]]

MAX_RETRIES = 2
# Ollama's context window, in tokens. Research prompts quote sources, which the default cuts off.
OLLAMA_CONTEXT = 8192
# Most tokens one Claude answer may use, its thinking included. Our answers are short JSON; the
# default (the model's 128K maximum) would need streaming.
CLAUDE_MAX_TOKENS = 16_000
# A scene file is long: a chat answer gets this much room, and streams so it doesn't time out.
LONG_ANSWER_TOKENS = 32_000
# Set on an answer's message by the fallback, so its tokens are priced as the model that answered.
ANSWERED_BY = "answered_by"


class StructuredOutputError(Exception):
    """The model didn't produce a valid answer, even after retries. `usage` is what the tries
    cost, so a caller that carries on can still count it."""

    def __init__(self, message: str, usage: TokenUsage) -> None:
        super().__init__(message)
        self.usage = usage


class Models(Protocol):
    """Gives each node its configured model. Tests pass a scripted stand-in."""

    def model_name(self, node: str) -> str: ...

    def structured(self, node: str, schema: type[BaseModel], *, think: bool) -> StructuredModel: ...

    async def unload(self) -> None:
        """Free the models' memory, e.g. before a render."""
        ...


@dataclass(frozen=True)
class ConfiguredModels:
    """Models from config: `by_node` maps a node to `provider:model`; `embed` embeds sources.
    `anthropic_api_key` is for Claude models; empty means the SDK reads ANTHROPIC_API_KEY.
    `claude_code_fallback` is the provider a Claude Code node uses while Claude Code can't answer
    (empty: none, the node fails); `claude_code` is the `claude` command every call shares."""

    by_node: dict[str, str]
    embed: str = "ollama:qwen3-embedding:0.6b"
    ollama_url: str = "http://localhost:11434"
    anthropic_api_key: str = field(default="", repr=False)
    claude_code_fallback: str = "anthropic"
    claude_code: ClaudeCode = field(default_factory=ClaudeCode, repr=False, compare=False)

    def model_name(self, node: str) -> str:
        return self.by_node[node]

    def structured(self, node: str, schema: type[BaseModel], *, think: bool) -> StructuredModel:
        provider, _, model = self.model_name(node).partition(":")
        answer = self._structured(provider, model, schema, think)
        if provider != CLAUDE_CODE or not self.claude_code_fallback:
            return answer
        fallback = self._structured(self.claude_code_fallback, model, schema, think)
        named = f"{self.claude_code_fallback}:{model}"
        return cast(
            StructuredModel,
            answer.with_fallbacks(
                [fallback | RunnableLambda(lambda result: _answered_by(result, named))],
                exceptions_to_handle=(ClaudeCodeUnavailable,),
            ),
        )

    def _structured(
        self, provider: str, model: str, schema: type[BaseModel], think: bool
    ) -> StructuredModel:
        chat = self._chat(provider, model, think)
        return cast(
            StructuredModel,
            chat.with_structured_output(schema, method="json_schema", include_raw=True),
        )

    def _chat(self, provider: str, model: str, think: bool) -> BaseChatModel:
        if provider == CLAUDE_CODE:
            effort = None if think else "low"
            return ChatClaudeCode(model=model, effort=effort, cli=self.claude_code)
        options = self._options(provider, think)
        return cast(BaseChatModel, init_chat_model(model, model_provider=provider, **options))

    def chat(self, node: str, *, think: bool) -> BaseChatModel:
        """The node's model for a long free-text answer (a scene file), not structured output."""
        provider, _, model = self.model_name(node).partition(":")
        if provider == CLAUDE_CODE:
            return self._chat(provider, model, think)
        options = self._options(provider, think)
        if provider == "anthropic":
            options |= {"max_tokens": LONG_ANSWER_TOKENS, "streaming": True}
        if provider == "ollama":
            options["num_ctx"] = LONG_ANSWER_TOKENS
        return cast(BaseChatModel, init_chat_model(model, model_provider=provider, **options))

    def _options(self, provider: str, think: bool) -> dict[str, Any]:
        if provider == "ollama":
            return {
                "temperature": 0,
                "base_url": self.ollama_url,
                "reasoning": think,
                "num_ctx": OLLAMA_CONTEXT,
            }
        if provider == "anthropic":
            # Current Claude models always think and refuse sampling settings like temperature:
            # effort sets how much they think, so "thinking off" is the lowest effort.
            options: dict[str, Any] = {"max_tokens": CLAUDE_MAX_TOKENS}
            if not think:
                options["reasoning_effort"] = "low"
            if self.anthropic_api_key:
                options["api_key"] = self.anthropic_api_key
            return options
        return {"temperature": 0}

    def embeddings(self) -> Embeddings:
        provider, _, model = self.embed.partition(":")
        options = {"base_url": self.ollama_url} if provider == "ollama" else {}
        return init_embeddings(model, provider=provider, **options)

    async def unload(self) -> None:
        """Free memory before media work: CLAUDE.md runs one local model at a time."""
        client = ollama.AsyncClient(host=self.ollama_url)
        for spec in {*self.by_node.values(), self.embed}:
            provider, _, model = spec.partition(":")
            if provider == "ollama":
                await client.generate(model=model, prompt="", keep_alive=0)


def _answered_by(result: dict[str, Any], model_name: str) -> dict[str, Any]:
    cast(AIMessage, result["raw"]).response_metadata[ANSWERED_BY] = model_name
    return result


def _usage(model_name: str, message: AIMessage) -> TokenUsage:
    usage = message.usage_metadata or {"input_tokens": 0, "output_tokens": 0}
    return TokenUsage(
        model=message.response_metadata.get(ANSWERED_BY, model_name),
        input_tokens=usage["input_tokens"],
        output_tokens=usage["output_tokens"],
    )


def _add(total: TokenUsage, more: TokenUsage) -> TokenUsage:
    """Both tries' tokens, priced as the model that answered last (the API, once it steps in)."""
    return total.model_copy(
        update={
            "model": more.model,
            "input_tokens": total.input_tokens + more.input_tokens,
            "output_tokens": total.output_tokens + more.output_tokens,
        }
    )


async def ask_structured[Schema: BaseModel](
    model: StructuredModel,
    schema: type[Schema],
    messages: Sequence[BaseMessage],
    *,
    model_name: str,
    run_name: str,
    check: Callable[[Schema], str | None] | None = None,
) -> tuple[Schema, TokenUsage]:
    """Ask for an answer matching `schema`; on an invalid one, say why and ask again (≤ 2 times).

    `check` catches answers that match the schema but are still wrong (e.g. the wrong number of
    videos): it returns what is wrong, or None. Returns the answer and every attempt's tokens.
    """
    conversation = list(messages)
    total = TokenUsage(model=model_name)
    named = model.with_config(run_name=run_name)
    error: object = None
    for attempt in range(MAX_RETRIES + 1):
        result = await named.ainvoke(conversation)
        raw = cast(AIMessage, result["raw"])
        total = _add(total, _usage(model_name, raw))
        parsed = result["parsed"]
        if isinstance(parsed, schema):
            error = check(parsed) if check else None
            if error is None:
                return parsed, total
        else:
            error = result["parsing_error"] or "The answer did not match the schema."
        if attempt < MAX_RETRIES:
            conversation += [raw, HumanMessage(f"That answer was invalid: {error}\nAnswer again.")]
    raise StructuredOutputError(
        f"No valid {schema.__name__} after {MAX_RETRIES + 1} tries: {error}", usage=total
    )
