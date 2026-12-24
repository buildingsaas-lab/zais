"""The worker process: `make worker`. Takes jobs off the queue and runs them one at a time."""

import asyncio
import logging
import socket

from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from api.config import get_settings
from api.db.session import make_engine, make_sessionmaker
from workers import queue
from workers.runner import run_job

log = logging.getLogger("workers")
REDIS_RETRY_SECONDS = 2


async def main() -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    sessionmaker = make_sessionmaker(engine)
    redis = queue.connect_redis(settings.redis_url)
    name = f"worker-{socket.gethostname()}"

    async def process(queued: queue.QueuedJob) -> None:
        log.info("Running job %s", queued.job_id)
        await run_job(queued.job_id, sessionmaker, redis, pause=asyncio.sleep)
        await queue.ack(redis, queued)

    try:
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
    finally:
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    asyncio.run(main())
