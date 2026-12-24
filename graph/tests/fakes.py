"""A scripted stand-in for the models: no network, no cost (CLAUDE.md: test nodes with fakes)."""

from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel, ValidationError

from graph.llm import StructuredModel


@dataclass
class ScriptedModels:
    """Answers each call with the next scripted reply: a model, or raw text (maybe invalid)."""

    replies: list[BaseModel | str]
    model: str = "scripted"
    tokens_per_reply: tuple[int, int] = (100, 50)
    calls: list[list[BaseMessage]] = field(default_factory=list)
    unloaded: int = 0

    def model_name(self, node: str) -> str:
        return self.model

    def structured(self, node: str, schema: type[BaseModel], *, think: bool) -> StructuredModel:
        async def answer(messages: list[BaseMessage]) -> dict[str, Any]:
            self.calls.append(list(messages))
            reply = self.replies.pop(0)
            text = reply if isinstance(reply, str) else reply.model_dump_json()
            input_tokens, output_tokens = self.tokens_per_reply
            raw = AIMessage(
                content=text,
                usage_metadata={
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": input_tokens + output_tokens,
                },
            )
            try:
                return {
                    "raw": raw,
                    "parsed": schema.model_validate_json(text),
                    "parsing_error": None,
                }
            except ValidationError as error:
                return {"raw": raw, "parsed": None, "parsing_error": error}

        return RunnableLambda(answer)

    async def unload(self) -> None:
        self.unloaded += 1
