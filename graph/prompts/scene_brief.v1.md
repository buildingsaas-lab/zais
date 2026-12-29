---
name: scene_brief
version: 1
variables: video_title, topic_title, number, count, section, headline, previous, next, suggested, id, duration, narration, facts, words, note
---
Video: "{video_title}", from the topic "{topic_title}".
Scene {number} of {count}. Section: "{section}". Headline: "{headline}".
The scene before: {previous}. The scene after: {next}.
The script writer suggested: {suggested}.
Composition id: {id}. Duration: {duration} s.

Narration (heard over the scene):
{narration}

Facts the narration states:
{facts}

Word timings (scene time, seconds; word@start):
{words}

Direction from the creator: {note}
