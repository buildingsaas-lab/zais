"""The video's frame: 16:9 for a long video, 9:16 for a short.

A frame says where scenes may draw, where the captions sit and how big the logo is at each size
(top right, render/logo.py). The templates read its `layout` as CSS variables, and the scene writer
is told it in words (`described`, `heading`). The portrait frame keeps clear of what the phone's
app draws on top: icons across the top, buttons down the right edge, and the title and description
over the bottom.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from render.logo import LogoSize

Orientation = Literal["landscape", "portrait"]


@dataclass(frozen=True)
class Frame:
    orientation: Orientation
    width: int
    height: int
    content: tuple[int, int, int, int]  # left, top, right, bottom: where scenes draw
    captions: tuple[int, int]  # the captions band: its top and bottom
    # The logo's box at each size (most width, height): it sits at logo-top, logo-right.
    logo_boxes: Mapping[LogoSize, tuple[int, int]]
    stage_top: int  # while the heading shows, a scene draws below this y
    least_text: int  # the smallest text a scene may use, in px
    grid: tuple[int, int]  # section wipe cells across and down, 120 px each
    layout: Mapping[str, int]  # px values the templates read as CSS variables (--name)
    notes: str = ""  # what else a scene writer should know about this frame

    @property
    def ratio(self) -> str:
        return "16:9" if self.orientation == "landscape" else "9:16"

    def css_variables(self) -> str:
        return "\n".join(f"        --{name}: {px}px;" for name, px in self.layout.items())

    def logo_box(self, size: LogoSize) -> tuple[int, int]:
        return self.logo_boxes[size]

    @property
    def logo_corner(self) -> tuple[int, int]:
        """The corner the logo may fill at its largest: right of this x and above this y."""
        width = max(box[0] for box in self.logo_boxes.values())
        height = max(box[1] for box in self.logo_boxes.values())
        return self.width - self.layout["logo-right"] - width, self.layout["logo-top"] + height

    def heading(self) -> str:
        """Where the template puts a scene's heading, for the scene writer's prompt."""
        return (
            f"the kicker at top {self.layout['kicker-top']} px, the headline at top "
            f"{self.layout['headline-top']} px, both from left {self.layout['edge']} px"
        )

    def described(self) -> str:
        """The frame, for the scene writer's prompt."""
        left, top, right, bottom = self.content
        band_top, band_bottom = self.captions
        corner_x, corner_y = self.logo_corner
        text = (
            f"{self.width}×{self.height} ({self.ratio}). Keep everything inside x {left}–{right} "
            f"and y {top}–{bottom}. The band y {band_top}–{band_bottom} holds the captions, drawn "
            "by another layer on top: put nothing there. The top-right corner "
            f"(x > {corner_x}, y < {corner_y}) holds the channel's logo: leave it empty. Text is "
            f"at least {self.least_text} px, with contrast at least 4.5:1 against what is directly "
            "behind it. Text never overflows its box."
        )
        return f"{text}\n\n{self.notes}" if self.notes else text


LANDSCAPE = Frame(
    orientation="landscape",
    width=1920,
    height=1080,
    content=(96, 54, 1824, 880),
    captions=(880, 1010),
    # Medium fits a square mark at 72 px, as before; a wordmark is held to the box's width.
    logo_boxes={"small": (220, 52), "medium": (280, 72), "large": (340, 96)},
    stage_top=220,
    least_text=28,
    grid=(16, 9),
    layout={
        "edge": 96,
        "logo-top": 60,
        "logo-right": 72,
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
    # Below the app's icons, above the kicker: a wide logo stays clear of the heading.
    logo_boxes={"small": (200, 48), "medium": (260, 64), "large": (320, 80)},
    stage_top=480,  # a two-line headline ends near y 460
    least_text=36,
    grid=(9, 16),
    layout={
        "edge": 72,
        "logo-top": 200,
        "logo-right": 72,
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
