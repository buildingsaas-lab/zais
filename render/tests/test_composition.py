"""Composing a HyperFrames project from written scenes, and the hash renders are cached by."""

import re
from dataclasses import replace
from pathlib import Path

import pytest

from render.composition import compose, compose_scene, render_key, with_length
from render.frame import PORTRAIT
from render.hyperframes_backend import PRESETS
from render.logo import VideoLogo
from render.renderer import OutputSettings
from render.template import fill, script_json
from render.tests.samples import video_scene, written_scene
from render.theme import BUILDING_SAAS
from render.timing import LEAD_IN, place_scenes
from render.writer import scene_rules


def test_each_scene_file_is_what_its_writer_wrote() -> None:
    scenes = [video_scene("s01"), video_scene("s02", html=written_scene("s02"))]

    composition = compose(scenes, BUILDING_SAAS, gap=0.4)

    scene = composition.files["compositions/s02.html"]
    assert 'data-composition-id="s02"' in scene
    assert 'window.__timelines["s02"]' in scene
    index = composition.files["index.html"]
    assert f'data-duration="{composition.duration:.3f}"' in index
    assert index.count("<audio") == len(scenes)


def test_a_scene_lasts_as_long_as_its_place_in_the_video() -> None:
    """A scene written for one gap still fits when the gap changes: its wrapper is resized."""
    scenes = [video_scene("s01"), video_scene("s02", html=written_scene("s02"))]
    placements, _ = place_scenes([scene.clip_duration for scene in scenes], 0.7)

    scene = compose(scenes, BUILDING_SAAS, gap=0.7).files["compositions/s02.html"]

    wrap = re.search(r'<div id="s02-wrap"[^>]*>', scene)
    assert wrap and f'data-duration="{placements[1].length:.3f}"' in wrap.group(0)


def test_with_length_leaves_a_file_without_a_wrapper_alone() -> None:
    assert with_length("<template></template>", "s01", 3.0) == "<template></template>"


def test_one_scene_project_starts_at_zero_with_its_own_voice_and_captions() -> None:
    scenes = [video_scene("s01"), video_scene("s02", html=written_scene("s02"))]
    placements, _ = place_scenes([scene.clip_duration for scene in scenes], 0.4)

    project = compose_scene(scenes, 2, BUILDING_SAAS, gap=0.4)

    index = project.files["index.html"]
    assert 'id="s02"' in index and 'id="s01"' not in index
    assert 'data-start="0.000"' in index  # the scene's host
    assert f'data-duration="{placements[1].length:.3f}"' in index
    assert project.media == {"assets/voice/s02.wav": "clips/a.wav"}
    assert project.duration == round(placements[1].length, 3)


def test_scene_one_keeps_its_lead_in_on_its_own() -> None:
    project = compose_scene([video_scene("s01")], 1, BUILDING_SAAS, gap=0.4)

    assert f'data-start="{LEAD_IN:.3f}"' in project.files["index.html"]  # its voice


def test_voice_clips_are_named_by_media_key_not_copied() -> None:
    composition = compose([video_scene(audio_key="clips/abc.wav")], BUILDING_SAAS, 0.4)

    assert composition.media == {"assets/voice/s01.wav": "clips/abc.wav"}
    assert "assets/voice/s01.wav" not in composition.assets


def test_a_wipe_marks_each_change_of_section() -> None:
    scenes = [
        video_scene("s01", section="Intro"),
        video_scene("s02", section="Intro"),
        video_scene("s03", section="How it works"),
    ]

    files = compose(scenes, BUILDING_SAAS, gap=0.4).files

    assert [path for path in files if re.search(r"compositions/w\d+", path)] == [
        "compositions/w03.html"
    ]


def test_the_hash_changes_with_the_scene_the_clip_or_the_settings() -> None:
    scene = video_scene("s01", html=written_scene("s01"))
    base = compose([scene], BUILDING_SAAS, 0.4)
    rewritten = replace(scene, html=scene.html.replace("approve", "accept"))
    other_clip = replace(scene, audio_key="clips/other.wav")

    assert compose([scene], BUILDING_SAAS, 0.4).digest() == base.digest()
    assert compose([rewritten], BUILDING_SAAS, 0.4).digest() != base.digest()
    assert compose([other_clip], BUILDING_SAAS, 0.4).digest() != base.digest()
    standard, high = OutputSettings(), OutputSettings(quality="high")
    assert render_key(base, standard, "hyperframes@1") != render_key(base, high, "hyperframes@1")
    assert render_key(base, standard, "hyperframes@1") != render_key(
        base, standard, "hyperframes@2"
    )


def test_writing_the_project_puts_each_clip_where_the_composition_plays_it(
    tmp_path: Path,
) -> None:
    composition = compose([video_scene(audio_key="clips/abc.wav")], BUILDING_SAAS, 0.4)
    clip = tmp_path / "abc.wav"
    clip.write_bytes(b"RIFF")

    composition.write(tmp_path / "project", {"clips/abc.wav": clip})

    assert (tmp_path / "project/assets/voice/s01.wav").read_bytes() == b"RIFF"
    assert (tmp_path / "project/assets/vendor/gsap.min.js").exists()
    assert (tmp_path / "project/index.html").exists()


def test_every_template_slot_must_be_filled() -> None:
    with pytest.raises(ValueError, match="unfilled slot"):
        fill("title.html", id="s01")
    with pytest.raises(ValueError, match="has no"):
        fill("title.html", nonsense="x")


def test_json_in_a_script_tag_cannot_close_it() -> None:
    assert "</script>" not in script_json({"code": "</script><b>"})


def test_a_short_is_composed_in_the_9_16_frame() -> None:
    scenes = [
        video_scene("s01", section="Short", frame=PORTRAIT),
        video_scene("s02", section="End", audio_key="clips/b.wav", frame=PORTRAIT),
    ]

    composition = compose(scenes, BUILDING_SAAS, gap=0.4, frame=PORTRAIT)

    index = composition.files["index.html"]
    assert 'data-width="1080" data-height="1920"' in index and "--edge: 72px;" in index
    assert 'data-width="1080" data-height="1920"' in composition.files["compositions/captions.html"]
    wipe = composition.files["compositions/w02.html"]
    assert wipe.count('class="cell') == 9 * 16  # the wipe covers the tall frame
    assert 'data-width="1080"' in composition.files["compositions/s01.html"]  # its title card


def test_a_short_renders_portrait_and_a_long_video_keeps_its_cache_key() -> None:
    composition = compose([video_scene("s01")], BUILDING_SAAS, gap=0.4)
    portrait = OutputSettings(orientation="portrait")

    assert portrait.size == (1080, 1920) and OutputSettings(resolution="4k").size == (3840, 2160)
    assert render_key(composition, OutputSettings(), "hf") != render_key(
        composition, portrait, "hf"
    )
    assert PRESETS["1080p", "portrait"] == "portrait"


def test_the_scene_writer_is_told_the_frame_it_draws_in() -> None:
    rules = scene_rules(BUILDING_SAAS, PORTRAIT)
    landscape = scene_rules(BUILDING_SAAS)

    assert "1080×1920 (9:16)" in rules and 'data-width="1080" data-height="1920"' in rules
    assert "watched on a phone" in rules
    assert "the kicker at top 260 px" in rules and "below y 480" in rules
    assert "(x > 688, y < 280) holds the channel's logo" in rules
    assert "1920×1080 (16:9)" in landscape
    assert "the kicker at top 72 px" in landscape and "below y 220" in landscape
    assert "(x > 1508, y < 156) holds the channel's logo" in landscape


def test_a_video_shows_its_logo_top_right_in_the_box_for_its_size() -> None:
    mark = VideoLogo(file=BUILDING_SAAS.mark)
    uploaded = VideoLogo(media_key="logos/abc.webp", size="large")

    with_mark = compose([video_scene("s01")], BUILDING_SAAS, 0.4, logo=mark)
    with_upload = compose([video_scene("s01")], BUILDING_SAAS, 0.4, PORTRAIT, uploaded)
    without = compose([video_scene("s01")], BUILDING_SAAS, 0.4)

    assert with_mark.assets["assets/brand/logo.png"] == BUILDING_SAAS.mark
    assert 'src="assets/brand/logo.png"' in with_mark.files["index.html"]
    assert "width: 280px; height: 72px;" in with_mark.files["index.html"]
    assert with_upload.media["assets/brand/logo.webp"] == "logos/abc.webp"
    assert "width: 320px; height: 80px;" in with_upload.files["index.html"]
    assert 'id="logo"' not in without.files["index.html"]
    assert not any("brand" in path for path in [*without.assets, *without.media])


def test_the_logo_and_its_size_are_part_of_the_render_key_but_not_of_a_scene() -> None:
    scenes = [video_scene("s01")]
    logo = VideoLogo(media_key="logos/abc.png")

    base = compose(scenes, BUILDING_SAAS, 0.4, logo=logo).digest()

    assert compose(scenes, BUILDING_SAAS, 0.4, logo=logo).digest() == base
    assert compose(scenes, BUILDING_SAAS, 0.4, logo=replace(logo, size="small")).digest() != base
    other = VideoLogo(media_key="logos/def.png")
    assert compose(scenes, BUILDING_SAAS, 0.4, logo=other).digest() != base
    assert compose(scenes, BUILDING_SAAS, 0.4).digest() != base
    assert 'id="logo"' not in compose_scene(scenes, 1, BUILDING_SAAS, 0.4).files["index.html"]
    with pytest.raises(ValueError, match="not both or neither"):
        VideoLogo()
