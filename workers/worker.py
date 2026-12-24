"""The worker process: `make worker`. Takes jobs off the queue and runs them one at a time."""

import asyncio
import logging
import socket
from collections.abc import Awaitable, Callable

from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from api.config import get_settings
from api.db.session import make_engine, make_sessionmaker
from graph.checkpointer import open_checkpointer
from graph.llm import ConfiguredModels
from graph.tracing import configure_tracing
from workers import heartbeat, queue
from workers.context import Services
from workers.runner import run_job

log = logging.getLogger("workers")
REDIS_RETRY_SECONDS = 2

Process = Callable[[queue.QueuedJob], Awaitable[None]]


async def main() -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    sessionmaker = make_sessionmaker(engine)
    redis = queue.connect_redis(settings.redis_url)
    name = f"worker-{socket.gethostname()}"
    models = ConfiguredModels(
        by_node={"assess_topic": settings.model_analyze}, ollama_url=settings.ollama_url
    )
    if configure_tracing(settings.langsmith_api_key, settings.langsmith_project):
        log.info("LangSmith tracing on (project %s)", settings.langsmith_project)

    beating = asyncio.create_task(heartbeat.keep_beating(redis, name))
    try:
        async with open_checkpointer(settings.database_url) as checkpointer:
            services = Services(checkpointer=checkpointer, models=models)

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
