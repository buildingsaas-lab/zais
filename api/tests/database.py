"""Helpers for tests that need Postgres: throwaway databases built from the migrations."""

import psycopg
import pytest
from alembic.config import Config
from sqlalchemy.engine import URL, make_url

from api.config import get_settings


def libpq_url(url: URL) -> str:
    """A SQLAlchemy URL as a plain postgresql:// URL that psycopg accepts."""
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def recreate_database(name: str) -> str:
    """Drop and create an empty database; return its SQLAlchemy URL."""
    base = make_url(get_settings().database_url)
    try:
        admin = psycopg.connect(
            libpq_url(base.set(database="postgres")), autocommit=True, connect_timeout=2
        )
    except psycopg.OperationalError:
        pytest.skip(f"Postgres not reachable at {base.host}:{base.port}; run `make infra`")
    with admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{name}"')
    return base.set(database=name).render_as_string(hide_password=False)


def alembic_config(database_url: str) -> Config:
    config = Config(toml_file="pyproject.toml")
    config.attributes["database_url"] = database_url
    return config
