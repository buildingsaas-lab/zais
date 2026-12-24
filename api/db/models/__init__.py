"""All DB models. Importing this package registers every table on `Base.metadata`."""

from api.db.models.jobs import Job
from api.db.models.library import AssetUsage, CueRole, LibraryAsset, LibraryKind
from api.db.models.media import Asset, Clip, Platform, Render, RenderBackend, VoiceProvider
from api.db.models.topics import Scene, Topic, Video

__all__ = [
    "Asset",
    "AssetUsage",
    "Clip",
    "CueRole",
    "Job",
    "LibraryAsset",
    "LibraryKind",
    "Platform",
    "Render",
    "RenderBackend",
    "Scene",
    "Topic",
    "Video",
    "VoiceProvider",
]
