"""Fixtures for tests that need Postgres (marked `db`).

They run against the compose Postgres (`make infra`), in throwaway databases built from the
migrations. When Postgres isn't running, those tests are skipped with the reason.
"""

from collections.abc import Iterator

import psycopg
import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from api.config import Settings
from api.main import create_app
from api.tests.database import alembic_config, libpq_url, recreate_database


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
            "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
        ).fetchall()
        names = ", ".join(f'"{name}"' for (name,) in tables)
        connection.execute(f"TRUNCATE {names} CASCADE")


@pytest.fixture
def client(database_url: str, db: psycopg.Connection) -> Iterator[TestClient]:
    """The API wired to the test database."""
    app = create_app(Settings(database_url=database_url))
    with TestClient(app) as test_client:
        yield test_client
