# Studio pipeline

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
| In | `Topic`, the `TopicDecision` from analyze (one or more research questions) |
| Out | `ResearchPack` (owned by the topic, shared by all its videos) |
| Schemas | `SearchResult`, `Source`, `ResearchNote`, `ResearchPack` |
| Runs | node `research_worker` ×N via `Send`, then `merge_research` |
| Cache | `Source` keyed by normalised URL; page fetches are reused across topics |

- `research/search.py`: `SearchProvider` protocol, `async search(query, k) -> list[SearchResult]`.
  - The first real backend is picked in M5 (SearXNG self-hosted, or Tavily).
  - `FakeSearch` returns fixtures for unit tests (no network).
- `research/fetch.py`: fetch → readable text → chunk → embed → `Source` rows (pgvector).
- Also `research/github.py` and `research/papers.py`, with the same tool shape.
- Each worker returns `ResearchNote`s, and every note carries the `source_id`s it is based on.

## 2. Fact check

| | |
|---|---|
| In | `ResearchPack` |
| Out | `FactCheckReport` (claims marked supported / disputed / unsourced) |
| Cap | 2 rounds; records `stop_reason` |

Claims without a source are flagged and never stated as fact.

## 3. Script + human review

| | |
|---|---|
| In | `ResearchPack`, `FactCheckReport`, `voice/style_guide.md`, the video's brief |
| Out | `Script` → `Scene[]` (narration, `claims[].source_id`) |
| Review | `interrupt()` pauses the graph; the UI edits narration; Approve → `Command(resume=...)` |

Editing one scene's narration marks only that scene's voiceover clip and render as stale.

## 4. Voiceover

| | |
|---|---|
| In | approved `Scene[]`, voice settings |
| Out | `VoiceClip` per scene (WAV in MinIO, duration) |
| Runs | `tts_worker` (LLM unloaded first) |
| Cache | hash(narration + voice + speed) |

`voice/tts.py`: `TTSProvider` → `KokoroTTS` (default) and `QwenCloneTTS` (final renders).

## 5. Word timings

| | |
|---|---|
| In | `VoiceClip` + the scene's narration text |
| Out | `WordTiming(scene_id, index, word, start, end)[]` |
| Runs | `tts_worker`, right after synthesis |
| Cache | same key as the clip |

We already know the words, so this is **alignment, not open transcription**:
1. If the TTS returns token timings (Kokoro does), map them onto the script words.
2. Otherwise run faster-whisper with word timestamps. Align the recognised words to the script
   words with a sequence alignment (difflib), so the output keeps the script's spelling. Script
   words with no match get interpolated times.
3. Check that timings are monotonic and lie within the clip duration. If not, mark the clip `failed`.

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
| Out | `Render` (MP4 in MinIO), `CriticLog` |
| Runs | `render_worker` (LLM and TTS not running) |
| Cache | hash(composition) |
| Cap | critic: 3 tries; records `stop_reason` |

- `render/renderer.py`: the `Renderer` interface. `hyperframes_backend.py` comes first, Remotion second.
- Compose copies each cued library asset into the HyperFrames project's assets folder and emits
  `<audio>` / `<img>` / `<video>` clips with `data-start` and duration taken from the cue. Captions come
  from the word timings.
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

1. The web app asks the API for a presigned MinIO URL and uploads the file directly.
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
