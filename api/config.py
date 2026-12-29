from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables and api/.env."""

    model_config = SettingsConfigDict(env_file="api/.env", extra="ignore")

    web_origin: str = "http://localhost:3000"
    database_url: str = "postgresql+psycopg://zais:zais@localhost:5434/zais"
    redis_url: str = "redis://localhost:6379/0"
    # Spend limit for one job, in dollars; a job pauses and asks once it passes this.
    job_budget_usd: float = 1.00

    # Models, per graph node, as `provider:model` (see graph/llm.py): `claude-code:claude-...` runs
    # Claude Code on its signed-in plan, `anthropic:claude-...` calls the API (priced in
    # workers/budget.py), `ollama:...` runs locally. Sonnet for the nodes that make many calls,
    # Opus where the writing and the checking happen.
    model_analyze: str = "claude-code:claude-sonnet-5-5"
    model_research: str = "claude-code:claude-sonnet-5-5"
    model_fact_check: str = "claude-code:claude-opus-5-5"
    model_plan: str = "claude-code:claude-sonnet-5-5"
    model_script: str = "claude-code:claude-opus-5-5"
    # While Claude Code can't answer (plan out of usage, signed out), a node set to it uses the same
    # model through this provider: `anthropic` (the API key below, billed) or empty (the job fails).
    claude_code_fallback: str = "anthropic"
    # The scene writer, and the one tried when it can't write (render/writer.py). `claude-code:`
    # runs Claude Code on its signed-in plan; an empty fallback means none. A scene no writer
    # could write shows its title card.
    model_visuals: str = "claude-code:claude-opus-5-5"
    model_visuals_fallback: str = "anthropic:claude-opus-5-5"
    # Embeds research sources (and, from M7.5, library assets). Its size fixes the vector columns.
    model_embed: str = "ollama:qwen3-embedding:0.6b"
    ollama_url: str = "http://localhost:11434"
    # For `anthropic:` models; empty means the Claude SDK reads ANTHROPIC_API_KEY from the shell.
    anthropic_api_key: str = ""

    # Research (M5): web search through the local SearXNG; a GitHub token only raises rate limits.
    searxng_url: str = "http://localhost:8888"
    github_token: str = ""

    # Media store: S3, served by RustFS locally (`make infra`). Defaults match infra/.env.example.
    s3_url: str = "http://localhost:9000"
    s3_access_key: str = "zais"
    s3_secret_key: str = "zais-local-secret"
    s3_bucket: str = "zais-media"

    # Voiceover (M7): faster-whisper times every clip's words (see docs/pipeline.md §5).
    whisper_model: str = "small.en"

    # Render (M8): where render jobs write HyperFrames projects; empty means the system temp folder.
    render_dir: str = ""

    # LangSmith tracing: on when a key is set.
    langsmith_api_key: str = ""
    langsmith_project: str = "zais"

    def models_by_node(self) -> dict[str, str]:
        """The model each graph node asks for (graph/llm.py), from the settings above."""
        return {
            "assess_topic": self.model_analyze,
            "plan_research": self.model_plan,
            "research_worker": self.model_research,
            "fact_check": self.model_fact_check,
            "plan_episodes": self.model_plan,
            "plan_shorts": self.model_plan,
            "write_script": self.model_script,
            "pick_shorts": self.model_script,
            "write_scene": self.model_visuals,
            "write_scene_fallback": self.model_visuals_fallback,
            "check_coverage": self.model_fact_check,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
