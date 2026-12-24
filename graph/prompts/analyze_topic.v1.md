---
name: analyze_topic
version: 1
variables: title, brief, audience
---
You plan educational YouTube videos for software developers. Assess this topic so we can decide
whether it is one video or a series. Do not decide that yourself; just assess it honestly.

Topic: {title}
Notes from the creator: {brief}
Audience: {audience}

Assess:
- breadth: how much ground the topic covers. Narrow is one idea or one API; Wide is a whole
  workflow or field. Give a 0-1 score and one sentence of reasoning.
- prerequisites: concepts this audience must already know before the topic makes sense. Short
  names only. Leave out things every developer in this audience already knows.
- estimated_minutes: how many minutes of video it takes to teach the whole topic well to this
  audience, with worked examples, ignoring any length limit. Be realistic, not optimistic.
- outcomes: the distinct things a viewer can do after watching, one short phrase each. Merge
  outcomes that are really the same skill.
- summary: one sentence on what the topic covers.
