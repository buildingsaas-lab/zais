import json

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.tests.test_videos import add_review, add_video
from api.tests.test_voiceover import add_clip, approve

pytestmark = [pytest.mark.db, pytest.mark.redis]

POINTS: dict[str, object] = {
    "design": "points",
    "points": ["Interrupt pauses a graph", "Resume picks it up"],
}


def ready_to_plan(db: psycopg.Connection) -> tuple[str, str]:
    """A video with an approved script of one scene and its clip."""
    video_id = add_video(db)
    scene_id = add_review(db, video_id)
    approve(db, video_id)
    add_clip(db, scene_id)
    return video_id, scene_id


def plan(db: psycopg.Connection, scene_id: str, visual: dict[str, object] = POINTS) -> None:
    """A plan made from the scene's narration as it is now."""
    db.execute(
        "UPDATE scenes SET visual_plan = %s, visual_hash = narration_hash WHERE id = %s",
        (json.dumps(visual), scene_id),
    )


def test_nothing_plans_or_renders_before_the_script_is_approved(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    add_review(db, video_id)

    view = client.get(f"/videos/{video_id}/render").json()
    planned = client.post(f"/videos/{video_id}/visuals")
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
    }
    assert (planned.status_code, planned.json()["detail"]) == (409, "Approve the script first")
    assert (rendered.status_code, rendered.json()["detail"]) == (409, "Approve the script first.")


def test_planning_starts_one_job_for_scenes_without_a_plan(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, _ = ready_to_plan(db)

    before = client.get(f"/videos/{video_id}/render").json()
    started = client.post(f"/videos/{video_id}/visuals")
    again = client.post(f"/videos/{video_id}/visuals")

    assert (before["to_plan"], before["scenes"][0]["plan_state"]) == (1, "missing")
    assert before["blockers"] == ["1 of 1 scenes need a visual plan."]
    assert started.status_code == 202
    assert (started.json()["status"], started.json()["plan_job"]["kind"]) == (
        "running",
        "plan_visuals",
    )
    assert (again.status_code, again.json()["detail"]) == (
        409,
        "The scenes are already being planned",
    )


def test_a_saved_plan_makes_the_video_ready_to_render(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, scene_id = ready_to_plan(db)

    view = client.put(f"/videos/{video_id}/scenes/{scene_id}/visual", json=POINTS).json()
    video = client.get(f"/videos/{video_id}").json()
    topic = client.get(f"/topics/{video['topic_id']}").json()

    (scene,) = view["scenes"]
    assert (scene["plan_state"], scene["plan"]["points"]) == ("ready", POINTS["points"])
    assert scene["start"] == 0 and scene["duration"] > 0.8  # clip, lead-in and tail
    assert [word["word"] for word in scene["words"]] == ["Old", "words."]
    assert (view["status"], view["can_render"], view["blockers"]) == ("needs_you", True, [])
    assert video["stages"]["render"] == "needs_you"
    assert topic["videos"][0]["render_status"] == "needs_you"
    assert client.post(f"/videos/{video_id}/visuals").json()["detail"] == (
        "Every scene has a current plan"
    )


def test_a_plan_is_checked_by_the_same_rules_as_the_planner(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, scene_id = ready_to_plan(db)
    (source_id,) = db.execute("SELECT id FROM sources").fetchone() or ()
    chart = {
        "design": "chart",
        "bars": [
            {"label": "Resume", "value": 40, "source_id": str(source_id)},
            {"label": "Fresh", "value": 900, "source_id": str(source_id)},
        ],
    }

    one_point = client.put(
        f"/videos/{video_id}/scenes/{scene_id}/visual", json={"design": "points", "points": ["x"]}
    )
    unsourced = client.put(f"/videos/{video_id}/scenes/{scene_id}/visual", json=chart)
    elsewhere = client.put(
        f"/videos/{video_id}/scenes/00000000-0000-0000-0000-000000000000/visual", json=POINTS
    )

    assert (one_point.status_code, one_point.json()["detail"]) == (
        422,
        "points needs 2 to 4, got 1",
    )
    assert unsourced.status_code == 422 and "doesn't state" in unsourced.json()["detail"]
    assert elsewhere.status_code == 404


def test_rendering_starts_one_job(client: TestClient, db: psycopg.Connection) -> None:
    video_id, scene_id = ready_to_plan(db)
    plan(db, scene_id)

    started = client.post(f"/videos/{video_id}/render")
    again = client.post(f"/videos/{video_id}/render")

    assert started.status_code == 202
    assert (started.json()["status"], started.json()["render_job"]["kind"]) == ("running", "render")
    assert started.json()["can_render"] is False
    assert (again.status_code, again.json()["detail"]) == (409, "The video is already rendering")


def test_a_render_from_older_scenes_is_not_current(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, scene_id = ready_to_plan(db)
    plan(db, scene_id)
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


def test_editing_the_narration_makes_the_plan_stale(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, scene_id = ready_to_plan(db)
    plan(db, scene_id)

    client.patch(f"/videos/{video_id}/scenes/{scene_id}", json={"narration": "New words."})
    view = client.get(f"/videos/{video_id}/render").json()

    assert (view["scenes"][0]["plan_state"], view["to_plan"]) == ("stale", 1)
    assert view["blockers"] == [
        "1 of 1 voiceover clips aren't ready or up to date.",
        "1 of 1 scenes need a visual plan.",
    ]


def test_render_settings_are_saved_but_remotion_is_not_set_up(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id, _ = ready_to_plan(db)
    high = {"backend": "hyperframes", "quality": "high", "fps": 60, "resolution": "4k"}

    saved = client.put(f"/videos/{video_id}/render/settings", json=high)
    remotion = client.put(f"/videos/{video_id}/render/settings", json={"backend": "remotion"})

    assert saved.json()["settings"] == high
    assert client.get(f"/videos/{video_id}/render").json()["settings"] == high
    assert (remotion.status_code, remotion.json()["detail"]) == (
        422,
        "The Remotion backend isn't set up yet",
    )
