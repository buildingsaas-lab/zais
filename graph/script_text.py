"""Text helpers the script nodes share: words, sentences and numbered facts for prompts."""

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # graph.schemas uses these helpers
    from graph.schemas import ScriptFact

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def words(text: str) -> int:
    return len(text.split())


def sentences(narration: str) -> list[str]:
    return [s.strip() for s in SENTENCE_END.split(narration) if s.strip()]


def drop_repeats(narrations: list[str]) -> list[str]:
    """Each narration without the sentences (over 3 words) already said in an earlier one or
    earlier in itself: small models loop on a catchphrase, and asking again doesn't stop them."""
    said: set[str] = set()
    kept = []
    for text in narrations:
        fresh = []
        for sentence in sentences(text):
            key = sentence.lower()
            if words(sentence) > 3 and key in said:
                continue
            said.add(key)
            fresh.append(sentence)
        kept.append(" ".join(fresh))
    return kept


def number_facts(facts: "list[ScriptFact]") -> str:
    return "\n".join(f"[F{n}] {fact.claim}" for n, fact in enumerate(facts, start=1)) or "(none)"
