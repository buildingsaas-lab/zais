---
name: write_scene_agent
version: 1
variables: brief, task, id, check, snapshot
---
This folder is a HyperFrames project holding one scene of a video, with its voice and captions.
Your job is the scene file compositions/{id}.html; don't change any other file.

{brief}

{task}

Work like this:
1. Write or change compositions/{id}.html.
2. Run `{check}` and fix every error it reports.
3. Look at it: run `{snapshot} -o shots/round-N` (N is the round) and Read the PNGs. Fix what
   looks wrong: text covered, clipped or crossed by something moving, two texts on top of each
   other, cramped or empty layouts, stretches where nothing moves, anything outside the frame
   rules.
4. Repeat 2 and 3 until the check has no errors and the frames look right: at most 3 rounds of
   snapshots.
Use no other commands. When you're done, reply with one sentence saying what the scene shows.
