# Zais pipeline

How a topic becomes a rendered video. Each stage lists what goes in, what comes out, the schema
names (all in `graph/schemas.py` unless noted), where it runs, and how it is cached or capped.
Build order is in [ROADMAP.md](../ROADMAP.md); rules are in [CLAUDE.md](../CLAUDE.md).

```
topic ─► analyze ─► research (Send ×N) ─► fact check (≤2) ─► script ─► human review (interrupt)
                                                                              │
          ┌───────────────────────────────────────────────────────────────────┘
          ▼
     voiceover ─► word timings ─► plan visuals (search_library) ─► compose ─► render ─► critic (≤3)
                                                                                         │
                                                                                         ▼
                                                                                     repurpose
```

Stages 1–3 run as LangGraph nodes on the LLM. Stages 4–7 are media work and run in workers.
Only one local model runs at a time (see CLAUDE.md, *Local models*).

Measured in the media spike ([spikes/media/FINDINGS.md](../spikes/media/FINDINGS.md)) for a
1-minute video on a 16 GB M1 Pro: script 25–90 s (qwen3:8b), voiceover 7 s, word timings 7 s,
render 25 s.

---

## Agent framework

LangGraph does the orchestration: `StateGraph`, `Send` fan-out, `interrupt()` + Postgres
checkpointer, capped loops. Nodes use LangChain v1 `ChatOllama` with `with_structured_output`.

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

## 3. Script + human review

| | |
|---|---|
| In | the video's plan (outcomes, outline), the topic's supported facts, `voice/style_guide.md` |
| Out | `ScriptScene[]` (section, title, narration, on-screen text, visual, `claims[].source_id`, flagged sentences) |
| Review | `interrupt()` pauses the graph; the UI edits scenes; Approve or Request changes → `Command(resume=...)` |
| Code | `graph/script_graph.py`: `write_script` → `check_coverage` → `review_script`; job `workers/jobs/write_script.py` |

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

## 6. Plan visuals

| | |
|---|---|
| In | `Scene[]`, `WordTiming[]`, render template catalogue |
| Out | `VisualPlan` → per scene: template + `MediaCue[]` |
| Runs | node `plan_visuals` (LLM, tool calling, thinking on) |
| Tools | `search_library` (see Media Library below) |

`MediaCue(asset_id, scene_id, at_word, role, duration?, volume?)`
- `role`: `sfx` (audio hit), `overlay` (meme or image on top of the scene), `cutaway` (video replaces the scene visuals).
- `at_word` anchors the cue to the narration. Compose converts it to seconds from the word timings,
  so a cue stays in sync when the clip is re-synthesised.
- The LLM can only use `asset_id`s that `search_library` returned. It never sees or writes file paths.
- The planner sees past `asset_usages` for the topic, so it avoids repeating a meme across a series.

## 7. Compose, render, critic

| | |
|---|---|
| In | `VisualPlan`, `VoiceClip[]`, `WordTiming[]` |
| Out | `Render` (MP4 in S3), `CriticLog` |
| Runs | `render_worker` (LLM and TTS not running) |
| Cache | hash(composition) |
| Cap | critic: 3 tries; records `stop_reason` |

- `render/renderer.py`: the `Renderer` interface. `hyperframes_backend.py` comes first, Remotion second.
- Compose copies each cued library asset into the HyperFrames project's assets folder and emits
  `<audio>` / `<img>` / `<video>` clips with `data-start` and duration taken from the cue. Captions come
  from the word timings.
- Compose rules (each one was a `check` warning in the spike):
  - Every cued clip gets an explicit `data-duration` (the cue's, else ffprobe's). Without it the clip
    stays live until the video ends and cues overlap.
  - Caption groups: 3–5 words, break at sentence ends and pauses ≥ 150 ms. Clamp each group's end to
    the next group's start, so one group is on screen at a time.
  - Frame 0 shows the first scene (it is the thumbnail on social players), even when the voice starts later.
  - Vendor GSAP into the project instead of loading it from a CDN, so render workers work offline.
  - Gate every render on `npx hyperframes check --json` passing.
- Critic: a vision model checks sampled frames. It may fix layout, or swap/drop a `MediaCue` (and say
  why), and then the video re-renders.

---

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
