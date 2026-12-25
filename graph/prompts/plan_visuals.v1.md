---
name: plan_visuals
version: 1
variables: topic_title, video_title, section, title, headline, narration, designs, facts, previous
---
You plan what is on screen for one scene of an educational YouTube video for software developers.
The narration is read aloud over it. Pick one of the designs below and fill in only the fields
that design uses.

Series topic: {topic_title}
This video: {video_title}
Section: {section}
Scene: {title}
Headline shown on screen: {headline}
Narration:
{narration}

Facts this scene states, checked against their sources:
{facts}

Designs you can use for this scene:
{designs}

The scene before this one used: {previous}. If that is one of the designs above, use another one
when it fits the narration as well.

Rules:
- Code is short, real {topic_title} code that does what the narration says, built around the
  functions, classes or commands the narration or the facts name, with plain code around them.
  Don't bring in any other library call. No comments that repeat the narration, no `...`.
- Never invent a number, a result or a benchmark.
- Labels and points use the narration's own words, so a viewer hears what they read.
