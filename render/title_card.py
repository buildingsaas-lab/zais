"""The title card: a scene's headline, decoding letter by letter. A scene shows it while it waits
for its writer, and keeps it when no writer could write it (docs/pipeline.md §6)."""

from html import escape

from render.frame import LANDSCAPE, Frame
from render.template import fill, script_json

SCRAMBLE = "#%&*+=<>/?!01"
WRITER = "title_card"  # what a scene's writer is recorded as when it shows the title card


def title_card(
    sid: str, section: str, headline: str, duration: float, first: bool, frame: Frame = LANDSCAPE
) -> str:
    """The scene file. `first`: frame 0 of the video, shown finished with no entrance."""
    words = []
    for number, word in enumerate(headline.split()):
        letters = "".join(_scrambled(char, number * 31 + at) for at, char in enumerate(word))
        words.append(f'<span class="word">{letters}</span>')
    markup = (
        f'      <div id="{sid}-center">\n'
        f'        <div id="{sid}-barcode"></div>\n'
        f'        <div id="{sid}-section">{escape(section)}</div>\n'
        f'        <h1 id="{sid}-title">{" ".join(words)}</h1>\n'
        f"      </div>"
    )
    return fill(
        "title.html",
        id=sid,
        width=str(frame.width),
        height=str(frame.height),
        duration=f"{duration:.3f}",
        markup=markup,
        beats=script_json({"instant": first}),
    )


def _scrambled(char: str, seed: int) -> str:
    glyphs = "".join(
        f'<span class="glyph">{escape(SCRAMBLE[(seed * 7 + k * 5) % len(SCRAMBLE)])}</span>'
        for k in range(2)
    )
    return f'<span class="ch"><span class="final">{escape(char)}</span>{glyphs}</span>'
