"""What model calls cost. Every model a job uses must be priced here, so nothing runs unpriced."""

from collections.abc import Sequence
from dataclasses import dataclass

from graph.schemas import TokenUsage


@dataclass(frozen=True)
class Price:
    """Dollars per million tokens."""

    input: float
    output: float


PRICES: dict[str, Price] = {
    # Keys are the `provider:model` names from config (MODEL_ANALYZE, ...).
    "ollama:qwen3:8b": Price(input=0, output=0),  # local
    # Claude, list prices; output includes thinking tokens.
    "anthropic:claude-opus-5-5": Price(input=4.00, output=20.00),
    "anthropic:claude-sonnet-5-5": Price(input=2.00, output=10.00),
    "anthropic:claude-haiku-5-5": Price(input=0.10, output=0.50),  # prompts up to 100K tokens
    # Claude Code on its signed-in plan: the plan's usage, not a bill per token.
    "claude-code:claude-opus-5-5": Price(input=0, output=0),
    "claude-code:claude-sonnet-5-5": Price(input=0, output=0),
    # Used by the dummy jobs until real nodes land, priced like a mid-size cloud model.
    "demo-cloud": Price(input=3.00, output=15.00),
}


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int
    output_tokens: int

    @classmethod
    def by_model(cls, usages: Sequence[TokenUsage]) -> list["Usage"]:
        """Tokens added up per model, for a step that used more than one."""
        models = dict.fromkeys(usage.model for usage in usages)
        return [
            total
            for model in models
            if (total := cls.total([u for u in usages if u.model == model])) is not None
        ]

    @classmethod
    def total(cls, usages: Sequence[TokenUsage]) -> "Usage | None":
        """All the tokens a graph node used: some nodes make several LLM calls (one model)."""
        if not usages:
            return None
        return cls(
            usages[0].model,
            sum(usage.input_tokens for usage in usages),
            sum(usage.output_tokens for usage in usages),
        )

    @property
    def cost_usd(self) -> float:
        price = PRICES[self.model]  # KeyError: add the model's price above
        return (self.input_tokens * price.input + self.output_tokens * price.output) / 1_000_000
