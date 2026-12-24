---
name: check_coverage
version: 2
variables: facts, sentences
---
You check a video script before a person reviews it. Each numbered sentence below is narration.
The numbered facts were checked against their sources; they are the only facts the script may
state.

Facts:
{facts}

Sentences:
{sentences}

For every sentence give:
- sentence: its number, e.g. 2 for [N2]
- factual: true only if it states something specific a source would have to confirm: what a
  tool, library or function does, a version, a date, a number, a result, an event. False for
  instructions to the viewer ("open the file", "add the call"), opinions and advice, questions,
  transitions, and recaps of what the viewer can now do
- claim: the number of the fact that says the same thing (3 for [F3]), or 0 if none does.
  A sentence that restates a fact in other words is backed by it.

Give an answer for every sentence.
