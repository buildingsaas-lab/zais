# Zais roadmap

Everything planned for v1, in build order. Scope comes from `CLAUDE.md`; screens and routes come from
`design/DESIGN_HANDOFF.md`. Tick a box when the feature is merged with tests, lint and types passing.

Hierarchy: **Topic → Videos → (Script, Voiceover, Render, Repurpose)**.

---

## M0 — Foundation ✅

Goal: two runnable apps with checks in place.

- [x] Monorepo — `web/` (Next.js + shadcn) and `api/` (FastAPI), uv + pnpm workspace
- [x] Makefile — `install`, `api`, `web`, `test`, `lint`
- [x] `GET /health` + home page showing whether the API is up

Done when: `make lint && make test` pass and the home page shows "API is up".

## M1 — Infra & data ✅

Goal: real storage and one shared vocabulary between API and web.

- [x] Docker Compose — Postgres + pgvector, Redis, RustFS (S3; MinIO no longer ships images); `infra/.env.example`
- [x] DB schema + migrations — topics, videos, scenes, clips, renders, assets, jobs, `library_assets`, `asset_usages`
      (`library_assets.embedding` and `search_tsv` land in M7.5, once `MODEL_EMBED` fixes the vector size)
- [x] Shared `Status` enum — `done`, `needs_you`, `running`, `not_started`, `failed`, used by API and web
- [x] Typed API — Pydantic in/out; web client types generated from OpenAPI (`web/lib/api-types.ts`, client in `web/lib/api.ts`)
- [x] mypy strict on `api/` (and `graph/`, `library/` once they exist)

Done when: `docker compose up` gives a working DB, and the web client types regenerate from the API.

## M2 — UI shell (mock data)

Goal: every screen in `design/screens` rebuilt in Next.js using typed data from `web/lib/mock.ts`.

- [x] App layout — sidebar with logo, "+ New topic", topic tree with episodes and status dots, Voice + style, Settings
- [x] `/topics` — all-topics grid + new-topic form
- [x] `/topics/[topicId]` — videos with 4-stage progress, shared research pack, "why a series" signals
- [x] `/topics/[topicId]/analyzing` — live progress view (mocked stream)
- [x] Video layout — breadcrumb, title row with page actions, routed stage tabs (Script · Voiceover · Render · Repurpose)
- [x] Script screen — scene list, narration editor, sources panel, Approve
- [x] Voiceover screen — per-scene clips, stale "Script changed" rows, Kokoro / Qwen clone switch
- [x] Render screen — preview, scene timeline (widths ∝ narration, min 40px), word timings, critic log, settings
- [x] Repurpose screen — 9:16 shorts + platform cards with `current / limit` and Fits / Too long badges
- [x] `StatusDot` / `StatusBadge`, Skeleton loading, error + retry, `aria-current`, phone-width layouts

Done when: all 7 screens match the design at desktop and phone width.

## M3 — Jobs & live progress

Goal: long work runs in workers, and the UI watches it live.

- [x] Redis job queue + worker process — API returns a job id and never does long work inside a request
- [x] SSE progress stream per job; Analyzing screen and render critic log subscribe to it
- [x] Token and cost tracking per job; pause and ask when a job passes its budget

Done when: a dummy job's progress streams to the browser and survives a page reload.

## M4 — Topic analysis (LangGraph)

Goal: a topic goes in; a single-video or series decision comes out.

- [x] `graph/` package — `state.py`, `schemas.py`, `graph.py`, `nodes/`, Postgres checkpointer (`thread_id` = job id)
- [x] LLM config — `ChatOllama` (`qwen3:8b` default) with the model chosen per node in config, cloud model optional per node
- [x] Prompts as versioned files in `graph/prompts/`, each listing the variables it expects
- [x] LangSmith tracing with runs named `{topic_id}/{video_id}/{node}` (on when `LANGSMITH_API_KEY` is set)
- [x] Topic analyzer — single video vs series from a scored rubric (structured output, validate, retry ≤ 2)

Done when: creating a topic in the UI runs the analyzer and shows the decision with its scores.

## M5 — Research & fact check

Goal: a sourced research pack shared by all the topic's videos.

- [x] `SearchProvider` interface (plain async fn, wrapped as a LangChain tool) + `FakeSearch` for tests
- [x] First search backend — SearXNG, self-hosted in Docker Compose
- [x] Research tools — fetch/extract (trafilatura), GitHub READMEs, arXiv abstracts (`research/`)
- [x] Source store with pgvector — sources shared across topics by URL, chunks embedded with `qwen3-embedding:0.6b`
- [x] Parallel research workers via `Send` → topic research pack
- [x] Fact-check loop — max 2 rounds, records why it stopped; claims without a source are flagged, never stated as fact
- [x] Episode plan — title, outcomes and outline per video; creates the topic's videos (moved up from M6; approval comes with M6)

Done when: the topic page shows the research pack with sources and fact-check results.

## M6 — Script + human review

Goal: a script per video, in my voice, approved by me before anything renders.

- [x] Voice and style guide — `voice/style_guide.md` (a starter draft: edit it to sound like you)
- [x] Script writer per video — scenes with narration; every factual claim carries a `source_id`; limits stated in the prompt
- [x] Script checks — spoken form (no `/ ^ ( ) [ ] =` in narration), repeated sentences dropped, claim coverage of narration sentences (see `docs/pipeline.md` §3)
- [x] Human review with `interrupt()` — edit narration, Approve → `Command(resume=...)` → route to Voiceover; Request changes with a note (2 rounds max)
- [x] Editing a scene marks only that scene's clip and render as stale (new `narration_hash`; M7 compares it)

Done when: a script pauses for review, edits are saved, and Approve resumes the graph.

## M7 — Voiceover ✅

Goal: narration audio per scene, with word timings.

- [x] `TTSProvider` interface — `KokoroTTS` (default, local CPU); pinned `torch<2.10`, the spaCy `en_core_web_sm`
      wheel as a dependency, espeak-ng in setup docs. `QwenCloneTTS` (final renders) moved to later: it needs a
      sample of my voice and a memory check on 16 GB
- [x] Word timings on every clip (`voice/timestamps.py`) — faster-whisper with ffmpeg decoding, aligned to the
      script; Kokoro's own timings fill words Whisper missed; clips Whisper barely heard are flagged to listen to
- [x] WAV cache keyed by hash(narration + voice + speed), in S3 (RustFS locally)
- [x] "Regenerate changed" redoes only stale clips; approving a script starts the voiceover; narration stays
      editable after approval

Done when: every scene has a playable clip with word timings, and unchanged scenes are never re-synthesised.

## M7.5 — Media Library

Goal: my own sound effects, memes and video clips, searchable in plain language. Design: `docs/pipeline.md`.

- [ ] Library search columns — `embedding` (vector, size from `MODEL_EMBED`) and `search_tsv` on `library_assets`
- [ ] Library screen design — `design/screens/Library.dc.html` (**needs design** before any UI work)
- [ ] Upload — presigned S3 upload (RustFS locally); title, what it is, when to use it, tags, trim, license note
- [ ] Ingest job — ffprobe, preview, dedupe by file hash
- [ ] Auto-describe — vision model on keyframes (meme, video), Whisper transcript (video), cached by file hash
- [ ] Embeddings (`MODEL_EMBED`) + full-text; hybrid `search_library` with filters and rank fusion
- [ ] `/library` screen — grid, upload form, edit description, status, "used in"

Done when: an uploaded SFX is found by a query like "whoosh for a scene change", and a meme by "surprised reaction".

## M8 — Render

Goal: a finished video file that passes an automated visual check.

- [x] `Renderer` interface + HyperFrames backend (`render/`)
- [x] Scene writers — Claude writes each scene's HyperFrames file (HTML, CSS, GSAP) from its narration and word
      timings: Claude Code on its plan first, the API second, the title card last; `write_scenes` job from the
      Render tab, three at a time; stills per scene; rewrite with a note (replaced M8's template designs and
      `plan_visuals`, which looked like slides)
- [x] Compose — scenes, section wipes, voice clips, captions; the compose rules in `docs/pipeline.md` §7
- [x] Render worker; LLM unloaded before rendering; jobs run one at a time
- [x] Render cache keyed by hash(composition + settings + backend version)
- [x] Render critic loop — `hyperframes check` + file checks, sends a scene's errors back to its writer, max 3
      tries, reason logged
- [x] Render tab — MP4 preview, timeline with each scene's state, stills, writer and summary, rewrite with a
      note, settings, live critic log
- [ ] Media cues from the library — `search_library` for the scene writer, cues anchored to a word, assets copied
      into the project, `asset_usages` recorded (with M7.5)
- [ ] Vision critic — a vision model checks sampled frames, fixes or swaps media cues (Claude Code already looks
      at its own frames while writing; the render critic doesn't yet)
- [ ] Scene check catches overlaps mid-transition — two headlines crossfading on top of each other passed the
      HyperFrames check in the M8 test (the prompt now forbids it)
- [ ] Remotion backend behind the same interface
- [x] Logos — upload logos on the Render tab (shared by every video), pick one per video (or the default, the
      built-in mark, none) and its size; drawn top right, fitted to its box, in 16:9 and 9:16
- [ ] Brand setup — a brand per project or app-wide (colours, fonts, logos) that a user can select; Building
      SaaS is the only theme until then (`render/theme.py`), and logos are app-wide
- [ ] Logo intro and end cards — a few seconds with the logo before the first scene or after the last

Done when: an approved script with voiceover renders to MP4 and the critic log appears in the UI.

## M9 — Repurpose

Goal: one video becomes posts for every platform.

- [x] 9:16 shorts — written, not cut: "Also write shorts" on a long video's Script tab has Claude pick up to 3
      moments from the first draft; each becomes a short video (≤ 60 s) with its own script review, voiceover
      and a 1080×1920 render (docs/pipeline.md §3b)
- [x] Shorts-only topics — "Make: Shorts only · 9:16" on the New topic form: researched and fact-checked as
      usual, then Claude plans up to 3 stand-alone shorts from the checked facts, with no long video
      (docs/pipeline.md §2c)
- [ ] Shorts on the Repurpose screen, with their platform limits (Shorts, Reels, TikTok)
- [ ] X thread, LinkedIn post, newsletter, blog post, YouTube metadata
- [ ] Platform limits in `repurpose/platforms.py`; Fits / Too long checks

Done when: the Repurpose screen shows every asset with its limit check, ready to copy.

## M10 — Quality & evals

Goal: catch regressions when prompts or models change.

- [ ] Unit tests for nodes with fake/scripted LLMs; `@pytest.mark.llm` integration tests against local Ollama
- [ ] Evals (`evals/`) — hook strength, factual accuracy vs sources, "sounds like me", platform fit, render QA pass rate
- [ ] Tool-calling and structured-output checks whenever the model or Ollama version changes

Done when: `uv run python -m evals.run_evals` produces a scored report and runs before prompt or model merges.

## M11 — Trend discovery

Goal: Zais suggests topics worth making, so I'm not always starting from a blank topic box.
Runs after v1 is working end to end; promote it into v1 scope in `CLAUDE.md` when started.

- [ ] Niche profile — my channel's subjects, audience and topics to avoid (in config, editable in Settings)
- [ ] Trend sources behind one `TrendSource` interface — Google Trends, YouTube search suggestions + trending,
      Hacker News, Reddit, GitHub trending, arXiv; a fake source for tests
- [ ] Scheduled trend scan job (worker, daily) — collect, dedupe, cluster into candidate topics
- [ ] Trend scoring (structured output) — momentum, fit to my niche, YouTube competition, evergreen vs spike,
      and whether there are enough good sources to research it; scores and reasons stored
- [ ] Skip candidates that match an existing topic (pgvector similarity)
- [ ] `/trends` screen — ranked candidate list with scores and sources, Dismiss, "Make topic" → creates the topic
      and starts analysis (**needs design**)

Done when: the daily scan produces a ranked list for my niche, and "Make topic" on a candidate starts the normal pipeline.

---

## Out of scope for v1

Not to be built unless asked: auto-posting to platforms, AI avatar, multi-user auth and billing,
music generation, thumbnail image generation.
