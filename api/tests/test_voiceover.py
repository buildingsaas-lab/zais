import json

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.tests.test_videos import add_review, add_video
from voice.tts import clip_cache_key

pytestmark = [pytest.mark.db, pytest.mark.redis]

WORDS = [
    {"index": 0, "word": "Old", "start": 0.0, "end": 0.3, "source": "heard"},
    {"index": 1, "word": "words.", "start": 0.3, "end": 0.8, "source": "tts"},
]


def approve(db: psycopg.Connection, video_id: str) -> None:
    db.execute(
        "UPDATE jobs SET status = 'done', stop_reason = 'done' WHERE video_id = %s", (video_id,)
    )
    db.execute("UPDATE scenes SET status = 'done' WHERE video_id = %s", (video_id,))


def add_clip(
    db: psycopg.Connection, scene_id: str, status: str = "done", error: str | None = None
) -> None:
    """A clip made from the scene as it is ('Old words.'), with the default voice."""
    key = clip_cache_key("Old words.", "kokoro", "af_heart", 1.0)
    db.execute(
        "INSERT INTO clips (scene_id, provider, voice, speed, narration_hash, cache_key, "
        "object_key, duration, word_timings, status, error) "
        "VALUES (%s, 'kokoro', 'af_heart', 1.0, 'old', %s, %s, 0.8, %s, %s, %s)",
        (scene_id, key, f"clips/{key}.wav", json.dumps(WORDS), status, error),
    )


def test_no_voiceover_before_the_script_is_approved(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    add_review(db, video_id)

    view = client.get(f"/videos/{video_id}/voiceover").json()
    started = client.post(f"/videos/{video_id}/voiceover")

    assert (view["status"], view["script_approved"], view["to_make"]) == ("not_started", False, 1)
    assert view["settings"] == {
        "provider": "kokoro",
        "voice": "af_heart",
        "speed": 1.0,
        "scene_gap_ms": 400,
    }
    assert [scene["clip"] for scene in view["scenes"]] == [None]
    assert (started.status_code, started.json()["detail"]) == (409, "Approve the script first")


def test_an_approved_script_starts_one_voiceover_job(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    add_review(db, video_id)
    approve(db, video_id)

    started = client.post(f"/videos/{video_id}/voiceover")
    again = client.post(f"/videos/{video_id}/voiceover")

    assert started.status_code == 202
    assert (started.json()["status"], started.json()["job"]["kind"]) == ("running", "voiceover")
    assert (again.status_code, again.json()["detail"]) == (
        409,
        "The voiceover is already being made",
    )


def test_a_made_clip_plays_with_its_word_timings(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    scene_id = add_review(db, video_id)
    approve(db, video_id)
    add_clip(db, scene_id)

    view = client.get(f"/videos/{video_id}/voiceover").json()
    video = client.get(f"/videos/{video_id}").json()
    topic = client.get(f"/topics/{video['topic_id']}").json()
    again = client.post(f"/videos/{video_id}/voiceover")

    (scene,) = view["scenes"]
    clip = scene["clip"]
    assert (view["status"], view["to_make"], scene["word_count"]) == ("done", 0, 2)
    assert (clip["status"], clip["stale"], clip["duration"]) == ("done", None, 0.8)
    assert "/zais-media/clips/" in clip["audio_url"] and "X-Amz-Signature" in clip["audio_url"]
    assert [word["source"] for word in clip["words"]] == ["heard", "tts"]
    assert video["stages"]["voice"] == "done"
    assert topic["videos"][0]["voice_status"] == "done"
    assert (again.status_code, again.json()["detail"]) == (409, "Every clip is up to date")


def test_editing_a_scene_makes_only_its_clip_stale(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    scene_id = add_review(db, video_id)
    approve(db, video_id)
    add_clip(db, scene_id)

    client.patch(f"/videos/{video_id}/scenes/{scene_id}", json={"narration": "New words."})
    view = client.get(f"/videos/{video_id}/voiceover").json()

    assert view["scenes"][0]["clip"]["stale"] == "script_changed"
    assert (view["status"], view["to_make"]) == ("needs_you", 1)
    assert client.post(f"/videos/{video_id}/voiceover").status_code == 202


def test_a_new_speed_makes_every_clip_stale(client: TestClient, db: psycopg.Connection) -> None:
    video_id = add_video(db)
    scene_id = add_review(db, video_id)
    approve(db, video_id)
    add_clip(db, scene_id)
    settings = {"provider": "kokoro", "voice": "af_heart", "speed": 1.1, "scene_gap_ms": 250}

    saved = client.put(f"/videos/{video_id}/voiceover/settings", json=settings)

    assert saved.status_code == 200
    assert saved.json()["settings"] == settings
    assert saved.json()["scenes"][0]["clip"]["stale"] == "voice_changed"
    assert client.get(f"/videos/{video_id}/voiceover").json()["to_make"] == 1


def test_voice_settings_are_checked(client: TestClient, db: psycopg.Connection) -> None:
    video_id = add_video(db)
    url = f"/videos/{video_id}/voiceover/settings"

    clone = client.put(url, json={"provider": "qwen_clone"})
    too_fast = client.put(url, json={"speed": 2})

    assert (clone.status_code, clone.json()["detail"]) == (
        422,
        "The Qwen voice clone isn't set up yet",
    )
    assert too_fast.status_code == 422


def test_a_failed_clip_has_no_audio_and_says_why(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    scene_id = add_review(db, video_id)
    approve(db, video_id)
    add_clip(db, scene_id, status="failed", error="The engine broke")

    view = client.get(f"/videos/{video_id}/voiceover").json()

    clip = view["scenes"][0]["clip"]
    assert (clip["audio_url"], clip["problem"]) == (None, "The engine broke")
    assert (view["status"], view["to_make"]) == ("failed", 1)
