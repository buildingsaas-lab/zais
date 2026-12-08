# Studio

Studio turns a topic into a researched, fact-checked YouTube video plus repurposed posts
(shorts, X thread, LinkedIn, newsletter, blog). It is also the build for the "Building SaaS"
LangChain/LangGraph series. See [ROADMAP.md](ROADMAP.md) for what's planned.

The repo has two apps for now:

- `api/`: FastAPI (Python 3.12, managed with [uv](https://docs.astral.sh/uv/))
- `web/`: Next.js App Router + Tailwind + shadcn/ui (managed with pnpm)

## Run it

Needs uv and pnpm (Node 20+). uv downloads Python 3.12 if you don't have it.

```sh
make install                          # uv sync + pnpm install
cp api/.env.example api/.env
cp web/.env.example web/.env.local

make api    # http://localhost:8000  (GET /health, docs at /docs)
make web    # http://localhost:3000  (shows whether the API is up)
```

## Checks

```sh
make test   # pytest + web tests
make lint   # ruff, ESLint, TypeScript
```
