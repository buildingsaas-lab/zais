"""The look every scene, caption and transition shares.

One brand for now (Building SaaS). A brand per project, picked in the app, is on the roadmap;
until then `BUILDING_SAAS` is the only theme.
"""

from dataclasses import dataclass
from pathlib import Path

THEMES_DIR = Path(__file__).parent / "themes"


@dataclass(frozen=True)
class CodeColors:
    keyword: str
    string: str
    number: str
    comment: str
    function: str
    name: str
    punctuation: str


@dataclass(frozen=True)
class Theme:
    name: str
    background: str
    surface: str  # cards and the code editor
    border: str
    text: str
    muted: str
    accent: str
    accent_ink: str  # text drawn on the accent colour
    removed: str  # diff lines taken out
    code: CodeColors
    # Fonts HyperFrames bundles, so a render needs no font download.
    display_font: str
    mono_font: str
    mark: Path  # the brand's built-in logo, top right on a video that shows no other

    def css_variables(self) -> str:
        """The theme as CSS custom properties, which every scene file reads."""
        values = {
            "bg": self.background,
            "surface": self.surface,
            "border": self.border,
            "text": self.text,
            "muted": self.muted,
            "accent": self.accent,
            "accent-ink": self.accent_ink,
            "removed": self.removed,
            "code-keyword": self.code.keyword,
            "code-string": self.code.string,
            "code-number": self.code.number,
            "code-comment": self.code.comment,
            "code-function": self.code.function,
            "code-name": self.code.name,
            "code-punctuation": self.code.punctuation,
            "display": f'"{self.display_font}", sans-serif',
            "mono": f'"{self.mono_font}", monospace',
        }
        return "\n".join(f"  --{key}: {value};" for key, value in values.items())

    def described(self) -> str:
        """The colour variables as a scene writer reads them: name, value and what it is for."""
        uses = [
            ("bg", self.background, "the background"),
            ("surface", self.surface, "cards and code editors"),
            ("border", self.border, "borders and quiet lines"),
            ("text", self.text, "text"),
            ("muted", self.muted, "secondary text"),
            ("accent", self.accent, "the one thing that matters"),
            ("accent-ink", self.accent_ink, "text on the accent"),
            ("removed", self.removed, "removed or blocked"),
        ]
        code = ", ".join(
            f"--code-{name}" for name in ("keyword", "string", "number", "comment", "function")
        )
        lines = [f"- --{name} {value}: {use}" for name, value, use in uses]
        return "\n".join([*lines, f"- code colours: {code}, --code-name, --code-punctuation"])


# Colours sampled from the channel's logo and wallpaper.
BUILDING_SAAS = Theme(
    name="Building SaaS",
    background="#2a2a2a",
    surface="#1f1f1f",
    border="#3d3d3d",
    text="#ffffff",
    muted="#a3a3a3",
    accent="#b3ee07",
    accent_ink="#1f1f1f",
    removed="#ff7a7a",
    code=CodeColors(
        keyword="#b3ee07",
        string="#e9c46a",
        number="#f4a261",
        comment="#8a8a8a",
        function="#ffffff",
        name="#d6d6d6",
        punctuation="#a3a3a3",
    ),
    display_font="Outfit",
    mono_font="JetBrains Mono",
    mark=THEMES_DIR / "buildingsaas" / "mark.png",
)
