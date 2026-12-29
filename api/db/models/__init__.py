"""All DB models. Importing this package registers every table on `Base.metadata`."""

from api.db.models.brand import Logo
from api.db.models.jobs import Job, JobKind, StopReason
from api.db.models.library import AssetUsage, CueRole, LibraryAsset, LibraryKind
from api.db.models.media import Asset, Clip, Platform, Render, RenderBackend, VoiceProvider
from api.db.models.research import (
    EMBEDDING_SIZE,
    Fact,
    Source,
    SourceChunk,
    SourceKind,
    TopicSource,
    Verdict,
)
from api.db.models.topics import Scene, SceneVisual, Topic, TopicFormat, Video, VideoFormat

__all__ = [
    "EMBEDDING_SIZE",
    "Asset",
    "AssetUsage",
    "Clip",
    "CueRole",
    "Fact",
    "Job",
    "JobKind",
    "LibraryAsset",
    "LibraryKind",
    "Logo",
    "Platform",
    "Render",
    "RenderBackend",
    "Scene",
    "SceneVisual",
    "Source",
    "SourceChunk",
    "SourceKind",
    "StopReason",
    "Topic",
    "TopicFormat",
    "TopicSource",
    "Verdict",
    "Video",
    "VideoFormat",
    "VoiceProvider",
]
