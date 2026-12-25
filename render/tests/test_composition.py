"""Composing a HyperFrames project from scenes, and the hash renders are cached by."""

import re
from dataclasses import replace
from pathlib import Path

import pytest

from render.composition import compose, render_key
from render.renderer import OutputSettings
from render.scenes import fill, script_json
from render.tests.samples import PLANS, video_scene
from render.theme import BUILDING_SAAS


def test_every_design_composes_into_a_scene_file() -> None:
    scenes = [video_scene(design) for design in PLANS]

    composition = compose(scenes, BUILDING_SAAS, gap=0.4)

    for number in range(1, len(scenes) + 1):
        scene = composition.files[f"compositions/s{number:02d}.html"]
        assert f'data-composition-id="s{number:02d}"' in scene
        assert "{{" not in scene
    index = composition.files["index.html"]
    assert f'data-duration="{composition.duration:.3f}"' in index
    assert index.count("<audio") == len(scenes)


def test_voice_clips_are_named_by_media_key_not_copied() -> None:
    composition = compose([video_scene("title", audio_key="clips/abc.wav")], BUILDING_SAAS, 0.4)

    assert composition.media == {"assets/voice/s01.wav": "clips/abc.wav"}
    assert "assets/voice/s01.wav" not in composition.assets


def test_a_wipe_marks_each_change_of_section() -> None:
    scenes = [
        video_scene("title", section="Intro"),
        video_scene("points", section="Intro"),
        video_scene("code", section="How it works"),
    ]

    files = compose(scenes, BUILDING_SAAS, gap=0.4).files

    assert [path for path in files if re.search(r"compositions/w\d+", path)] == [
        "compositions/w03.html"
    ]


def test_the_hash_changes_with_the_plan_the_clip_or_the_settings() -> None:
    scene = video_scene("points")
    base = compose([scene], BUILDING_SAAS, 0.4)
    smaller = replace(scene, plan=scene.plan.model_copy(update={"text_scale": 0.85}))
    other_clip = replace(scene, audio_key="clips/other.wav")

    assert compose([scene], BUILDING_SAAS, 0.4).digest() == base.digest()
    assert compose([smaller], BUILDING_SAAS, 0.4).digest() != base.digest()
    assert compose([other_clip], BUILDING_SAAS, 0.4).digest() != base.digest()
    standard, high = OutputSettings(), OutputSettings(quality="high")
    assert render_key(base, standard, "hyperframes@1") != render_key(base, high, "hyperframes@1")
    assert render_key(base, standard, "hyperframes@1") != render_key(
        base, standard, "hyperframes@2"
    )


def test_writing_the_project_puts_each_clip_where_the_composition_plays_it(
    tmp_path: Path,
) -> None:
    composition = compose([video_scene("title", audio_key="clips/abc.wav")], BUILDING_SAAS, 0.4)
    clip = tmp_path / "abc.wav"
    clip.write_bytes(b"RIFF")

    composition.write(tmp_path / "project", {"clips/abc.wav": clip})

    assert (tmp_path / "project/assets/voice/s01.wav").read_bytes() == b"RIFF"
    assert (tmp_path / "project/assets/vendor/gsap.min.js").exists()
    assert (tmp_path / "project/index.html").exists()


def test_a_chart_names_its_source() -> None:
    files = compose([video_scene("chart")], BUILDING_SAAS, 0.4).files

    assert "LangGraph docs: interrupts" in files["compositions/s01.html"]


def test_every_template_slot_must_be_filled() -> None:
    with pytest.raises(ValueError, match="unfilled slot"):
        fill("points.html", id="s01")
    with pytest.raises(ValueError, match="has no"):
        fill("points.html", nonsense="x")


def test_json_in_a_script_tag_cannot_close_it() -> None:
    assert "</script>" not in script_json({"code": "</script><b>"})
