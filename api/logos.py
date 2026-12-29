"""Logos: checking an uploaded file, and which logo a video shows.

A video's render settings pick a logo: an uploaded one by id, the brand's mark, none, or "default"
(the uploaded logo marked default, else the brand's mark). An uploaded logo is stored by its
content's hash, so a composition names it by media key, like a voice clip, and a new file makes
the render stale.
"""

import uuid
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import Logo
from api.schemas.logos import LogoBox, LogoOut, ShownLogo
from api.schemas.render import RenderSettings
from api.storage import MediaStore
from render.frame import Frame
from render.logo import LogoSize, VideoLogo
from render.theme import BUILDING_SAAS

MAX_BYTES = 5 * 1024 * 1024
LOGO_KEY_PREFIX = "logos/"  # where uploaded logos are in the media store
SUFFIXES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}

# What a video's choice comes to: an uploaded logo, the brand's mark, or no logo.
Choice = Logo | Literal["mark"] | None


def image_type(data: bytes) -> str | None:
    """The file's type from its first bytes (PNG, JPEG or WebP), or None for anything else."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def object_key(file_hash: str, content_type: str) -> str:
    return f"{LOGO_KEY_PREFIX}{file_hash}{SUFFIXES[content_type]}"


def logo_name(filename: str | None) -> str:
    """A logo is named after its file, without the extension."""
    stem = (filename or "").rsplit("/", 1)[-1].rsplit(".", 1)[0].strip()
    return stem[:80] or "Logo"


async def all_logos(session: AsyncSession) -> list[Logo]:
    return list(await session.scalars(select(Logo).order_by(Logo.created_at, Logo.name)))


async def default_logo(session: AsyncSession) -> Logo | None:
    found: Logo | None = await session.scalar(select(Logo).where(Logo.is_default))
    return found


async def chosen_logo(session: AsyncSession, settings: RenderSettings) -> Choice:
    """The logo a video's settings come to. A logo that is gone counts as the default."""
    if settings.logo == "none":
        return None
    if settings.logo == "mark":
        return "mark"
    if isinstance(settings.logo, uuid.UUID) and (logo := await session.get(Logo, settings.logo)):
        return logo
    return await default_logo(session) or "mark"


def video_logo(choice: Choice, size: LogoSize) -> VideoLogo | None:
    """The logo as a composition takes it."""
    if choice is None:
        return None
    if choice == "mark":
        return VideoLogo(file=BUILDING_SAAS.mark, size=size)
    return VideoLogo(media_key=choice.object_key, size=size)


def shown_logo(choice: Choice) -> ShownLogo:
    if choice is None:
        return ShownLogo(kind="none")
    if choice == "mark":
        return ShownLogo(kind="mark", name=f"{BUILDING_SAAS.name} mark")
    return ShownLogo(kind="uploaded", logo_id=choice.id, name=choice.name)


def logo_out(logo: Logo, media: MediaStore) -> LogoOut:
    return LogoOut(
        id=logo.id,
        name=logo.name,
        url=media.link(logo.object_key),
        is_default=logo.is_default,
        created_at=logo.created_at,
    )


def logo_box(frame: Frame, size: LogoSize) -> LogoBox:
    width, height = frame.logo_box(size)
    return LogoBox(
        frame_width=frame.width,
        frame_height=frame.height,
        top=frame.layout["logo-top"],
        right=frame.layout["logo-right"],
        width=width,
        height=height,
    )
