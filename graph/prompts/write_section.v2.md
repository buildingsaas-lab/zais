---
name: write_section
version: 2
variables: style_guide, topic_title, video_title, audience, outcomes, outline, section, section_number, sections, words, facts, covered, previous, changes
---
You write the narration for one section of an educational YouTube video for software developers.
It is read aloud by a voiceover, so write for the ear, following this style guide:

{style_guide}

Series topic: {topic_title}
This video: {video_title}
Audience: {audience}
After the video, a viewer can: {outcomes}
The video's sections, in order: {outline}

Write section {section_number} of {sections}: "{section}"
Scenes already written, in order (don't explain these again; build on them): {covered}
The section before it ended with: {previous}

Facts you may state, checked against their sources. Use only these; never add facts of your own:
{facts}

Rules:
- Write 1 to 4 scenes, about {words} words of narration in total for this section.
- Each scene's narration is 30 to 160 words. Continue from the section before; don't repeat it,
  and don't greet the viewer or introduce the video unless this is section 1.
- Narration never contains these characters: / ^ ( ) [ ] = < >
  Say "the interrupt function", not interrupt(); spell out formulas and symbols in words.
- on_screen_text is a headline of at most 6 words.
- title is a short name for the scene, at most 60 characters.
- visual is one of: title_card, code, diagram, chart, screen.
- Never invent a story, an event, a person, a project, a number or a result, even as an
  example of what went wrong. If no fact below supports it, it didn't happen.
- Every factual statement in the narration appears in that scene's claims, with the number of
  the fact that backs it (3 for [F3]). A scene that states no fact (a hook or a recap) has no claims.

{changes}
