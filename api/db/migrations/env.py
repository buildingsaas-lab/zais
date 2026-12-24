"""Alembic environment: runs migrations against DATABASE_URL using the async engine."""

import asyncio
import logging

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

import api.db.models  # noqa: F401  (registers every table on Base.metadata)
from api.config import get_settings
from api.db.base import Base

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

config = context.config
target_metadata = Base.metadata


def database_url() -> str:
    """Tests pass a URL in `config.attributes`; otherwise use the app's settings."""
    url: str = config.attributes.get("database_url") or get_settings().database_url
    return url


def include_name(name: str | None, type_: str, _parents: object) -> bool:
    """Leave LangGraph's checkpoint tables alone: its `setup()` creates and migrates them."""
    return not (type_ == "table" and name is not None and name.startswith("checkpoint"))


def run_migrations_offline() -> None:
    """Print the SQL instead of running it (`alembic upgrade head --sql`)."""
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection, target_metadata=target_metadata, include_name=include_name
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(database_url(), poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
