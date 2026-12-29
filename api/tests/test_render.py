import json

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.db.models import Scene
from api.render import scene_key, still_keys
from api.tests.test_videos import add_review, add_video
from api.tests.test_voiceover import add_clip, approve
from render.tests.samples import written_scene

pytestmark = [pytest.mark.db, pytest.mark.redis]


def ready_to_write(db: psycopg.Connection) -> tuple[str, str]:
    """A video with an approved script of one scene and its clip."""
    video_id = add_video(db)
    scene_id = add_review(db, video_id)
    approve(db, video_id)
    add_clip(db, scene_id)
    return video_id, scene_id


def write(db: psycopg.Connection, scene_id: str) -> None:
    """The scene written for its narration and clip as they are now (it is scene 1)."""
    narration_hash, clip_key = db.execute(
        "SELECT s.narration_hash, c.object_key FROM scenes s JOIN clips c ON c.scene_id = s.id "
        "WHERE s.id = %s ORDER BY c.created_at DESC LIMIT 1",
        (scene_id,),
    ).fetchone() or ("", "")
    key = scene_key(Scene(narration_hash=narration_hash), clip_key, first=True)
    db.execute(
        "UPDATE scenes SET visual_html = %s, visual_key = %s, visual_summary = 'A graph pauses.', "
        "visual_writer = 'claude-code:claude-opus-5-5' WHERE id = %s",
        (written_scene("s01"), key, scene_id),
    )


def test_nothing_is_written_or_rendered_before_the_script_is_approved(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    add_review(db, video_id)

    view = client.get(f"/videos/{video_id}/render").json()
    written = client.post(f"/videos/{video_id}/scenes/write")
    rendered = client.post(f"/videos/{video_id}/render")

    assert (view["status"], view["can_render"], view["blockers"]) == (
        "not_started",
        False,
        ["Approve the script first."],
    )
    assert view["settings"] == {
        "backend": "hyperframes",
        "quality": "standard",
        "fps": 30,
        "resolution": "1080p",
        "logo": "default",
        "logo_size": "medium",
    }
    assert view["writers"] == ["claude-code:claude-opus-5-5", "anthropic:claude-opus-5-5"]
    assert (written.status_code, written.json()["detail"]) == (409, "Approve the script first")
    assert (rendered.status_code, rendered.json()["detail"]) == (409, "Approve the script first.")


def test_writing_starts_one_job_budgeted_at_api_prices(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, _ = ready_to_write(db)

    before = client.get(f"/videos/{video_id}/render").json()
    started = client.post(f"/videos/{video_id}/scenes/write")
    again = client.post(f"/videos/{video_id}/scenes/write")

    (scene,) = before["scenes"]
    assert (before["to_write"], scene["visual_state"], scene["can_write"]) == (1, "missing", True)
    assert before["write_budget_usd"] == 0.6
    assert before["blockers"] == ["1 of 1 scenes need writing."]
    assert started.status_code == 202
    assert (started.json()["status"], started.json()["scene_job"]["kind"]) == (
        "running",
        "write_scenes",
    )
    (budget,) = (
        db.execute("SELECT budget_usd FROM jobs WHERE kind = 'write_scenes'").fetchone() or ()
    )
    assert float(budget) == 0.6
    assert (again.status_code, again.json()["detail"]) == (
        409,
        "The scenes are already being written",
    )


def test_a_written_scene_makes_the_video_ready_to_render(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, scene_id = ready_to_write(db)
    write(db, scene_id)

    view = client.get(f"/videos/{video_id}/render").json()
    video = client.get(f"/videos/{video_id}").json()
    topic = client.get(f"/topics/{video['topic_id']}").json()

    (scene,) = view["scenes"]
    assert (scene["visual_state"], scene["writer"], scene["summary"]) == (
        "ready",
        "claude-code:claude-opus-5-5",
        "A graph pauses.",
    )
    keys = still_keys(written_scene("s01"))
    assert len(scene["stills"]) == 3
    assert all(key in link for key, link in zip(keys, scene["stills"], strict=True))
    assert scene["start"] == 0 and scene["duration"] > 0.8  # clip, lead-in and tail
    assert [word["word"] for word in scene["words"]] == ["Old", "words."]
    assert (view["status"], view["can_render"], view["blockers"]) == ("needs_you", True, [])
    assert video["stages"]["render"] == "needs_you"
    assert topic["videos"][0]["render_status"] == "needs_you"
    assert client.post(f"/videos/{video_id}/scenes/write").json()["detail"] == (
        "Every scene is written and current"
    )


def test_a_rewrite_keeps_the_note_and_asks_for_that_scene(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, scene_id = ready_to_write(db)
    write(db, scene_id)

    started = client.post(
        f"/videos/{video_id}/scenes/{scene_id}/rewrite", json={"note": "  Show the code bigger. "}
    )
    elsewhere = client.post(
        f"/videos/{video_id}/scenes/00000000-0000-0000-0000-000000000000/rewrite", json={}
    )

    assert started.status_code == 202
    (scene,) = started.json()["scenes"]
    assert (scene["note"], scene["visual_state"]) == ("Show the code bigger.", "ready")
    params, budget = (
        db.execute("SELECT params, budget_usd FROM jobs WHERE kind = 'write_scenes'").fetchone()
        or ()
    )
    assert (params, float(budget)) == ({"rewrite": [scene_id]}, 0.6)
    assert elsewhere.status_code == 404


def test_rendering_starts_one_job(client: TestClient, db: psycopg.Connection) -> None:
    video_id, scene_id = ready_to_write(db)
    write(db, scene_id)

    started = client.post(f"/videos/{video_id}/render")
    again = client.post(f"/videos/{video_id}/render")
    rewrite = client.post(f"/videos/{video_id}/scenes/{scene_id}/rewrite", json={})

    assert started.status_code == 202
    assert (started.json()["status"], started.json()["render_job"]["kind"]) == ("running", "render")
    assert started.json()["can_render"] is False
    assert (again.status_code, again.json()["detail"]) == (409, "The video is already rendering")
    assert (rewrite.status_code, rewrite.json()["detail"]) == (
        409,
        "Wait for the render to finish",
    )


def test_a_render_from_older_scenes_is_not_current(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, scene_id = ready_to_write(db)
    write(db, scene_id)
    db.execute(
        "INSERT INTO renders (video_id, composition_hash, object_key, status, critic_log, "
        "stop_reason) VALUES (%s, 'older', 'renders/older.mp4', 'done', %s, 'passed on try 1')",
        (video_id, json.dumps([{"status": "done", "title": "Try 1 passed", "detail": ""}])),
    )

    view = client.get(f"/videos/{video_id}/render").json()

    render = view["render"]
    assert (render["status"], render["current"], render["max_attempts"]) == ("done", False, 3)
    assert "/zais-media/renders/older.mp4" in render["video_url"]
    assert render["critic_log"] == [{"status": "done", "title": "Try 1 passed", "detail": ""}]
    assert view["status"] == "needs_you"


def test_editing_the_narration_makes_the_scene_stale(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, scene_id = ready_to_write(db)
    write(db, scene_id)

    client.patch(f"/videos/{video_id}/scenes/{scene_id}", json={"narration": "New words."})
    view = client.get(f"/videos/{video_id}/render").json()

    (scene,) = view["scenes"]
    assert (scene["visual_state"], scene["can_write"], view["to_write"]) == ("stale", False, 0)
    assert view["blockers"] == [
        "1 of 1 voiceover clips aren't ready or up to date.",
        "1 of 1 scenes need writing.",
    ]


def test_render_settings_are_saved_but_remotion_is_not_set_up(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, _ = ready_to_write(db)
    high = {
        "backend": "hyperframes",
        "quality": "high",
        "fps": 60,
        "resolution": "4k",
        "logo": "mark",
        "logo_size": "small",
    }

    saved = client.put(f"/videos/{video_id}/render/settings", json=high)
    remotion = client.put(f"/videos/{video_id}/render/settings", json={"backend": "remotion"})

    assert saved.json()["settings"] == high
    assert client.get(f"/videos/{video_id}/render").json()["settings"] == high
    assert (remotion.status_code, remotion.json()["detail"]) == (
        422,
        "The Remotion backend isn't set up yet",
    )
