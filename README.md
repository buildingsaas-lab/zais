# Zais

Zais turns a topic into a researched, fact-checked YouTube video plus repurposed posts
(shorts, X thread, LinkedIn, newsletter, blog). It is also the build for the "Building SaaS"
LangChain/LangGraph series. See [ROADMAP.md](ROADMAP.md) for what's planned.

The repo has two apps for now, plus local infra in `infra/`:

- `api/`: FastAPI (Python 3.12, managed with [uv](https://docs.astral.sh/uv/))
- `web/`: Next.js App Router + Tailwind + shadcn/ui (managed with pnpm)

## Run it

Needs uv, pnpm (Node 20+), Docker, and ffmpeg + espeak-ng for the voiceover (`brew install ffmpeg espeak-ng`).
uv downloads Python 3.12 if you don't have it.

```sh
make install                          # uv sync + pnpm install
cp api/.env.example api/.env
cp web/.env.example web/.env.local

make infra    # Postgres + pgvector, Redis, RustFS (S3), SearXNG (web search) in Docker; creates infra/.env
make migrate  # create the tables
ollama pull qwen3:8b               # the local model (Ollama must be running: https://ollama.com)
ollama pull qwen3-embedding:0.6b   # embeds research sources
# Kokoro-82M (voiceover) and faster-whisper small.en (word timings) download from Hugging Face on first use.
# Renders run the HyperFrames CLI through npx (Node 22+, pinned version, telemetry off) and need ffmpeg.

make api    # http://localhost:8000  (GET /health, /topics, /videos, /jobs, docs at /docs)
make worker # runs queued jobs: topic analysis + research, scripts (LangGraph + local model),
            # voiceovers (Kokoro + faster-whisper), visual plans, renders (HyperFrames)
make web    # http://localhost:3000  (shows whether the API is up)
```

Run all three, each in its own terminal. Without `make worker`, new topics stay queued.

## Checks

```sh
make test       # pytest (DB tests need `make infra`) + web tests
uv run pytest -m llm  # opt-in: the topic and script graphs against the local model (canned sources, no web)
uv run pytest -m hyperframes  # opt-in: every scene design through the real HyperFrames check
uv run pytest -m tts  # opt-in: Kokoro speaks a passage and faster-whisper times every word
make lint       # ruff, mypy, ESLint, TypeScript
make api-types  # regenerate the web client types after an API change
```
