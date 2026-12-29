import json
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

pytestmark = [pytest.mark.db, pytest.mark.redis]

PLAN = {"outcomes": ["Pause a graph"], "outline": ["Why", "How", "Recap"]}


def add_video(db: psycopg.Connection, plan: dict[str, list[str]] | None = PLAN) -> str:
    (topic_id,) = (
        db.execute(
            "INSERT INTO topics (title, format) VALUES ('LangGraph', 'series') RETURNING id"
        ).fetchone()
        or ()
    )
    (video_id,) = (
        db.execute(
            "INSERT INTO videos (topic_id, episode, title, plan) VALUES (%s, 2, 'Pausing', %s) "
            "RETURNING id",
            (topic_id, json.dumps(plan) if plan else None),
        ).fetchone()
        or ()
    )
    return str(video_id)


def add_review(db: psycopg.Connection, video_id: str, revisions: int = 0) -> str:
    """A write_script job waiting for review, and one scene citing one source."""
    (source_id,) = (
        db.execute(
            "INSERT INTO sources (url, kind, title, content_hash) "
            "VALUES ('https://docs.test/a', 'docs', 'Docs A', 'h') RETURNING id"
        ).fetchone()
        or ()
    )
    db.execute(
        "INSERT INTO jobs (kind, video_id, status, stop_reason, params) "
        "VALUES ('write_script', %s, 'needs_you', 'review', %s)",
        (video_id, json.dumps({"revisions": revisions})),
    )
    claims = json.dumps([{"text": "Interrupt pauses a graph", "source_id": str(source_id)}])
    (scene_id,) = (
        db.execute(
            "INSERT INTO scenes (video_id, position, section, title, narration, narration_hash, "
            "claims, flagged_sentences) VALUES (%s, 1, 'Why', 'Hook', 'Old words.', 'old', %s, "
            "ARRAY['It is the best tool.']) RETURNING id",
            (video_id, claims),
        ).fetchone()
        or ()
    )
    return str(scene_id)


def test_a_planned_video_starts_with_no_script(client: TestClient, db: psycopg.Connection) -> None:
    video_id = add_video(db)

    video = client.get(f"/videos/{video_id}").json()
    script = client.get(f"/videos/{video_id}/script").json()

    assert (video["episode"], video["topic_format"], video["plan"]) == (2, "series", PLAN)
    assert video["stages"] == {
        "script": "not_started",
        "voice": "not_started",
        "render": "not_started",
        "repurpose": "not_started",
    }
    assert (script["status"], script["job"], script["scenes"]) == ("not_started", None, [])
    assert client.get(f"/videos/{uuid.uuid4()}").status_code == 404


def test_writing_a_script_starts_one_job(client: TestClient, db: psycopg.Connection) -> None:
    video_id = add_video(db)

    started = client.post(f"/videos/{video_id}/script")
    again = client.post(f"/videos/{video_id}/script")

    assert started.status_code == 202
    assert started.json()["status"] == "running"  # queued counts as being written
    assert started.json()["job"]["kind"] == "write_script"
    assert again.status_code == 409
    no_plan = add_video(db, plan=None)
    assert client.post(f"/videos/{no_plan}/script").status_code == 422


def test_a_script_in_review_shows_scenes_with_sources(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    add_review(db, video_id, revisions=1)

    script = client.get(f"/videos/{video_id}/script").json()

    assert (script["status"], script["can_edit"], script["in_review"]) == ("needs_you", True, True)
    assert script["revisions_left"] == 1
    (scene,) = script["scenes"]
    assert scene["claims"][0]["source_title"] == "Docs A"
    assert scene["flagged_sentences"] == ["It is the best tool."]


def test_editing_narration_changes_only_that_scenes_hash(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    scene_id = add_review(db, video_id)

    response = client.patch(
        f"/videos/{video_id}/scenes/{scene_id}", json={"narration": " New words. "}
    )

    assert response.status_code == 200
    assert response.json()["narration"] == "New words."
    (narration_hash,) = (
        db.execute("SELECT narration_hash FROM scenes WHERE id = %s", (scene_id,)).fetchone() or ()
    )
    assert narration_hash != "old" and len(narration_hash) == 64


def test_scenes_are_read_only_while_the_script_is_written(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    scene_id = add_review(db, video_id)
    db.execute("UPDATE jobs SET status = 'running', stop_reason = NULL")

    response = client.patch(f"/videos/{video_id}/scenes/{scene_id}", json={"narration": "x"})

    assert response.status_code == 409


def test_an_approved_script_stays_editable(client: TestClient, db: psycopg.Connection) -> None:
    video_id = add_video(db)
    scene_id = add_review(db, video_id)
    db.execute("UPDATE jobs SET status = 'done', stop_reason = 'done'")

    script = client.get(f"/videos/{video_id}/script").json()
    response = client.patch(f"/videos/{video_id}/scenes/{scene_id}", json={"narration": "x"})

    assert (script["can_edit"], script["in_review"]) == (True, False)
    assert response.status_code == 200


def test_review_answers_queue_the_job_again(client: TestClient, db: psycopg.Connection) -> None:
    video_id = add_video(db)
    add_review(db, video_id)

    no_note = client.post(f"/videos/{video_id}/script/review", json={"action": "revise"})
    revise = client.post(
        f"/videos/{video_id}/script/review", json={"action": "revise", "note": "Less jargon"}
    )

    assert no_note.status_code == 422
    assert revise.status_code == 200
    assert revise.json()["status"] == "not_started"
    (params,) = db.execute("SELECT params FROM jobs").fetchone() or ()
    assert params["review"] == {"action": "revise", "note": "Less jargon"}
    again = client.post(f"/videos/{video_id}/script/review", json={"action": "approve"})
    assert again.status_code == 409, "it isn't waiting any more"


def test_changes_cannot_be_requested_past_the_limit(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    add_review(db, video_id, revisions=2)

    response = client.post(
        f"/videos/{video_id}/script/review", json={"action": "revise", "note": "More"}
    )

    assert response.status_code == 409
    assert "already requested 2 times" in response.json()["detail"]


def add_short(db: psycopg.Connection, video_id: str, episode: int = 1) -> str:
    """A short made from the video, for the moment of its scene 1."""
    plan = {
        "outcomes": ["Pause a graph"],
        "outline": ["Short"],
        "short": {
            "title": "Pause in one line",
            "hook": "Your agent just paid the wrong invoice.",
            "idea": "interrupt pauses the graph",
            "scenes": [1],
            "why": "A risk and its fix",
        },
        "excerpt": ["Old words."],
    }
    (short_id,) = (
        db.execute(
            "INSERT INTO videos (topic_id, parent_id, format, episode, title, plan) "
            "SELECT topic_id, id, 'short', %s, 'Pause in one line', %s FROM videos WHERE id = %s "
            "RETURNING id",
            (episode, json.dumps(plan), video_id),
        ).fetchone()
        or ()
    )
    return str(short_id)


def test_writing_a_script_can_ask_for_shorts(client: TestClient, db: psycopg.Connection) -> None:
    video_id = add_video(db)

    started = client.post(f"/videos/{video_id}/script", json={"shorts": True})

    assert started.status_code == 202
    (params,) = (
        db.execute("SELECT params FROM jobs WHERE video_id = %s", (video_id,)).fetchone() or ()
    )
    assert params == {"shorts": True}


def test_a_short_cannot_ask_for_shorts_and_a_video_gets_them_once(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    short_id = add_short(db, video_id)

    for_short = client.post(f"/videos/{short_id}/script", json={"shorts": True})
    again = client.post(f"/videos/{video_id}/script", json={"shorts": True})

    assert for_short.status_code == 422
    assert (
        again.status_code == 409 and again.json()["detail"] == "This video has its shorts already"
    )


def test_a_short_names_its_long_video_and_its_moment(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    short_id = add_short(db, video_id)

    short = client.get(f"/videos/{short_id}").json()
    long = client.get(f"/videos/{video_id}").json()

    assert (short["format"], short["parent"]["id"], short["parent"]["episode"]) == (
        "short",
        video_id,
        2,
    )
    assert short["short"]["hook"] == "Your agent just paid the wrong invoice."
    assert (long["format"], [s["id"] for s in long["shorts"]], long["short"]) == (
        "long",
        [short_id],
        None,
    )


def test_a_topic_lists_shorts_under_their_long_video(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    short_id = add_short(db, video_id)
    (topic_id,) = (
        db.execute("SELECT topic_id FROM videos WHERE id = %s", (video_id,)).fetchone() or ()
    )

    topic = client.get(f"/topics/{topic_id}").json()
    listed = next(t for t in client.get("/topics").json() if t["id"] == str(topic_id))

    assert [v["id"] for v in topic["videos"]] == [video_id]
    assert [(s["id"], s["format"], s["episode"]) for s in topic["videos"][0]["shorts"]] == [
        (short_id, "short", 1)
    ]
    assert listed["video_count"] == 1


def test_a_stand_alone_short_has_no_long_video_and_no_moment_scenes(
    client: TestClient, db: psycopg.Connection
) -> None:
    (topic_id,) = (
        db.execute(
            "INSERT INTO topics (title, format, shorts_only) VALUES ('LangGraph', 'shorts', true) "
            "RETURNING id"
        ).fetchone()
        or ()
    )
    idea = {"title": "Pause", "hook": "Hook.", "idea": "The idea", "why": "It lands"}
    plan = {"outcomes": ["The idea"], "outline": ["Short"], "short": idea}
    (short_id,) = (
        db.execute(
            "INSERT INTO videos (topic_id, format, episode, title, plan) "
            "VALUES (%s, 'short', 1, 'Pause', %s) RETURNING id",
            (topic_id, json.dumps(plan)),
        ).fetchone()
        or ()
    )

    short = client.get(f"/videos/{short_id}").json()
    for_short = client.post(f"/videos/{short_id}/script", json={"shorts": True})

    assert (short["format"], short["topic_format"], short["parent"]) == ("short", "shorts", None)
    assert (short["short"]["hook"], short["short"]["scenes"]) == ("Hook.", [])
    assert for_short.status_code == 422  # a short never makes shorts
