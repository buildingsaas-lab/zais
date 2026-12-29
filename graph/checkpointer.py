"""The Postgres checkpointer: saves graph state after every node, keyed by `thread_id` (job id).

LangGraph creates and migrates its own tables (`setup()`); Alembic leaves them alone.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from sqlalchemy.engine import make_url

from graph import schemas

# State holds these Pydantic models; the serializer loads only types it was told about.
STATE_TYPES = [
    ("graph.schemas", model.__name__)
    for model in (
        schemas.TopicInput,
        schemas.Breadth,
        schemas.TopicAssessment,
        schemas.DecisionSignal,
        schemas.TopicDecision,
        schemas.TokenUsage,
        schemas.ResearchQuestion,
        schemas.ResearchPlan,
        schemas.ResearchFact,
        schemas.FactCheck,
        schemas.PlannedVideo,
        schemas.EpisodePlan,
        schemas.VideoInput,
        schemas.ScriptFact,
        schemas.SceneClaim,
        schemas.ScriptScene,
        schemas.ShortIdea,
        schemas.ShortPlan,
    )
]


def serializer() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=STATE_TYPES)


def checkpointer_url(database_url: str) -> str:
    """Our SQLAlchemy URL as the plain postgresql:// URL psycopg expects."""
    url = make_url(database_url).set(drivername="postgresql")
    return url.render_as_string(hide_password=False)


@asynccontextmanager
async def open_checkpointer(database_url: str) -> AsyncIterator[AsyncPostgresSaver]:
    async with AsyncPostgresSaver.from_conn_string(
        checkpointer_url(database_url), serde=serializer()
    ) as checkpointer:
        await checkpointer.setup()
        yield checkpointer
