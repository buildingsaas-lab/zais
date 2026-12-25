"""The video's frame: 16:9 for a long video, 9:16 for a short.

A frame says where scenes may draw, where the captions sit and where the channel mark goes. The
templates read its `layout` as CSS variables, and the scene writer is told it in words
(`described`). The portrait frame keeps clear of what the phone's app draws on top: icons across
the top, buttons down the right edge, and the title and description over the bottom.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

Orientation = Literal["landscape", "portrait"]


@dataclass(frozen=True)
class Frame:
    orientation: Orientation
    width: int
    height: int
    content: tuple[int, int, int, int]  # left, top, right, bottom: where scenes draw
    captions: tuple[int, int]  # the captions band: its top and bottom
    mark_corner: tuple[int, int]  # the channel mark sits right of this x and above this y
    least_text: int  # the smallest text a scene may use, in px
    grid: tuple[int, int]  # section wipe cells across and down, 120 px each
    layout: Mapping[str, int]  # px values the templates read as CSS variables (--name)
    notes: str = ""  # what else a scene writer should know about this frame

    @property
    def ratio(self) -> str:
        return "16:9" if self.orientation == "landscape" else "9:16"

    def css_variables(self) -> str:
        return "\n".join(f"        --{name}: {px}px;" for name, px in self.layout.items())

    def described(self) -> str:
        """The frame, for the scene writer's prompt."""
        left, top, right, bottom = self.content
        band_top, band_bottom = self.captions
        corner_x, corner_y = self.mark_corner
        text = (
            f"{self.width}×{self.height} ({self.ratio}). Keep everything inside x {left}–{right} "
            f"and y {top}–{bottom}. The band y {band_top}–{band_bottom} holds the captions, drawn "
            "by another layer on top: put nothing there. The top-right corner "
            f"(x > {corner_x}, y < {corner_y}) holds the channel mark: leave it empty. Text is at "
            f"least {self.least_text} px, with contrast at least 4.5:1 against what is directly "
            "behind it. Text never overflows its box."
        )
        return f"{text}\n\n{self.notes}" if self.notes else text


LANDSCAPE = Frame(
    orientation="landscape",
    width=1920,
    height=1080,
    content=(96, 54, 1824, 880),
    captions=(880, 1010),
    mark_corner=(1700, 160),
    least_text=28,
    grid=(16, 9),
    layout={
        "edge": 96,
        "mark-top": 60,
        "mark-right": 72,
        "mark-size": 72,
        "kicker-top": 72,
        "kicker-size": 28,
        "headline-top": 118,
        "headline-right": 280,
        "headline-size": 60,
        "captions-bottom": 70,
        "captions-left": 200,
        "captions-right": 200,
        "caption-size": 50,
        "title-top": 0,
        "title-bottom": 140,
        "title-side": 160,
        "title-size": 116,
        "title-max": 1600,
    },
)

PORTRAIT = Frame(
    orientation="portrait",
    width=1080,
    height=1920,
    content=(72, 260, 936, 1300),
    captions=(1340, 1580),
    mark_corner=(880, 330),
    least_text=36,
    grid=(9, 16),
    layout={
        "edge": 72,
        "mark-top": 200,
        "mark-right": 72,
        "mark-size": 64,
        "kicker-top": 260,
        "kicker-size": 36,
        "headline-top": 310,
        "headline-right": 210,
        "headline-size": 68,
        "captions-bottom": 340,
        "captions-left": 72,
        "captions-right": 160,
        "caption-size": 58,
        "title-top": 260,
        "title-bottom": 620,
        "title-side": 96,
        "title-size": 100,
        "title-max": 864,
    },
    notes=(
        "It is watched on a phone, and the app draws over everything outside that box. Build in "
        "one column, top to bottom: big type, few words a line, one thing at a time. Code is at "
        "most 28 characters a line, and a diagram runs down, not across."
    ),
)


def frame_for(video_format: str) -> Frame:
    """A short gets the 9:16 frame; a long video, 16:9."""
    return PORTRAIT if video_format == "short" else LANDSCAPE
