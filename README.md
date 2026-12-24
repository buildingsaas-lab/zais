# Zais

Zais turns a topic into a researched, fact-checked YouTube video plus repurposed posts
(shorts, X thread, LinkedIn, newsletter, blog). It is also the build for the "Building SaaS"
LangChain/LangGraph series. See [ROADMAP.md](ROADMAP.md) for what's planned.

The repo has two apps for now, plus local infra in `infra/`:

- `api/`: FastAPI (Python 3.12, managed with [uv](https://docs.astral.sh/uv/))
- `web/`: Next.js App Router + Tailwind + shadcn/ui (managed with pnpm)

## Run it

Needs uv, pnpm (Node 20+) and Docker. uv downloads Python 3.12 if you don't have it.

```sh
make install                          # uv sync + pnpm install
cp api/.env.example api/.env
cp web/.env.example web/.env.local

make infra    # Postgres + pgvector, Redis, RustFS (S3) in Docker; creates infra/.env
make migrate  # create the tables

make api    # http://localhost:8000  (GET /health, /topics, /jobs, docs at /docs)
make worker # runs queued jobs (topic analysis, renders); dummy jobs until M4
make web    # http://localhost:3000  (shows whether the API is up)
```

## Checks

```sh
make test       # pytest (DB tests need `make infra`) + web tests
make lint       # ruff, mypy, ESLint, TypeScript
make api-types  # regenerate the web client types after an API change
```
