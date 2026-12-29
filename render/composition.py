"""Compose: written scenes and their voice clips become a HyperFrames project.

The rules from the media spike (docs/pipeline.md §7): every clip has an explicit duration, one
caption group is on screen at a time, frame 0 shows the first scene, and GSAP is vendored so a
render needs no network. Each scene's file is the HTML its writer wrote (render/writer.py).
"""

import hashlib
import json
import re
import shutil
from collections.abc import Mapping
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from render.frame import LANDSCAPE, Frame
from render.logo import VideoLogo
from render.renderer import OutputSettings
from render.template import fill, script_json
from render.theme import Theme
from render.timing import CaptionWord, ScenePlacement, caption_groups, place_scenes
from voice.timestamps import WordTiming

VENDOR = Path(__file__).parent / "vendor"
WIPE = 0.9  # seconds a section wipe lasts, centred on the cut


@dataclass(frozen=True)
class VideoScene:
    """A scene ready to render: approved narration, its voice clip and its scene file."""

    section: str
    headline: str
    html: str  # compositions/sNN.html, as its writer wrote it
    audio_key: str  # the clip's WAV in the media store; its name is its content's hash
    clip_duration: float
    words: list[WordTiming] = field(default_factory=list)


@dataclass(frozen=True)
class Composition:
    """A HyperFrames project as data. Voice clips are named by media key, not copied, so the API
    can hash a composition without downloading any audio."""

    files: dict[str, str]  # project path -> text
    assets: dict[str, Path]  # project path -> file in this repo (GSAP, the brand's mark)
    media: dict[str, str]  # project path -> media key (voice clips, an uploaded logo)
    duration: float

    def digest(self) -> str:
        """hash(composition): same files in, same video out."""
        sha = hashlib.sha256()
        for path in sorted(self.files):
            sha.update(f"{path}\n{self.files[path]}\n".encode())
        for path in sorted(self.assets):
            sha.update(f"{path}\n{_file_sha(self.assets[path])}\n".encode())
        for path in sorted(self.media):
            sha.update(f"{path}\n{self.media[path]}\n".encode())
        return sha.hexdigest()

    def write(self, folder: Path, downloaded: Mapping[str, Path]) -> None:
        """Write the project into `folder`, with each media key's file from `downloaded`."""
        if folder.exists():
            shutil.rmtree(folder)
        for path, text in self.files.items():
            _target(folder, path).write_text(text)
        for path, source in self.assets.items():
            shutil.copyfile(source, _target(folder, path))
        for path, key in self.media.items():
            shutil.copyfile(downloaded[key], _target(folder, path))


def render_key(composition: Composition, output: OutputSettings, renderer: str) -> str:
    """The render cache key: the composition, how it is encoded, and by which backend."""
    settings = f"{output.quality}/{output.fps}/{output.resolution}"
    if output.orientation != "landscape":  # landscape keys stay as they were
        settings += f"/{output.orientation}"
    return hashlib.sha256(f"{composition.digest()}\n{settings}\n{renderer}".encode()).hexdigest()


def scene_id(number: int) -> str:
    return f"s{number:02d}"


def compose(
    scenes: list[VideoScene],
    theme: Theme,
    gap: float,
    frame: Frame = LANDSCAPE,
    logo: VideoLogo | None = None,
) -> Composition:
    """The whole video: scenes end to end, a wipe at each change of section, and the logo (if
    the video shows one) over all of it."""
    placements, duration = place_scenes([scene.clip_duration for scene in scenes], gap)
    numbered = list(enumerate(zip(scenes, placements, strict=True), start=1))
    return _project(numbered, duration, theme, frame, wipes=True, logo=logo)


def compose_scene(
    scenes: list[VideoScene], number: int, theme: Theme, gap: float, frame: Frame = LANDSCAPE
) -> Composition:
    """One scene on its own, as its writer works on it: the scene from 0 s, with its voice and
    captions where they fall in the video. Scene 1 keeps its lead-in; times are scene time. No
    logo: the scene is written, and its stills kept, whichever logo the video shows."""
    placements, _ = place_scenes([scene.clip_duration for scene in scenes], gap)
    place = placements[number - 1]
    local = ScenePlacement(
        start=0.0, voice_start=place.voice_start - place.start, length=place.length
    )
    scene = (number, (scenes[number - 1], local))
    return _project([scene], place.length, theme, frame, wipes=False, logo=None)


def scene_placement(scenes: list[VideoScene], number: int, gap: float) -> ScenePlacement:
    placements, _ = place_scenes([scene.clip_duration for scene in scenes], gap)
    return placements[number - 1]


def _project(
    numbered: list[tuple[int, tuple[VideoScene, ScenePlacement]]],
    duration: float,
    theme: Theme,
    frame: Frame,
    wipes: bool,
    logo: VideoLogo | None,
) -> Composition:
    files: dict[str, str] = {"hyperframes.json": json.dumps({"paths": {"assets": "assets"}})}
    assets = {"assets/vendor/gsap.min.js": VENDOR / "gsap.min.js"}
    media: dict[str, str] = {}
    if logo is not None and logo.file is not None:
        assets[logo.path] = logo.file
    elif logo is not None and logo.media_key is not None:
        media[logo.path] = logo.media_key
    hosts, wipe_hosts, voice, captions = [], [], [], []
    previous: VideoScene | None = None
    for number, (scene, place) in numbered:
        sid = scene_id(number)
        files[f"compositions/{sid}.html"] = with_length(scene.html, sid, place.length)
        hosts.append(_host(sid, place.start, place.length, 1, frame))
        media[f"assets/voice/{sid}.wav"] = scene.audio_key
        voice.append(
            f'      <audio id="voice-{sid}" class="clip" src="assets/voice/{sid}.wav"'
            f' data-start="{place.voice_start:.3f}" data-duration="{scene.clip_duration:.3f}"'
            f' data-track-index="5" data-volume="1"></audio>'
        )
        captions += [
            CaptionWord(w.word, place.voice_start + w.start, place.voice_start + w.end)
            for w in scene.words
        ]
        if wipes and previous is not None and scene.section != previous.section:
            wid = f"w{number:02d}"
            files[f"compositions/{wid}.html"] = wipe_file(wid, number, frame)
            wipe_hosts.append(_host(wid, max(place.start - WIPE / 2, 0), WIPE, 2, frame))
        previous = scene
    files["compositions/captions.html"] = captions_file(captions, duration, theme, frame)
    files["index.html"] = fill(
        "index.html",
        width=str(frame.width),
        height=str(frame.height),
        theme=theme.css_variables(),
        frame=frame.css_variables(),
        duration=f"{duration:.3f}",
        scenes="\n".join(hosts),
        wipes="\n".join(wipe_hosts),
        logo=logo_element(logo, duration, frame) if logo else "",
        voice="\n".join(voice),
    )
    return Composition(files=files, assets=assets, media=media, duration=round(duration, 3))


def logo_element(logo: VideoLogo, duration: float, frame: Frame) -> str:
    """The logo over the whole video, in its box (index.html places and fits it)."""
    width, height = frame.logo_box(logo.size)
    return (
        f'      <img id="logo" class="clip" src="{logo.path}" alt=""'
        f' style="width: {width}px; height: {height}px;"'
        f' data-start="0" data-duration="{duration:.3f}" data-track-index="4" />'
    )


def with_length(html: str, sid: str, length: float) -> str:
    """The scene file with its wrapper lasting `length`: a scene is written for its clip, and the
    gap after it may change without the scene being written again."""
    tag = re.search(rf'<div\b[^>]*\bid="{sid}-wrap"[^>]*>', html)
    if tag is None:
        return html
    resized = re.sub(r'data-duration="[^"]*"', f'data-duration="{length:.3f}"', tag.group(0))
    return html[: tag.start()] + resized + html[tag.end() :]


def replace_times(word: WordTiming, offset: float) -> WordTiming:
    return word.model_copy(update={"start": word.start + offset, "end": word.end + offset})


def _host(cid: str, start: float, length: float, track: int, frame: Frame) -> str:
    return (
        f'      <div id="{cid}" data-composition-id="{cid}"'
        f' data-composition-src="compositions/{cid}.html"'
        f' data-start="{start:.3f}" data-duration="{length:.3f}" data-track-index="{track}"'
        f' data-track-kind="graphics" data-width="{frame.width}" data-height="{frame.height}">'
        "</div>"
    )


def captions_file(
    words: list[CaptionWord], duration: float, theme: Theme, frame: Frame = LANDSCAPE
) -> str:
    groups = caption_groups(words)
    markup = []
    for g, group in enumerate(groups):
        spans = "".join(
            f'<span id="cap-{g}-{w}" class="word"><span class="block"></span>'
            f'<span class="text">{escape(word.text)}</span></span>'
            for w, word in enumerate(group.words)
        )
        markup.append(f'      <div id="cap-{g}" class="group">{spans}</div>')
    data = {
        "ink": theme.accent_ink,
        "text": theme.text,
        "groups": [
            {
                "start": round(group.start, 3),
                "end": round(group.end, 3),
                "words": [
                    {"start": round(w.start, 3), "end": round(w.end, 3)} for w in group.words
                ],
            }
            for group in groups
        ],
    }
    return fill(
        "captions.html",
        width=str(frame.width),
        height=str(frame.height),
        duration=f"{duration:.3f}",
        markup="\n".join(markup),
        beats=script_json(data),
    )


def wipe_file(wid: str, seed: int, frame: Frame = LANDSCAPE) -> str:
    across, down = frame.grid
    cells, delays = [], []
    for row in range(down):
        for column in range(across):
            jitter = ((seed * 131 + row * 17 + column * 29) % 11) / 11 * 0.06
            delays.append(round(column / across * 0.2 + jitter, 3))
            dark = " dark" if (row * 7 + column * 3 + seed) % 6 == 0 else ""
            place = f"left: {column * 120}px; top: {row * 120}px"
            cells.append(f'      <div class="cell{dark}" style="{place}"></div>')
    return fill(
        "wipe.html",
        id=wid,
        width=str(frame.width),
        height=str(frame.height),
        duration=f"{WIPE:.3f}",
        markup="\n".join(cells),
        beats=script_json({"cut": WIPE / 2, "delays": delays}),
    )


def _target(folder: Path, path: str) -> Path:
    target = folder / path
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _file_sha(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()
