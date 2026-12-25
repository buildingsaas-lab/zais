"""Filling Zais's own templates (the video, captions, wipes and the title card) with values."""

import json
from pathlib import Path

TEMPLATES = Path(__file__).parent / "templates"


def fill(template: str, **values: object) -> str:
    """Put values into a template's `{{name}}` slots; every slot must be filled."""
    text = (TEMPLATES / template).read_text()
    for name, value in values.items():
        slot = "{{" + name + "}}"
        if slot not in text:
            raise ValueError(f"{template} has no {slot}")
        text = text.replace(slot, str(value))
    if "{{" in text:
        start = text.index("{{")
        raise ValueError(f"{template} has an unfilled slot: {text[start : start + 20]}")
    return text


def script_json(data: object) -> str:
    """JSON that is safe inside a <script> tag."""
    return json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
