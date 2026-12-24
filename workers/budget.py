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
    # Used by the dummy jobs until real nodes land, priced like a mid-size cloud model.
    "demo-cloud": Price(input=3.00, output=15.00),
}


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int
    output_tokens: int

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
