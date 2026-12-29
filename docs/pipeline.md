# Zais pipeline

How a topic becomes a rendered video. Each stage lists what goes in, what comes out, the schema
names (all in `graph/schemas.py` unless noted), where it runs, and how it is cached or capped.
Build order is in [ROADMAP.md](../ROADMAP.md); rules are in [CLAUDE.md](../CLAUDE.md).

```
topic ─► analyze ─► research (Send ×N) ─► fact check (≤2) ─► script ─► human review (interrupt)
                                                                              │
          ┌───────────────────────────────────────────────────────────────────┘
          ▼
     voiceover ─► word timings ─► write scenes (Claude Code) ─► compose ─► render ─► critic (≤3)
                                                                                         │
                                                                                         ▼
                                                                                     repurpose
```

Stages 1–3 run as LangGraph nodes on the LLM. Stages 4–7 are media work and run in workers; stage 6 is
written by Claude (Claude Code, or the API).
Only one local model runs at a time (see CLAUDE.md, *Models*).

Measured in the media spike ([spikes/media/FINDINGS.md](../spikes/media/FINDINGS.md)) for a
1-minute video on a 16 GB M1 Pro: script 25–90 s (qwen3:8b), voiceover 7 s, word timings 7 s,
render 25 s.

---

## Agent framework

LangGraph does the orchestration: `StateGraph`, `Send` fan-out, `interrupt()` + Postgres
checkpointer, capped loops. Nodes ask `graph/llm.py` for their model and use `with_structured_output`.

Models: every node runs on Claude Code by default (`ChatClaudeCode`, `graph/claude_code.py`): one
`claude -p` process per call, on the plan Claude Code is signed in with. The call replaces Claude Code's
system prompt with the node's, has no tools, settings, MCP servers or saved session, runs in an empty
folder, and reads the prompt on stdin; `--json-schema` makes Claude Code check the answer against the
node's schema, and our own validation and retries (≤ 2) still apply. A Sonnet call takes about 3 s.
At most 4 run at once. When the plan is out of usage (or Claude Code is signed out), the node runs the
same model through the API (`CLAUDE_CODE_FALLBACK`, priced at API rates) until the plan resets.
`ollama:qwen3:8b` still works per node; embeddings stay on Ollama.

Tools such as web search are **plain async functions with typed inputs and outputs**, and each
one is wrapped as a LangChain tool at the edge. This keeps them framework-neutral. The same
function could be passed to Pydantic AI (`WebSearch(native=False, local=fn)`) if we ever use it
inside a node.

---

## 1. Research

| | |
|---|---|
| In | `TopicInput`, the `TopicAssessment` summary |
| Out | `facts: list[ResearchFact]` in graph state; `sources`, `topic_sources`, `facts` rows (owned by the topic, shared by all its videos) |
| Schemas | `ResearchQuestion`, `ResearchPlan`, `ExtractedFacts`, `ResearchFact` |
| Runs | `plan_research` (≤ 1 question per kind: web, docs, github, paper) → `research_worker` ×N via `Send` |
| Cache | `Source` keyed by normalised URL; a page found again (any topic) is reused, not fetched again |

- `research/search.py`: `SearchProvider` protocol, `async search(query, k) -> list[SearchResult]`.
  - Backend: SearXNG, self-hosted in Docker Compose (`SEARXNG_URL`). `FakeSearch` for tests.
- `research/fetch.py`: fetch (public hosts only, 4 MB cap) → readable text (trafilatura).
- `research/github.py` (repos read through their READMEs), `research/papers.py` (arXiv abstracts).
- `research/store.py`: chunk (~1500 chars) → embed (`MODEL_EMBED`, 1024 dims) → `sources` +
  `source_chunks` (pgvector, HNSW cosine); `passages(source_ids, query, k)` finds the chunks behind a claim.
- Each worker quotes its best passages as `[S1]`, `[S2]`… and the LLM names the `[S#]` for every fact;
  the worker maps it back to a `source_id`. A fact citing no source (0) has `source_id = None`.

## 2. Fact check

| | |
|---|---|
| In | `facts` |
| Out | `checks: list[FactCheck]` (supported / disputed / unsourced, one per fact), `fact_check_note` |
| Cap | 2 rounds; `fact_check_note` records why it stopped |

- Round 1 (`fact_check`): each fact judged only by its own source's passages, about 5 facts per LLM call.
- Round 2 (`recheck_flagged`, only if something is flagged): a fresh web search for each flagged claim,
  then one more check against the best passage found. Then it stops, whatever the result.
- Claims without a source are flagged and never stated as fact.

## 2b. Episode plan

`plan_episodes` turns the decision and the *supported* facts into exactly `decision.videos` videos
(title, 1–5 outcomes, 3–10 outline headings); a wrong count is retried. The worker creates the topic's
videos from it, unless the topic already has videos. Approving the plan comes with M6's review step.

## 2c. Shorts-only topics

| | |
|---|---|
| In | a topic created with "Make: Shorts only · 9:16" on the New topic form (`POST /topics` with `{"shorts_only": true}`, saved as `topics.shorts_only`) |
| Out | up to 3 stand-alone short videos (`videos.format = 'short'`, no `parent_id`, episodes 1–3 in the topic), each with its own script, voiceover and render |
| Code | `graph/nodes/plan_shorts.py` (`plan_shorts.v1`), `stand_alone_short` in `workers/jobs/topic_results.py` |
| Model | `MODEL_PLAN` (thinking on) |

The topic is assessed, researched and fact-checked as usual (§1, §2); only the ends change.
`decide_format` skips the rubric and decides `format = 'shorts'`, `videos = 3` (the most the plan may
have), with no signals. In place of the episode plan, `plan_shorts` reads the *supported* facts and plans
1–3 shorts that each land one idea: a title (≤ 60 characters), a hook (≤ 20 words), the idea and why it
works on its own. Hooks and unique titles are checked as for picked moments (§3b), and a failed check is
retried. The worker saves each idea as a short (plan: the idea, one `Short` section and the idea itself;
no excerpt). Like planned episodes, their scripts start from their Script tabs.

A stand-alone short is written as in §3b, from the facts alone: the prompt says there is no long video,
and the short ends on its idea instead of pointing to "the full video". Its Script tab shows "The idea"
(hook, idea, why it works) and no long video to link back to. The topic page lists the shorts under
"Shorts"; there is no decision card, since nothing was scored.

## 3. Script + human review

| | |
|---|---|
| In | the video's plan (outcomes, outline), the topic's supported facts, `voice/style_guide.md` |
| Out | `ScriptScene[]` (section, title, narration, on-screen text, visual, `claims[].source_id`, flagged sentences) |
| Review | `interrupt()` pauses the graph; the UI edits scenes; Approve or Request changes → `Command(resume=...)` |
| Code | `graph/script_graph.py`: `write_script` → `check_coverage` → (`pick_shorts`) → `review_script`; job `workers/jobs/write_script.py` |

One `write_script` job per video (the script page's Write script button). The writer
(`write_section.v2`) writes one outline section per call, about `target_minutes × 150 / sections`
words each, seeing the facts, the scenes already written (so it doesn't explain them again) and how
the last section ended. Thinking is off: the media spike measured 1.7× the time with no gain, and
a live revision test gave the same result with it on.

Prompt rules (Ollama's `format=<json schema>` guarantees the JSON shape, so retries are only for these):
- State every limit (scene count, words per scene, headline length) in the prompt text. A limit that
  lives only in a `Field(description=...)` is ignored.
- A scene with no factual statement (a hook or a wrap-up) may have an empty `claims` list.
- **Spoken form**: narration is read aloud, so no symbols, formulas, brackets or bare numbers that read
  badly ("1/wavelength^4" is spoken as "one slash wavelength four"). Write "one over the wavelength to
  the fourth power". The model copies source text verbatim unless told not to. `interrupt()` is
  cleaned to "interrupt" without a retry; other symbols go back to the writer, quoted.
- **Repeats**: qwen3:8b loops on a catchphrase and keeps doing it when told not to, so a sentence
  (over 3 words) said twice in a section is dropped, not retried; the length checks see what's left.
- **No invented stories**: qwen3:8b opened with "I built a chatbot… it sent a payment to the wrong
  account" until both the prompt and the style guide forbade stories the facts don't contain.

Checks before human review (failures go back to the writer with the reason, max 2 retries):
- Words per scene (30–160) and per section; headline ≤ 6 words; every `[F#]` exists.
- Narration contains none of `/ ^ ( ) [ ] = < >`.
- **Claim coverage** (`check_coverage.v2`, one call per section): each sentence is read against all
  the topic's supported facts. A sentence a fact backs gets that fact as a claim if the writer didn't
  cite it; a sentence stating something specific that no fact backs is flagged in the review UI,
  never passed as fact. Instructions, opinions, transitions and recaps aren't factual. (v1 only saw
  each section's own claims and flagged 49 sentences of one script; v2 flagged 22.)

Review: the job stops as `needs_you` / `review` with the scenes saved. Edits save as you go (while it
waits, and after approval; not while it writes); a new narration gets a new hash, so only that scene's clip
and render go stale. Approve finishes the job (scenes `done`) and queues the voiceover (§4). Request
changes needs a note; the writer revises every
section from the current draft, keeping your edits, and it comes back for review. At most 2 rounds,
then edit or approve.

## 3b. Shorts (9:16)

| | |
|---|---|
| In | a long video's first checked draft, asked for with "Also write shorts" on its Script tab (`POST /videos/{id}/script` with `{"shorts": true}`) |
| Out | up to 3 short videos (`videos.format = 'short'`, `parent_id` = the long video), each with its own script, voiceover and render |
| Code | `graph/nodes/pick_shorts.py` (`pick_shorts.v1`), `graph/nodes/write_script.py` (`write_short.v2`), `_add_shorts` in `workers/jobs/write_script.py` |
| Model | `MODEL_SCRIPT` picks and writes them (thinking on to pick, off to write) |

A short is a video, not a cut of the long one: it is written for 9:16 from the start, so it opens on its
own hook instead of starting mid-thought, and its scenes are designed for a phone.

- **Pick** (once, after the first draft's coverage check, never on a revision): the model reads the draft's
  scenes, numbered, and picks 1–3 moments that stand on their own. Each has a title (≤ 60 characters), a hook
  (≤ 20 words: the first line said), the idea, the scene numbers it comes from (1–4, which must exist) and why
  it works. Titles are unique. A pick that fails its checks twice leaves the long video's review as it is,
  with a note; the long video never waits on its shorts.
- **Make**: when the long video stops for review, the job adds one short per moment (episode 1–3 under the
  long video; plan: the idea, one `Short` section, the moment, and the narration of its scenes) and queues a
  `write_script` job for each. Once per long video: a second ask is refused (409), and a short can't have
  shorts (422).
- **Write**: one section, from the moment: 2–4 scenes, 60–150 words in all (up to 60 s at 150 words a
  minute), 10–60 words a scene, opening on the hook; the same facts, coverage check and spoken-form rules as
  a long video. It is reviewed on its own Script tab, which shows the hook and why.
- **Render**: a short's frame is `PORTRAIT` (`render/frame.py`, 1080×1920; §6, §7).
- The topic page lists each long video's shorts under it; a short's header says "Short · 9:16 · from Ep N"
  and links back. `video_count` counts the videos without a parent (a shorts-only topic's shorts count).
- A topic can also be shorts only, with no long video at all (§2c).

## 4. Voiceover

| | |
|---|---|
| In | approved scenes, the video's voice settings (provider, voice, speed, scene gap) |
| Out | a `Clip` per scene: WAV in S3 (`clips/<cache key>.wav`), duration, word timings |
| Runs | the `voiceover` job (`workers/jobs/voiceover.py`), queued when the script is approved; Ollama is unloaded first |
| Cache | hash(provider + voice + speed + narration), `voice/tts.py` `clip_cache_key` |

`voice/tts.py`: `TTSProvider` → `KokoroTTS` (default, voice `af_heart`). `QwenCloneTTS` comes later; the
settings API refuses it until then. Kokoro runs at about 0.12× real time on CPU. Setup: `torch<2.10` (newer
torch breaks `spacy-curated-transformers`, which `misaki[en]` imports), the spaCy `en_core_web_sm` wheel as
a dependency (misaki otherwise tries to pip-install it at first run), and espeak-ng.

Per scene, the job:
1. **Keeps** the clip when the scene's latest clip already has the scene's cache key.
2. **Reuses** audio made earlier under that key (e.g. switching back to a speed used before): a new clip row
   pointing at the same object, nothing spoken.
3. Otherwise **speaks** the narration, times its words (§5), checks them, uploads the WAV and saves the clip.
   A scene that fails is marked `failed` and the others carry on; the job then fails with "N of M clips failed".

Clips are history: the newest per scene is the current one, older ones are the cache. A clip is **stale**
when its `narration_hash` differs from the scene's ("Script changed": the narration was edited, which stays
possible after approval) or its cache key does ("Voice changed": a new voice or speed). "Regenerate changed"
is the same job again, so it speaks only stale, failed or missing clips. The models are freed when the job ends.

## 5. Word timings

| | |
|---|---|
| In | the clip's WAV, the engine's own timings, the scene's narration |
| Out | `WordTiming(index, word, start, end, source)[]` on the clip, in the script's spelling |
| Runs | the `voiceover` job, right after each scene is spoken (`voice/transcribe.py`, `voice/timestamps.py`) |

**faster-whisper runs on every clip**, whichever engine spoke it (`WHISPER_MODEL`, default `small.en`, int8
on CPU), so word timings always come from one place and a clip that doesn't say its script shows up. Audio
is decoded with ffmpeg to 16 kHz (faster-whisper's own PyAV decoder breaks on current PyAV). Whisper gets no
prompt with the script: that would make it "hear" words the clip doesn't say.

We know the words already, so this is **alignment, not open transcription**. Each script word takes:
1. the time Whisper heard it at (`heard`), matched with a sequence alignment (difflib) on normalised words;
2. else the engine's own time for it (`tts`), moved onto Whisper's clock: the two drift apart by up to a few
   hundred ms, so it is scaled between the nearest words both timed (e.g. Whisper hears "graph" for "graph's");
3. else an even share of the gap between its neighbours (`guess`).

Then the timings must run in order and lie within the clip, or the clip fails. When Whisper heard fewer than
80% of the words the clip is `needs_you` ("listen to this clip"); the Voiceover tab dots the words it missed.

In the spike, Whisper's timings sat a median 40–55 ms (worst 393 ms) from Kokoro's: under two frames.

## 6. Write scenes

| | |
|---|---|
| In | approved `Scene[]` (narration, headline, section, suggested visual, claims), their current clips and word timings, the creator's note per scene |
| Out | each scene's HyperFrames file (`scenes.visual_html`), the key it was written for, who wrote it and a sentence on what it shows; 3 stills per scene in S3 (`scenes/<hash of the file>/still-N.jpg`) |
| Runs | job `write_scenes`, only from the Render tab's button (it uses Claude, so it never starts on its own); three scenes at a time |
| Writers | `MODEL_VISUALS` (default `claude-code:claude-opus-5-5`), then `MODEL_VISUALS_FALLBACK` (default `anthropic:claude-opus-5-5`); the title card when neither can |
| Cache | key = hash(narration + clip media key + where the voice starts in the scene): a scene whose key still matches is kept; the gap after a scene may change without a rewrite (its wrapper is resized when composed) |
| Budget | the job's budget is the API price of the scenes to write ($0.40 each, ×1.5); Claude Code on its plan is priced at $0 |

The model designs each scene: it writes the scene's HTML, CSS and GSAP timeline, as a motion designer would.
Zais gives it the frame and checks what comes back. The M8 template designs (title, points, code, flow,
chart) looked like slides; a scene Claude wrote from the same narration acts it out (a token travels a graph
and stops at a pause control, a payment API stays blocked until a reviewer approves).

- The brief (`graph/prompts/scene_brief`): the scene's narration, headline, section, neighbours' headlines, the
  suggested visual, its facts, its duration and every word's time in scene time, and the creator's direction.
  The rules (`graph/prompts/write_scene`, the same for every scene so the API can cache them): show, don't
  print; something moves at every moment; sync each thing to the word that names it; real code for the
  library taught; the shared heading (`.kicker`, `.headline`, styled in `render/templates/index.html`); brand
  colours only through the CSS variables; the frame (`render/frame.py`: for 16:9, x 96–1824, y 54–880,
  captions below, the logo's corner top right, the heading at y 72 and the stage below y 220; for a short's
  9:16, x 72–936, y 260–1300, one column, the heading at y 260 and the stage below y 480, clear of the phone
  app's icons, buttons and title);
  nothing moving across text and no two texts on top of each other mid-swap; and the HyperFrames contract.
- Each scene is written in its own one-scene project (`compose_scene`): the scene from 0 s with its voice and
  captions, so a writer checks and looks at it in scene time.
- Claude Code (`render/claude_code_writer.py`) runs `claude -p` in that folder on the plan it is signed in with:
  `ANTHROPIC_API_KEY` is taken out of its environment (with the key set, Claude Code bills the key). It runs
  `--restricted` (no user settings, hooks, skills or MCP servers; file tools only inside the folder) with Bash
  allowed only for `npx hyperframes@0.10.68 check` and `snapshot`, `--permission-mode dontAsk`, no session
  saved, and a `--max-budget-usd` of 4 (at API prices) per scene. It writes the scene, runs the check, looks at
  4 frames, fixes, up to 3 rounds. If it isn't installed or signed in, or the plan is out of usage, it is
  skipped for the rest of the job.
- The API writer (`render/model_writer.py`) makes one call (system: the rules; user: the brief) and returns the
  file in an html block; it can't look at frames.
- After either writes, the job checks the file: the scene contract (`check_scene`: one `<template>`, the root
  and wrapper ids, the registered timeline, no `Math.random`/`Date`/timers/`repeat: -1`/network/images, ids
  prefixed) and then HyperFrames' own check. Errors go back to the same writer once; then the next writer
  tries; then the scene keeps its title card and the log says why. Raw colours and layout-check exemptions are
  logged as warnings.
- Rewrite with a note: the note is saved on the scene and given to its writer every time. A rewrite with a note
  changes the scene as it is; without one, the scene is written afresh.
- Measured on 6 scenes of episode 1 (Claude Opus 5.5):
  - API, one call and fix rounds: 1.5 min a scene, about $0.35 a scene; 5 of 6 passed the check.
  - Claude Code on a Pro plan: 4–6.5 min a scene (16 min for 6, three at a time), all 6 passed the check with
    no warnings; $1.00–1.26 a scene at API prices, billed to the plan. Its scenes tell more of the story
    (reviewer cards, a blocked payment API, a cursor that clicks Approve).
- The render is slower than with templates: 583 s for a 3-minute draft (templates: 74 s).
- Media cues from the library (`search_library`, `MediaCue` anchored to a word) come when the library is plugged
  in; see Media Library below.

## 7. Compose, render, critic

| | |
|---|---|
| In | the written scenes, their current clips and word timings, the video's render settings |
| Out | `Render` row (MP4 at `renders/<key>.mp4` in S3) with its critic log and `stop_reason` |
| Runs | job `render` (the LLM is unloaded first; the worker runs one job at a time) |
| Cache | key = hash(composition files + clip and logo media keys + settings + backend version); a match reuses the MP4 |
| Cap | critic: 3 tries; records why it stopped |

- The frame comes from the video's format (`render/frame.py`): 1920×1080 for a long video, 1080×1920 for a short
  (the CLI's `portrait` preset; captions sit above the phone app's title, the wipe grid is 9×16). Every template
  reads its size and places from it, and a portrait render has its own cache key.
- `render/composition.py` writes a HyperFrames project: one sub-composition per scene, a pixel-grid wipe at each
  section change, the voice clips, one captions composition, the brand (Building SaaS: #2a2a2a, #b3ee07,
  Outfit and JetBrains Mono) and the video's logo. Clips and uploaded logos are named by media key, so the API
  hashes a composition without downloading them and can tell whether the last render is current.
- The logo (`render/logo.py`, picked on the Render tab): an uploaded logo (PNG, JPEG or WebP up to 5 MB, in
  the `logos` table and at `logos/<sha256>.<ext>` in S3), the brand's built-in `</>` mark, or none. A video
  that hasn't picked shows the default logo: the uploaded one marked default, else the mark. It sits top right
  over every scene, fitted (`object-fit: contain`, right-aligned) into a box per size: 16:9 220×52, 280×72,
  340×96; 9:16 200×48, 260×64, 320×80 (below the phone app's icons, above the heading). The scene writer
  keeps the largest box clear. A scene's own project and stills have no logo, so changing it only makes the
  render stale. Removing a logo sends its videos back to the default. A logo whose file can't be downloaded
  is skipped: the video renders without it, the critic log says "Logo skipped", and the render shows as out
  of date.
- Each scene's file is what its writer wrote; compose only resizes its wrapper to the scene's place in the video.
- Compose rules (each one was a `check` warning in the spike or in M8):
  - Every clip gets an explicit `data-duration`; scene 1 starts at 0 s so frame 0 is never empty.
  - Caption groups: 3–5 words, break at sentence ends and pauses ≥ 150 ms, one group on screen at a time;
    the active word's colours switch at once (a fade passes through low-contrast frames).
  - Code ligatures are off for the whole video (JetBrains Mono would draw `==` as one glyph).
  - GSAP is vendored (`render/vendor/`), so a render needs no network. The CLI runs with telemetry and
    update checks off.
- Critic (no vision model yet): each try writes the project, runs `hyperframes check`, renders, then checks the
  file with ffprobe and ffmpeg (length within 0.2 s, size and frame rate, no black stretch, no silence over
  3 s, frame 0 not flat). Check errors in a scene's file go back to that scene's writer with the errors (the
  same writers, in the same order, as writing it), the scene as it comes back is saved, and the try repeats;
  errors outside the scenes stop the loop with their reason.
- Remotion sits behind the same `Renderer` interface later; the settings show it as not set up yet.

## Media Library

The user's own sound effects, memes and video clips. They are uploaded in the UI, described by
the user, enriched automatically, and found by plain-language search during *Plan visuals*.

### Kinds

| kind | files | typical use |
|---|---|---|
| `sfx` | wav, mp3, ogg | whoosh, record scratch, ding. A music bed is allowed with `loop: true` (no music generation) |
| `meme` | png, jpg, webp, gif | reaction overlay |
| `video` | mp4, mov, webm | cutaway / b-roll, reaction clip |

### Upload (`/library` screen, needs design)

1. The web app asks the API for a presigned S3 URL and uploads the file directly.
2. The form fields are `title`, `description` (*what it is*), `use_when` (*situations to use it*),
   `tags`, optional `trim_in` / `trim_out`, and `license_note`.
3. The API creates a `LibraryAsset` with status `running` and queues an ingest job.

### Ingest job (`library/ingest.py`, worker)

1. **Probe**: ffprobe gives duration, width/height, `has_audio`, and a file hash (dedupe on hash).
2. **Preview**: a thumbnail (meme/video) or a waveform image (sfx).
3. **Auto-describe** (`library/describe.py`):
   - meme / video: a vision model looks at 3 keyframes and returns `auto_description` and `auto_tags`.
   - video with speech: a faster-whisper `transcript`.
   - sfx: relies on the user's text plus the filename. (A CLAP-style audio model can be added later.)
   - The result is cached by file hash.
4. **Embed**: one search document `title + description + use_when + auto_description + transcript +
   tags`, embedded with a local Ollama embedding model (`MODEL_EMBED`), stored in pgvector.
   The same text also feeds a Postgres `tsvector`.
5. Status becomes `done`, or `failed` with the reason (shared `Status` enum).

Editing the description or `use_when` re-runs only step 4.

### Search (`library/search.py`)

```python
async def search_library(
    query: str,
    kind: LibraryKind | None = None,
    max_duration: float | None = None,
    aspect: Literal["landscape", "portrait", "square"] | None = None,
    k: int = 5,
) -> list[LibraryHit]: ...
```

- Hard filters first (kind, duration, aspect, status = `done`).
- Then a hybrid ranking: vector similarity and full-text rank, merged by reciprocal rank fusion.
- `LibraryHit(asset_id, kind, title, use_when, duration, score)` is everything the planner sees.
- This is the **only** way render gets user media.

### Data

- `library_assets`: id, kind, title, description, use_when, tags, auto_description, auto_tags,
  transcript, duration, width, height, has_audio, loop, trim_in, trim_out, license_note, file_hash,
  object_key, preview_key, embedding (vector), search_tsv, status, error, created_at.
- `asset_usages`: asset_id, video_id, scene_id, role, created_at.
  This feeds "used in" in the UI and repeat-avoidance in the planner.

### Schemas to add (approved in planning)

`LibraryKind`, `LibraryAsset`, `LibraryHit`, `MediaCue`, `VisualPlan`.
