# CLAUDE.md — Zais (AI content studio)

Zais turns a topic into a researched, fact-checked YouTube video plus repurposed posts.
It is also the build for the "Building SaaS" LangChain/LangGraph series, so code should be
clean enough to show on camera: small files, clear names, no clever tricks.

## Scope (v1)

In scope:
- Topic → single video or series decision (scored rubric, structured output), or shorts only when asked
- Research (parallel workers) → fact check → script per video, in my voice
- Human review of every script before anything renders (LangGraph `interrupt()`)
- Voiceover per scene with word timestamps (Kokoro default, Qwen voice clone optional)
- Media library: upload my SFX, memes and video clips with what they are and when to use them; auto-described, embedded, searchable
- Visuals + render with HyperFrames, using media from the library (Remotion as a second backend behind the same interface)
- Render critic loop (vision model checks frames, fixes, re-renders, max 3 tries)
- Repurposing: 9:16 shorts, X thread, LinkedIn, newsletter, blog, YouTube metadata

Out of scope for v1 (do not build unless asked): auto-posting to platforms, AI avatar,
multi-user auth and billing, music generation, thumbnail image generation.

Hierarchy: **Topic → Videos → (Script, Voiceover, Render, Repurpose)**. A topic owns the shared
research pack; each video owns its scenes, audio clips, renders and repurposed assets. A short is a
video too (`format = 'short'`, 9:16), made from a moment of its long video (`parent_id`), or, in a
shorts-only topic (`topics.shorts_only`), planned from the research pack with no long video.

## Stack

- Web: Next.js (App Router) + TypeScript + Tailwind + shadcn/ui (zinc, radius 0.5rem), lucide-react
- API: FastAPI (Python 3.12), SSE for job progress
- Agents: LangChain v1 + LangGraph (StateGraph, `Send`, `interrupt`, Postgres checkpointer), LangSmith tracing
- LLM: Claude Code headless (`claude -p`, `graph/claude_code.py`) on the plan it is signed in with, by default:
  Sonnet 5.5 for analyze, research and planning, Opus 5.5 for fact check, script and scenes; model chosen per
  node in config. While Claude Code can't answer, the same model runs through the API (`CLAUDE_CODE_FALLBACK`).
  Local `qwen3:8b` via Ollama (`ChatOllama`) still works for any node; embeddings stay local.
  Qwen4-35B-A3B (~36 GB) or a cloud model optional per node where the machine allows; Claude per node through
  `langchain-anthropic` (`anthropic:claude-opus-5-5`), priced in `workers/budget.py`
- TTS: Kokoro-82M (local, CPU) behind `TTSProvider`; `QwenCloneTTS` for final renders
- Render: HyperFrames CLI workers; ffmpeg for cuts and 9:16 reframes
- Data: Postgres + pgvector (SQLAlchemy 2 async + Alembic), Redis (job queue), S3 for media (RustFS locally)
- Tooling: `uv` (Python), `pnpm` (web), Docker Compose for infra

## Repo structure

```
web/          Next.js app (routes below), components/ui = shadcn, lib/api.ts = typed client
api/          FastAPI: routers/ (topics, research, videos, voiceover, render, logos, jobs, workers), schemas/
              (API models), status.py (shared Status enum), db/ (models/, session.py, migrations/), jobs.py
              (start/cancel/resume), voiceover.py (which clips are stale), render.py (is the render current),
              logos.py (which logo a video shows), storage.py (MediaStore, S3), deps.py, openapi.py
graph/        LangGraph: state.py, schemas.py (Pydantic), graph.py (topic analysis), script_graph.py (script +
              review), script_text.py, nodes/ (one file per node), prompts/
              (versioned .md + loader), llm.py (model per node, structured output + retries),
              rubric.py, checkpointer.py (Postgres), tracing.py; tests/fakes.py = scripted models
research/     search.py (SearchProvider, SearXNG), fetch.py, github.py, papers.py, chunks.py, store.py
              (SourceStore, pgvector), researcher.py (what graph nodes call), tools.py (LangChain tools)
library/      ingest.py, describe.py, search.py (search_library) for the media library
voice/        style_guide.md (my voice, read by the script writer), style.py (loads it), tts.py (TTSProvider,
              KokoroTTS; QwenCloneTTS later), transcribe.py (faster-whisper), timestamps.py (word timings
              aligned to the script); tests/fakes.py = FakeVoice
render/       renderer.py (interface), hyperframes_backend.py (CLI pinned, telemetry off), writer.py (SceneWriter,
              brief, scene check), claude_code_writer.py (`claude -p` on the plan), model_writer.py (API),
              frame.py (16:9 or 9:16: size, safe area, captions band, logo boxes), logo.py (the logo a video
              shows), composition.py (written scenes → HyperFrames project + cache key), title_card.py,
              templates/
              (video, captions, wipes, title card), stills.py, timing.py, theme.py (brand), checks.py (file
              checks); tests/fakes.py = FakeRenderer, tests/scripted_writer.py = ScriptedWriter
repurpose/    shorts.py, platforms.py (limits per platform)
workers/      queue.py (Redis Stream queue), events.py (per-job event streams, SSE source), worker.py
              (the process), heartbeat.py (which workers are alive), runner.py, context.py (JobContext),
              budget.py (prices), jobs/ (one per kind)
evals/        datasets/, judges.py, run_evals.py
docs/         pipeline.md (end-to-end design of every stage)
design/       DESIGN_HANDOFF.md + screens/*.dc.html (visual source of truth for the UI)
infra/        docker-compose.yml, Dockerfiles, .env.example
```

Web routes: `/topics`, `/library`, `/topics/[topicId]/analyzing`, `/topics/[topicId]`,
`/topics/[topicId]/videos/[videoId]/{script,voice,render,repurpose}`.

## Commands

Keep this list accurate. Run everything from the repo root.
- Install: `make install` (`uv sync` + `pnpm install`)
- API: `make api` → `uv run fastapi dev api/main.py` (http://localhost:8000)
- Worker: `make worker` → `uv run python -m workers.worker` (runs queued jobs; one per machine; without
  it jobs stay queued and the Analyzing screen says no worker is running)
- Web: `make web` → `pnpm --dir web dev` (http://localhost:3000)
- Infra: `make infra` (Postgres :5434, Redis :6379, RustFS S3 :9000 / console :9001, SearXNG :8888) · `make infra-down`
- Migrations: `make migrate` (upgrade to head) · `make migration m="what changed"` (autogenerate, then review it)
- Web client types: `make api-types` (writes `web/lib/openapi.json` + `web/lib/api-types.ts`; run after any API change)
- Tests: `make test` → `uv run pytest` · `pnpm --dir web test` (placeholder until the first web test).
  Tests marked `db` or `redis` need `make infra`; they skip with a reason when it is down.
  Tests marked `llm` call local Ollama and are opt-in: `uv run pytest -m llm`.
  Tests marked `claude_code` run the graphs on Claude Code (the plan, never the API) and are opt-in:
  `uv run pytest -m claude_code`.
  Tests marked `tts` run Kokoro and faster-whisper on the CPU and are opt-in: `uv run pytest -m tts`.
  Tests marked `hyperframes` run the HyperFrames CLI through npx and are opt-in: `uv run pytest -m hyperframes`.
- Lint/format/types: `make lint` → `uv run ruff check . && uv run ruff format --check .` · `uv run mypy` (strict, `api/`, `graph/`, `workers/`) · `pnpm --dir web lint` · `pnpm --dir web typecheck`
- Format (write): `uv run ruff format .`
- Web build: `pnpm --dir web build`
- Models: Claude Code signed in with a plan (`claude`, then sign in) answers every node by default. Local:
  `ollama pull qwen3-embedding:0.6b` (embeddings, always) and `ollama pull qwen3:8b` (only for a node set to it);
  Ollama at `OLLAMA_URL`. Model per node via `MODEL_ANALYZE`, `MODEL_RESEARCH`, `MODEL_FACT_CHECK`, `MODEL_PLAN`,
  `MODEL_SCRIPT` (it also picks and writes shorts); embeddings via `MODEL_EMBED`. A node set to `anthropic:claude-...` calls Claude with `ANTHROPIC_API_KEY` (api/.env, not the
  shell: Claude Code started with the key in its environment bills the key, not its plan). Scenes are written
  by `MODEL_VISUALS` (default `claude-code:claude-opus-5-5`: Claude Code, signed in with a plan) and then
  `MODEL_VISUALS_FALLBACK` (default `anthropic:claude-opus-5-5`). Voiceover: Kokoro-82M and faster-whisper (`WHISPER_MODEL`, default `small.en`) download from
  Hugging Face on first use; needs `brew install espeak-ng ffmpeg`. Render: the HyperFrames CLI runs through
  `npx` (Node 22+), pinned in `render/hyperframes_backend.py`

Not set up yet (add when the package exists):
- Evals: `uv run python -m evals.run_evals`

## How to work in this repo

- Plan first for anything touching more than one package; write the plan, then implement.
- Small, reviewable steps. After each milestone, stop and summarise what changed.
- Match the design in `design/` for UI work. Read `design/DESIGN_HANDOFF.md` before touching `web/`.
- Never commit secrets. Config comes from env (`.env`, see `infra/.env.example`).
- Ask before adding a new dependency, changing a schema in `graph/schemas.py`, or changing a DB migration.
- Run tests, lint and types before saying a task is done.

## Best practices

### LangGraph / LLM
- Every node returns typed data: Pydantic models in `graph/schemas.py`, `with_structured_output`, validate, retry on failure (max 2).
- One node = one job. Nodes are pure functions of state + injected deps; no hidden globals.
- Loops always have a hard cap (fact check: 2 rounds, render critic: 3 tries) and record why they stopped.
- Human-in-the-loop uses `interrupt()` + `Command(resume=...)` with the Postgres checkpointer; the same `thread_id` is the job id.
- Model choice lives in config per node (`MODEL_SCRIPT`, `MODEL_RESEARCH`, …), never hard-coded.
- Prompts live in `graph/prompts/` as files, versioned, with the variables they expect listed at the top.
- Every factual claim in a script carries a `source_id`. No source → flagged, never stated as fact.
- Track tokens and cost per job; stop and ask when a job passes its budget.
- Trace everything in LangSmith; name runs `{topic_id}/{video_id}/{node}`.

### Models
- Claude Code calls run on the signed-in plan: never with `ANTHROPIC_API_KEY` in their environment, always with
  no tools, settings, MCP servers or saved session, at most 4 at a time. A hosted, multi-user Zais must use API
  keys instead (a product may not offer claude.ai sign-in to its users).
- Assume one local model at a time. Unload the LLM (`keep_alive=0`) before render jobs; don't run LLM, TTS and render concurrently on one machine.
- Keep thinking mode on for agentic/coding-style nodes, off for short classification, repurposing and the
  script writer (the media spike measured 1.7× the time with no gain); let evals overrule this.
- "Thinking off" runs Claude at low effort. Test structured output against our schemas whenever a model,
  Ollama or Claude Code changes (`-m llm`, `-m claude_code`).

### Jobs, media and APIs
- Long work runs in workers, never inside a request. API returns a job id; progress goes over SSE.
- Make steps idempotent: cache WAVs by hash(narration + voice + speed), renders by hash(composition), library descriptions by file hash.
- Render gets user media only through `search_library`: the LLM picks `asset_id`s from search results, never file paths.
- Editing a scene's narration marks only that scene's clip and render as stale.
- Status values come from one shared enum (`done`, `needs_you`, `running`, `not_started`, `failed`) used by API and web.
- API responses are typed (Pydantic in, Pydantic out); generate the web client types from OpenAPI.

### Frontend
- shadcn components first; no custom styling where a component exists.
- Server components by default; client components only for interactivity and live job state.
- Every page works at phone width; real buttons/links; `aria-current` on active nav and tabs; text contrast ≥ 4.5:1.
- Loading states use `Skeleton`; errors show a clear message and a retry.

### Testing and evals
- Unit-test nodes with fake/scripted LLMs (no network, no cost). Integration tests hit local Ollama only when marked `@pytest.mark.llm`, Claude Code only when marked
  `@pytest.mark.claude_code`.
- Evals cover: hook strength, factual accuracy vs sources, "sounds like me", platform-fit, render QA pass rate. Run before merging prompt or model changes.

### Style
- Python: ruff + mypy strict on `graph/` and `api/`; type hints everywhere; small functions.
- TypeScript: strict mode; no `any`; colocate components with their route when used once.
- Names describe what things are in the product (topic, video, scene, clip, render), not implementation details.
