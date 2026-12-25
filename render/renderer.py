"""The render backend interface: check a composition, then render it to an MP4.

HyperFrames is the first backend; Remotion comes later behind the same interface.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

Quality = Literal["draft", "standard", "high"]
Resolution = Literal["1080p", "4k"]


@dataclass(frozen=True)
class OutputSettings:
    quality: Quality = "standard"
    fps: Literal[30, 60] = 30
    resolution: Resolution = "1080p"


@dataclass(frozen=True)
class Finding:
    """One thing the composition check found."""

    severity: Literal["error", "warning"]
    code: str
    message: str
    scene: str | None = None  # composition id ("s03"), when the finding names a scene file


@dataclass(frozen=True)
class CheckReport:
    findings: list[Finding] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [finding for finding in self.findings if finding.severity == "error"]

    @property
    def ok(self) -> bool:
        return not self.errors


class RenderError(Exception):
    """The backend couldn't render; the message says why."""


class Renderer(Protocol):
    name: str

    async def check(self, project: Path) -> CheckReport: ...

    async def render(self, project: Path, output: Path, settings: OutputSettings) -> None: ...

    async def snapshot(self, project: Path, times: list[float], folder: Path) -> list[Path]:
        """PNG frames of the project at `times` (seconds), in order, written into `folder`."""
        ...
