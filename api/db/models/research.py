"""The research pack: sources read on the web, their embedded chunks, and the facts taken from
them. Sources are shared across topics (keyed by URL); facts belong to one topic."""

import uuid
from enum import StrEnum

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.db.base import Base, IdMixin, TimestampMixin, enum_type

# The size of MODEL_EMBED's vectors (qwen3-embedding:0.6b). A different model needs a migration.
EMBEDDING_SIZE = 1024


class SourceKind(StrEnum):
    WEB = "web"
    DOCS = "docs"
    GITHUB = "github"
    PAPER = "paper"


class Verdict(StrEnum):
    SUPPORTED = "supported"
    DISPUTED = "disputed"
    UNSOURCED = "unsourced"


class Source(IdMixin, TimestampMixin, Base):
    """A page, repository or paper, read once and reused by any topic that finds it again."""

    __tablename__ = "sources"

    url: Mapped[str] = mapped_column(unique=True)  # normalised (research/fetch.py)
    kind: Mapped[SourceKind] = mapped_column(enum_type(SourceKind, "source_kind"))
    title: Mapped[str]
    content_hash: Mapped[str] = mapped_column(String(64))  # sha256 of the text

    chunks: Mapped[list["SourceChunk"]] = relationship(
        back_populates="source", cascade="all, delete-orphan", order_by="SourceChunk.position"
    )


class SourceChunk(IdMixin, Base):
    """A piece of a source's text and its embedding, for finding the passages behind a claim."""

    __tablename__ = "source_chunks"
    __table_args__ = (
        UniqueConstraint("source_id", "position"),
        Index(
            "ix_source_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    position: Mapped[int]
    text: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_SIZE))

    source: Mapped[Source] = relationship(back_populates="chunks")


class TopicSource(Base):
    """A source in a topic's research pack."""

    __tablename__ = "topic_sources"

    topic_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True
    )


class Fact(IdMixin, TimestampMixin, Base):
    """A claim from a topic's research, its source, and the fact check's verdict on it."""

    __tablename__ = "facts"
    __table_args__ = (UniqueConstraint("topic_id", "position"),)

    topic_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    position: Mapped[int]
    kind: Mapped[SourceKind] = mapped_column(enum_type(SourceKind, "source_kind"))
    question: Mapped[str]
    claim: Mapped[str]
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sources.id", ondelete="SET NULL")
    )
    verdict: Mapped[Verdict] = mapped_column(enum_type(Verdict, "verdict"))
    verdict_reason: Mapped[str]
    # 1 for the first check; 2 if it was checked again against newly found sources.
    check_round: Mapped[int] = mapped_column(default=1, server_default="1")
