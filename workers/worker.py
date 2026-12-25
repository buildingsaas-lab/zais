"""The worker process: `make worker`. Takes jobs off the queue and runs them one at a time."""

import asyncio
import logging
import os
import socket
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from api.config import Settings, get_settings
from api.db.models import VoiceProvider
from api.db.session import make_engine, make_sessionmaker
from api.storage import S3Store
from graph.checkpointer import open_checkpointer
from graph.claude_code import PROVIDER as CLAUDE_CODE
from graph.llm import ConfiguredModels
from graph.tracing import configure_tracing
from render.claude_code_writer import ClaudeCodeWriter
from render.hyperframes_backend import HyperFramesRenderer
from render.model_writer import ModelSceneWriter
from render.theme import BUILDING_SAAS
from render.writer import SceneWriter
from research.fetch import TIMEOUT_SECONDS, web_client
from research.researcher import LiveResearch
from research.search import SearxngSearch
from research.store import SourceStore
from voice.transcribe import WhisperTranscriber
from voice.tts import KokoroTTS
from workers import heartbeat, queue
from workers.context import Services
from workers.runner import run_job

log = logging.getLogger("workers")
REDIS_RETRY_SECONDS = 2
SCENE_WRITER_NODES = ("write_scene", "write_scene_fallback")  # tried in this order

Process = Callable[[queue.QueuedJob], Awaitable[None]]


async def main() -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    sessionmaker = make_sessionmaker(engine)
    redis = queue.connect_redis(settings.redis_url)
    name = f"worker-{socket.gethostname()}"
    models = ConfiguredModels(
        by_node=settings.models_by_node(),
        embed=settings.model_embed,
        claude_code_fallback=settings.claude_code_fallback,
        ollama_url=settings.ollama_url,
        anthropic_api_key=settings.anthropic_api_key,
    )
    if configure_tracing(settings.langsmith_api_key, settings.langsmith_project):
        log.info("LangSmith tracing on (project %s)", settings.langsmith_project)

    beating = asyncio.create_task(heartbeat.keep_beating(redis, name))
    try:
        async with (
            open_checkpointer(settings.database_url) as checkpointer,
            web_client() as web,
            httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as local,
        ):
            research = LiveResearch(
                client=web,
                search=SearxngSearch(local, settings.searxng_url),
                store=SourceStore(sessionmaker, models.embeddings()),
                github_token=settings.github_token,
            )
            services = Services(
                checkpointer=checkpointer,
                models=models,
                research=research,
                media=S3Store.from_settings(settings),
                voices={VoiceProvider.KOKORO: KokoroTTS()},  # the Qwen clone comes later
                transcriber=WhisperTranscriber(settings.whisper_model),
                renderer=HyperFramesRenderer(),
                work_dir=Path(settings.render_dir or tempfile.gettempdir()) / "zais-renders",
                scene_writers=scene_writers(settings, models),
            )

            async def process(queued: queue.QueuedJob) -> None:
                log.info("Running job %s", queued.job_id)
                await run_job(queued.job_id, sessionmaker, redis, asyncio.sleep, services)
                await queue.ack(redis, queued)

            await serve(name, redis, process)
    finally:
        beating.cancel()
        await heartbeat.stop_beating(redis, name)
        await redis.aclose()
        await engine.dispose()


def scene_writers(settings: Settings, models: ConfiguredModels) -> list[SceneWriter]:
    """MODEL_VISUALS, then MODEL_VISUALS_FALLBACK (empty: none). `claude-code:` runs Claude Code
    on its signed-in plan; anything else is a chat model, built like any node's."""
    writers: list[SceneWriter] = []
    for node in SCENE_WRITER_NODES:
        name = models.by_node[node]
        provider, _, model = name.partition(":")
        if provider == CLAUDE_CODE:
            writers.append(ClaudeCodeWriter(model, BUILDING_SAAS, cli=models.claude_code))
        elif name:
            chat = models.chat(node, think=True)
            writers.append(
                ModelSceneWriter(name, chat, BUILDING_SAAS, _missing(settings, provider))
            )
    return writers


def _missing(settings: Settings, provider: str) -> str | None:
    """What a chat model needs and lacks, so it is skipped instead of failing every scene."""
    if provider == "anthropic" and not (
        settings.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY")
    ):
        return "ANTHROPIC_API_KEY isn't set in api/.env."
    return None


async def serve(name: str, redis: Redis, process: Process) -> None:
    """Finish what a stopped worker left, then take jobs as they come."""
    await queue.ensure_group(redis)
    for left_over in await queue.reclaim(redis, name):
        await process(left_over)
    log.info("%s waiting for jobs", name)
    while True:
        try:
            next_job = await queue.claim(redis, name)
        except (RedisConnectionError, RedisTimeoutError):
            log.warning("Redis isn't answering; trying again in %s s", REDIS_RETRY_SECONDS)
            await asyncio.sleep(REDIS_RETRY_SECONDS)
            continue
        if next_job:
            await process(next_job)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    asyncio.run(main())
