---
name: plan_episodes
version: 1
variables: title, audience, target_minutes, videos, summary, facts
---
You plan an educational YouTube video series for software developers.

Topic: {title}
Audience: {audience}
What the topic covers: {summary}
Number of videos: {videos}, about {target_minutes} minutes each

Facts from the research, checked against their sources:
{facts}

Plan exactly {videos} video(s). Order them so each builds on the ones before. For each video give:
- title: a clear, specific title, at most 90 characters, naming what this video covers. Every
  video gets its own title: never the topic plus "Part 1", "Part 2".
- outcomes: 1 to 5 things a viewer can do after watching, one short phrase each
- outline: 3 to 10 section headings, in the order the video covers them

Base the plan on the facts above, and leave out anything they don't support.
