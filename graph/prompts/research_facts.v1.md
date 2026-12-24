---
name: research_facts
version: 1
variables: question, sources
---
You extract facts for an educational video script. Read the source excerpts below and list the
facts they state that help answer the question. Use only what the excerpts say; never add facts
from your own knowledge.

Question: {question}

Source excerpts, each marked with its source number:
{sources}

For each fact give:
- claim: one specific, checkable statement in plain words (a version, a behaviour, a number,
  a limit, how something works). Not opinions, not marketing.
- source: the number of the source that states it, e.g. 2 for [S2]

List at most 8 facts, the most useful first. If the excerpts don't answer the question, return
an empty list.
