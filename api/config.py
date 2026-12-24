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

    # Models, per graph node, as `provider:model` (see graph/llm.py).
    model_analyze: str = "ollama:qwen3:8b"
    model_research: str = "ollama:qwen3:8b"
    model_fact_check: str = "ollama:qwen3:8b"
    model_plan: str = "ollama:qwen3:8b"
    model_script: str = "ollama:qwen3:8b"
    # Embeds research sources (and, from M7.5, library assets). Its size fixes the vector columns.
    model_embed: str = "ollama:qwen3-embedding:0.6b"
    ollama_url: str = "http://localhost:11434"

    # Research (M5): web search through the local SearXNG; a GitHub token only raises rate limits.
    searxng_url: str = "http://localhost:8888"
    github_token: str = ""

    # LangSmith tracing: on when a key is set.
    langsmith_api_key: str = ""
    langsmith_project: str = "zais"


@lru_cache
def get_settings() -> Settings:
    return Settings()
