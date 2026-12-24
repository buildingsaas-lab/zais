"""Fixtures shared by every test folder.

Tests marked `db` or `redis` run against the compose services (`make infra`): Postgres in
throwaway databases built from the migrations, Redis in a spare database that is emptied after
each test. When a service isn't running, its tests are skipped with the reason.
"""

from collections.abc import AsyncIterator, Iterator
from urllib.parse import urlsplit

import psycopg
import pytest
import redis
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.config import Settings, get_settings
from api.db.session import make_engine, make_sessionmaker
from api.main import create_app
from api.tests.database import alembic_config, libpq_url, recreate_database

TEST_REDIS_DB = 15


@pytest.fixture(scope="session")
def database_url() -> str:
    """A migrated test database, shared by the session."""
    url = recreate_database("zais_test")
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
def db(database_url: str) -> Iterator[psycopg.Connection]:
    """A plain connection to the test database; every table is emptied after the test."""
    with psycopg.connect(libpq_url(make_url(database_url)), autocommit=True) as connection:
        yield connection
        tables = connection.execute(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' "
            "AND tablename NOT IN ('alembic_version', 'checkpoint_migrations')"
        ).fetchall()
        names = ", ".join(f'"{name}"' for (name,) in tables)
        connection.execute(f"TRUNCATE {names} CASCADE")


@pytest.fixture
async def sessionmaker(
    database_url: str, db: psycopg.Connection
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Async sessions on the test database (tables emptied after the test, by `db`)."""
    engine = make_engine(database_url)
    yield make_sessionmaker(engine)
    await engine.dispose()


@pytest.fixture
def redis_url() -> Iterator[str]:
    """A spare Redis database, emptied after the test."""
    test_url = urlsplit(get_settings().redis_url)._replace(path=f"/{TEST_REDIS_DB}").geturl()
    client = redis.Redis.from_url(test_url, socket_connect_timeout=2)
    try:
        client.ping()
    except redis.ConnectionError:
        pytest.skip(f"Redis not reachable at {test_url}; run `make infra`")
    yield test_url
    client.flushdb()
    client.close()


@pytest.fixture
def sync_redis(redis_url: str) -> Iterator[redis.Redis]:
    """A plain Redis client on the test database, for checking what a test left behind."""
    client = redis.Redis.from_url(redis_url, decode_responses=True)
    yield client
    client.close()


@pytest.fixture
def client(database_url: str, db: psycopg.Connection, redis_url: str) -> Iterator[TestClient]:
    """The API wired to the test database and test Redis."""
    app = create_app(Settings(database_url=database_url, redis_url=redis_url))
    with TestClient(app) as test_client:
        yield test_client
