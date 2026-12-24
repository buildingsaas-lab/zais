---
name: fact_check
version: 1
variables: claims
---
You check facts for an educational video. Each fact below comes with excerpts from the source it
was taken from. Judge every fact only by its own excerpts, not by what you know.

{claims}

For each fact give:
- fact: its number, e.g. 2 for [F2]
- verdict:
  - supported: the excerpts clearly state it
  - disputed: the excerpts contradict it
  - unsourced: the excerpts don't say it either way
- reason: one short sentence on why

Give a verdict for every fact.
