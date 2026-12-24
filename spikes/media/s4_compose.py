# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["pydantic>=2.9"]
# ///
"""Spike step 4: script + word timings + media cues -> HyperFrames project -> MP4.

Media cues are anchored to a word index, as in docs/pipeline.md. The two SFX are made with ffmpeg
here; in the product they come from the media library through search_library.

    uv run spikes/media/s4_compose.py [--timings kokoro|whisper] [--render]
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
import subprocess
import time
import wave
from pathlib import Path

from pydantic import BaseModel

from common import AUDIO, OUT, Script, WordTiming, read_json

HF = "hyperframes@0.10.67"
PROJECT = OUT / "hf"
GAP = 0.35  # silence between scenes
TAIL = 0.6
COLORS = ["#0b1d3a", "#123b6d", "#5a2d0c", "#1c1030"]


class MediaCue(BaseModel):
    asset_id: str
    scene_id: str
    at_word: int
    role: str  # sfx | overlay | cutaway
    offset: float = 0.0  # seconds relative to the word's start (lead-ins are negative)
    volume: float = 0.8


# --- media ---------------------------------------------------------------------------------

SFX = {
    "whoosh": "anoisesrc=d=0.6:c=pink:a=0.6,highpass=f=400,lowpass=f=4000,"
    "afade=t=in:d=0.3,afade=t=out:st=0.3:d=0.3",
    "pop": "sine=f=880:d=0.14,afade=t=out:st=0.04:d=0.1",
}


def make_sfx(assets: Path) -> None:
    for name, graph in SFX.items():
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                graph,
                "-ar",
                "48000",
                str(assets / f"{name}.wav"),
            ],
            check=True,
        )


def wav_seconds(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


# --- captions ------------------------------------------------------------------------------


def caption_groups(words: list[WordTiming], max_words: int = 4) -> list[list[WordTiming]]:
    groups: list[list[WordTiming]] = []
    current: list[WordTiming] = []
    for i, word in enumerate(words):
        current.append(word)
        nxt = words[i + 1] if i + 1 < len(words) else None
        sentence_end = word.word.rstrip('"”’)').endswith((".", "?", "!"))
        pause = nxt is not None and nxt.start - word.end >= 0.15
        if len(current) >= max_words or sentence_end or pause or nxt is None:
            groups.append(current)
            current = []
    return groups


# --- html ----------------------------------------------------------------------------------


def index_html(duration: float, scenes: list[tuple[str, float, float]], clips: str) -> str:
    hosts = "\n".join(
        f'      <div id="{sid}" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html"'
        f' data-start="{start:.3f}" data-duration="{length:.3f}" data-track-index="1"'
        f' data-track-kind="graphics" data-width="1920" data-height="1080"></div>'
        for sid, start, length in scenes
    )
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1920px; height: 1080px; overflow: hidden; background: #000; }}
      #root {{ width: 100%; height: 100%; font-family: Inter, sans-serif; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{duration:.3f}"
      data-width="1920" data-height="1080">
{hosts}
      <div id="captions" data-composition-id="captions" data-composition-src="compositions/captions.html"
        data-start="0" data-duration="{duration:.3f}" data-track-index="2" data-track-kind="captions"
        data-width="1920" data-height="1080"></div>
{clips}
    </div>
    <script>
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""


def scene_html(sid: str, headline: str, color: str, length: float, first: bool) -> str:
    text = html.escape(headline)
    return f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; background: {color}; }}
    #{sid}-title {{
      position: absolute; left: 0; right: 0; top: 300px; text-align: center;
      color: #fff; font-family: Inter, sans-serif; font-weight: 900; font-size: 104px;
      letter-spacing: -0.03em; padding: 0 160px;
    }}
  </style>
  <div id="root" data-composition-id="{sid}" data-width="1920" data-height="1080">
    <div id="{sid}-wrap" class="clip" data-start="0" data-duration="{length:.3f}">
      <h1 id="{sid}-title">{text}</h1>
    </div>
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo("#{sid}-title", {{ opacity: {1 if first else 0}, y: {0 if first else 40} }}, {{ opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }}, 0.1);
    tl.to("#{sid}-title", {{ scale: 1.04, duration: {max(length - 0.6, 0.1):.3f}, ease: "none" }}, 0.6);
    window.__timelines["{sid}"] = tl;
  </script>
</template>
"""


def captions_html(groups: list[list[WordTiming]], offsets: dict[str, float]) -> str:
    divs, tweens = [], []
    n = 0
    starts = [offsets[g[0].scene_id] + g[0].start - 0.05 for g in groups]
    for g, group in enumerate(groups):
        base = offsets[group[0].scene_id]
        start = starts[g]
        end = base + group[-1].end + 0.12
        if g + 1 < len(groups):
            end = min(end, starts[g + 1])  # one group on screen at a time
        spans = []
        for word in group:
            wid = f"w{n}"
            n += 1
            spans.append(f'<span id="{wid}">{html.escape(word.word)}</span>')
            tweens.append(
                f'tl.to("#{wid}", {{ color: "#ffd54a", duration: 0.06 }}, {base + word.start:.3f});'
            )
        divs.append(
            f'    <div id="cap-{g}" class="cap clip" data-start="{start:.3f}"'
            f' data-duration="{end - start:.3f}"><div class="line">{" ".join(spans)}</div></div>'
        )
    return f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; }}
    .cap {{ position: absolute; left: 0; right: 0; bottom: 140px; text-align: center; overflow: visible; }}
    .line {{
      display: inline-block; font-family: Inter, sans-serif; font-weight: 700; font-size: 64px;
      color: #fff; background: rgba(0, 0, 0, 0.4); padding: 8px 24px; border-radius: 12px;
    }}
  </style>
  <div id="root" data-composition-id="captions" data-width="1920" data-height="1080">
{chr(10).join(divs)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    {chr(10).join("    " + t for t in tweens).lstrip()}
    window.__timelines["captions"] = tl;
  </script>
</template>
"""


# --- main ----------------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--timings", choices=["kokoro", "whisper"], default="kokoro")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--quality", default="draft")
    args = parser.parse_args()

    script = Script.model_validate(read_json(OUT / "script.json"))
    timings = [
        WordTiming.model_validate(t) for t in read_json(OUT / f"timings_{args.timings}.json")
    ]

    if PROJECT.exists():
        shutil.rmtree(PROJECT)
    assets = PROJECT / "assets"
    (PROJECT / "compositions").mkdir(parents=True)
    (assets / "audio").mkdir(parents=True)
    make_sfx(assets)
    (PROJECT / "hyperframes.json").write_text(json.dumps({"paths": {"assets": "assets"}}))

    # Lay scenes end to end with a short gap.
    offsets: dict[str, float] = {}
    scenes: list[tuple[str, float, float]] = []
    clips: list[str] = []
    cursor = 0.2
    for i, scene in enumerate(script.scenes):
        src = AUDIO / f"{scene.id}.wav"
        shutil.copy(src, assets / "audio" / src.name)
        length = wav_seconds(src)
        offsets[scene.id] = cursor
        host_start = 0.0 if i == 0 else cursor  # scene 1 covers the lead-in, so frame 0 isn't empty
        scenes.append((scene.id, host_start, cursor + length + GAP - host_start))
        clips.append(
            f'      <audio id="vo-{scene.id}" class="clip" src="assets/audio/{src.name}"'
            f' data-start="{cursor:.3f}" data-duration="{length:.3f}" data-track-index="3"'
            f' data-volume="1"></audio>'
        )
        (PROJECT / "compositions" / f"{scene.id}.html").write_text(
            scene_html(
                scene.id,
                scene.on_screen_text,
                COLORS[i % len(COLORS)],
                cursor + length + GAP - host_start,
                first=i == 0,
            )
        )
        cursor += length + GAP
    duration = cursor + TAIL

    # Media cues: what plan_visuals would return, resolved to seconds through the word timings.
    ids = [s.id for s in script.scenes]
    words3 = script.scenes[min(2, len(ids) - 1)].narration.split()
    mid = next((i for i in range(len(words3) // 2, len(words3)) if len(words3[i]) >= 6), 0)
    cues = [
        MediaCue(asset_id="whoosh", scene_id=ids[1], at_word=0, role="sfx", offset=-0.3),
        MediaCue(asset_id="pop", scene_id=ids[min(2, len(ids) - 1)], at_word=mid, role="sfx"),
    ]
    by_key = {(t.scene_id, t.index): t for t in timings}
    for n, cue in enumerate(cues):
        word = by_key[(cue.scene_id, cue.at_word)]
        at = max(offsets[cue.scene_id] + word.start + cue.offset, 0.0)
        print(f"cue {cue.asset_id} -> {cue.scene_id} word {cue.at_word} {word.word!r} at {at:.2f}s")
        clips.append(
            f'      <audio id="sfx-{n}" class="clip" src="assets/{cue.asset_id}.wav"'
            f' data-start="{at:.3f}" data-duration="{wav_seconds(assets / f"{cue.asset_id}.wav"):.3f}"'
            f' data-track-index="4" data-volume="{cue.volume}"></audio>'
        )

    (PROJECT / "index.html").write_text(index_html(duration, scenes, "\n".join(clips)))
    groups = caption_groups(sorted(timings, key=lambda t: (ids.index(t.scene_id), t.index)))
    (PROJECT / "compositions" / "captions.html").write_text(captions_html(groups, offsets))
    print(f"wrote {PROJECT} ({duration:.1f}s, {len(groups)} caption groups)")

    if args.render:
        run(["npx", "--yes", HF, "check", "--json"], "check")
        run(
            [
                "npx",
                "--yes",
                HF,
                "render",
                "--quality",
                args.quality,
                "--output",
                str(OUT / f"spike_{args.timings}.mp4"),
            ],
            "render",
        )


def run(cmd: list[str], label: str) -> None:
    started = time.perf_counter()
    result = subprocess.run(cmd, cwd=PROJECT, capture_output=True, text=True)
    print(f"{label}: exit {result.returncode} in {time.perf_counter() - started:.1f}s")
    (OUT / f"s4_{label}.log").write_text(result.stdout + result.stderr)
    if result.returncode != 0:
        print((result.stdout + result.stderr)[-3000:])


if __name__ == "__main__":
    main()
