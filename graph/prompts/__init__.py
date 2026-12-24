"""Prompts live here as versioned files: `{name}.v{version}.md`.

Each file starts with a header listing the variables it expects. Loading checks that the text
uses exactly those, so a renamed variable fails at startup instead of reaching the model.
"""

from dataclasses import dataclass
from pathlib import Path
from string import Formatter

PROMPTS_DIR = Path(__file__).parent


class PromptError(ValueError):
    pass


@dataclass(frozen=True)
class Prompt:
    name: str
    version: int
    variables: frozenset[str]
    text: str

    def render(self, **values: object) -> str:
        if set(values) != self.variables:
            raise PromptError(
                f"{self.name} v{self.version} expects {sorted(self.variables)}, "
                f"got {sorted(values)}"
            )
        return self.text.format(**values)


def _header(lines: list[str]) -> dict[str, str]:
    return {key.strip(): value.strip() for key, _, value in (line.partition(":") for line in lines)}


def load_prompt(name: str, version: int) -> Prompt:
    path = PROMPTS_DIR / f"{name}.v{version}.md"
    _, header, text = path.read_text().split("---\n", 2)
    fields = _header(header.strip().splitlines())
    variables = frozenset(v.strip() for v in fields["variables"].split(","))
    used = {field for _, field, _, _ in Formatter().parse(text) if field}
    if used != variables:
        raise PromptError(f"{path.name} declares {sorted(variables)} but uses {sorted(used)}")
    return Prompt(name=name, version=version, variables=variables, text=text.strip())
