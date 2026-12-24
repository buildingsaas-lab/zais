import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.db


def test_create_topic_starts_not_started_with_no_videos(client: TestClient) -> None:
    response = client.post(
        "/topics", json={"title": "  Why is the sky blue?  ", "brief": "Physics"}
    )

    assert response.status_code == 201
    topic = response.json()
    assert topic["title"] == "Why is the sky blue?"
    assert topic["brief"] == "Physics"
    assert topic["status"] == "not_started"
    assert topic["videos"] == []
    uuid.UUID(topic["id"])


def test_create_topic_rejects_blank_title(client: TestClient) -> None:
    response = client.post("/topics", json={"title": "   "})

    assert response.status_code == 422


def test_list_topics_newest_first(client: TestClient) -> None:
    client.post("/topics", json={"title": "First"})
    client.post("/topics", json={"title": "Second"})

    response = client.get("/topics")

    assert response.status_code == 200
    assert [topic["title"] for topic in response.json()] == ["Second", "First"]


def test_get_topic_includes_videos_in_episode_order(
    client: TestClient, db: psycopg.Connection
) -> None:
    topic_id = client.post("/topics", json={"title": "Transformers"}).json()["id"]
    db.execute(
        "INSERT INTO videos (topic_id, episode, title, status) VALUES "
        "(%s, 2, 'Attention', 'running'), (%s, 1, 'Tokens', 'done')",
        (topic_id, topic_id),
    )

    response = client.get(f"/topics/{topic_id}")

    assert response.status_code == 200
    videos = response.json()["videos"]
    assert [(v["episode"], v["title"], v["status"]) for v in videos] == [
        (1, "Tokens", "done"),
        (2, "Attention", "running"),
    ]


def test_get_unknown_topic_is_404(client: TestClient) -> None:
    response = client.get(f"/topics/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Topic not found"}
