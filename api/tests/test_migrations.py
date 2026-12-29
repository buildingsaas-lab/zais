import psycopg
import pytest
from alembic import command
from sqlalchemy.engine import make_url

from api.tests.database import alembic_config, libpq_url, recreate_database

pytestmark = pytest.mark.db

TABLES = {
    "topics",
    "videos",
    "scenes",
    "clips",
    "renders",
    "assets",
    "jobs",
    "library_assets",
    "logos",
    "asset_usages",
    "sources",
    "source_chunks",
    "topic_sources",
    "facts",
}


def table_names(database_url: str) -> set[str]:
    with psycopg.connect(libpq_url(make_url(database_url))) as connection:
        rows = connection.execute(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
        ).fetchall()
    return {name for (name,) in rows}


def has_vector_extension(database_url: str) -> bool:
    with psycopg.connect(libpq_url(make_url(database_url))) as connection:
        row = connection.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone()
    return row is not None


def test_migrations_upgrade_downgrade_and_upgrade_again() -> None:
    url = recreate_database("zais_test_migrations")
    config = alembic_config(url)

    command.upgrade(config, "head")
    assert table_names(url) == TABLES
    assert has_vector_extension(url)

    command.downgrade(config, "base")
    assert table_names(url) == set()
    assert not has_vector_extension(url)

    command.upgrade(config, "head")
    assert table_names(url) == TABLES


def test_models_match_migrations(database_url: str) -> None:
    # Fails when a model changed without a migration (`make migration m="..."`).
    command.check(alembic_config(database_url))


def test_db_rejects_unknown_status(db: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("INSERT INTO topics (title, status) VALUES ('x', 'paused')")
