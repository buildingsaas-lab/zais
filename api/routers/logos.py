"""Logos: upload one, pick the default, remove one. A video picks its own in its render settings."""

import hashlib
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select, update

from api.db.models import Logo, Video
from api.deps import Media, Session
from api.logos import MAX_BYTES, all_logos, image_type, logo_name, logo_out, object_key
from api.schemas.logos import DefaultLogo, LogoOut
from render.theme import BUILDING_SAAS

router = APIRouter(prefix="/logos", tags=["logos"])

LOGO_NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "Logo not found"}}
BAD_FILE: dict[int | str, dict[str, Any]] = {
    413: {"description": "The file is over 5 MB"},
    415: {"description": "The file isn't a PNG, JPEG or WebP image"},
}


@router.get("")
async def list_logos(session: Session, media: Media) -> list[LogoOut]:
    return [logo_out(logo, media) for logo in await all_logos(session)]


@router.post("", status_code=status.HTTP_201_CREATED, responses=BAD_FILE)
async def upload_logo(file: UploadFile, session: Session, media: Media) -> LogoOut:
    """Add a logo. The same file twice is one logo: the first upload is returned."""
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail="The logo is over 5 MB")
    content_type = image_type(data)
    if content_type is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="A logo is a PNG, JPEG or WebP image"
        )
    file_hash = hashlib.sha256(data).hexdigest()
    found = await session.scalar(select(Logo).where(Logo.file_hash == file_hash))
    if found:
        return logo_out(found, media)
    key = object_key(file_hash, content_type)
    await media.put(key, data, content_type)
    logo = Logo(
        name=logo_name(file.filename),
        file_hash=file_hash,
        object_key=key,
        content_type=content_type,
    )
    session.add(logo)
    await session.commit()
    return logo_out(logo, media)


@router.get("/mark", response_class=FileResponse)
async def brand_mark() -> FileResponse:
    """The brand's built-in mark: what a video shows until a logo is the default."""
    return FileResponse(BUILDING_SAAS.mark, media_type="image/png")


@router.put("/default", responses=LOGO_NOT_FOUND)
async def set_default_logo(body: DefaultLogo, session: Session, media: Media) -> list[LogoOut]:
    """Pick the logo videos show when they haven't picked one (null: the brand's mark)."""
    if body.logo_id is not None and await session.get(Logo, body.logo_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Logo not found")
    await session.execute(update(Logo).where(Logo.is_default).values(is_default=False))
    if body.logo_id is not None:
        await session.execute(update(Logo).where(Logo.id == body.logo_id).values(is_default=True))
    await session.commit()
    return [logo_out(logo, media) for logo in await all_logos(session)]


@router.delete("/{logo_id}", status_code=status.HTTP_204_NO_CONTENT, responses=LOGO_NOT_FOUND)
async def delete_logo(logo_id: uuid.UUID, session: Session, media: Media) -> None:
    """Remove a logo. Videos that showed it go back to the default logo."""
    logo = await session.get(Logo, logo_id)
    if logo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Logo not found")
    await session.execute(
        update(Video)
        .where(Video.render_settings["logo"].astext == str(logo.id))
        .values(render_settings=Video.render_settings.op("-")("logo"))
    )
    await session.delete(logo)
    await session.commit()
    await media.delete(logo.object_key)
