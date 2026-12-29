"""The logo a video shows in its top-right corner, over every scene.

It is the brand's built-in mark (a file in this repo) or a logo the creator uploaded (a file in the
media store, named by its content's hash, so the API can hash a composition without downloading
it). It is drawn to fit its box, right-aligned, so a square mark and a wide wordmark both work;
the frame says how big the box is at each size (render/frame.py).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

LogoSize = Literal["small", "medium", "large"]


@dataclass(frozen=True)
class VideoLogo:
    file: Path | None = None  # the brand's mark, in this repo
    media_key: str | None = None  # an uploaded logo: logos/<file hash>.<ext>
    size: LogoSize = "medium"

    def __post_init__(self) -> None:
        if (self.file is None) == (self.media_key is None):
            raise ValueError("A logo is a file or a media key, not both or neither")

    @property
    def path(self) -> str:
        """Where the logo goes in the project."""
        source = self.media_key or str(self.file)
        return f"assets/brand/logo{Path(source).suffix.lower()}"
