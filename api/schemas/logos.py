"""API models for logos: the ones uploaded, the default, and the one a video shows."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class LogoOut(BaseModel):
    id: uuid.UUID
    name: str
    url: str  # a link to the file, for a while
    is_default: bool  # shown by videos that haven't picked a logo
    created_at: datetime


class DefaultLogo(BaseModel):
    """The logo videos show when they haven't picked one; null for the brand's mark."""

    logo_id: uuid.UUID | None


class ShownLogo(BaseModel):
    """The logo a video shows once its choice is followed through: an uploaded logo, the
    brand's mark, or none."""

    kind: Literal["uploaded", "mark", "none"]
    logo_id: uuid.UUID | None = None
    name: str = ""


class LogoBox(BaseModel):
    """Where the logo goes at the video's logo size, in px of the frame: a box at `top` and
    `right`, which the logo fits inside against its top-right corner."""

    frame_width: int
    frame_height: int
    top: int
    right: int
    width: int
    height: int
