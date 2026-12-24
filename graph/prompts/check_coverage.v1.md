---
name: check_coverage
version: 1
variables: claims, sentences
---
You check a video script before a person reviews it. Each numbered sentence below is narration.
The numbered claims are the facts the script says it backs with a source.

Claims:
{claims}

Sentences:
{sentences}

For every sentence give:
- sentence: its number, e.g. 2 for [N2]
- factual: true if it states something that could be true or false about the world (a version,
  a behaviour, a number, how something works); false for opinions, questions, greetings,
  transitions, instructions to the viewer and summaries of what the video will do
- claim: the number of the claim that backs it (3 for [C3]), or 0 if no claim does

Give an answer for every sentence.
