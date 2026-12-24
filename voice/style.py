"""The voice and style guide the script writer follows (voice/style_guide.md)."""

import re
from pathlib import Path

STYLE_GUIDE = Path(__file__).with_name("style_guide.md")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def load_style_guide(path: Path = STYLE_GUIDE) -> str:
    """The guide without its editing notes (HTML comments). Read per job, so edits apply."""
    return COMMENT.sub("", path.read_text()).strip()
