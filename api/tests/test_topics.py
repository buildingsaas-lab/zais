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
    assert [topic["video_count"] for topic in response.json()] == [0, 0]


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


def add_research(db: psycopg.Connection, topic_id: str) -> str:
    """Two facts from one source: one supported, one disputed. Returns the source id."""
    (source_id,) = (
        db.execute(
            "INSERT INTO sources (url, kind, title, content_hash) "
            "VALUES ('https://docs.test/a', 'docs', 'Docs A', 'h') RETURNING id"
        ).fetchone()
        or ()
    )
    db.execute("INSERT INTO topic_sources VALUES (%s, %s)", (topic_id, source_id))
    db.execute(
        "INSERT INTO facts (topic_id, position, kind, question, claim, source_id, verdict, "
        "verdict_reason) VALUES "
        "(%s, 1, 'docs', 'Q', 'Claim one', %s, 'supported', 'Stated'), "
        "(%s, 2, 'docs', 'Q', 'Claim two', %s, 'disputed', 'Contradicted')",
        (topic_id, source_id, topic_id, source_id),
    )
    db.execute("UPDATE topics SET fact_check_note = 'Round 2 (last)' WHERE id = %s", (topic_id,))
    return str(source_id)


def test_topic_detail_counts_its_research(client: TestClient, db: psycopg.Connection) -> None:
    topic_id = client.post("/topics", json={"title": "Transformers"}).json()["id"]
    add_research(db, topic_id)

    topic = client.get(f"/topics/{topic_id}").json()

    assert topic["research"] == {"facts": 2, "sources": 1, "flagged": 1}
    assert topic["fact_check_note"] == "Round 2 (last)"


def test_research_pack_lists_sources_and_checked_facts(
    client: TestClient, db: psycopg.Connection
) -> None:
    topic_id = client.post("/topics", json={"title": "Transformers"}).json()["id"]
    source_id = add_research(db, topic_id)

    response = client.get(f"/topics/{topic_id}/research")

    assert response.status_code == 200
    pack = response.json()
    assert [(s["id"], s["kind"], s["url"]) for s in pack["sources"]] == [
        (source_id, "docs", "https://docs.test/a")
    ]
    assert [(f["claim"], f["verdict"], f["source_id"]) for f in pack["facts"]] == [
        ("Claim one", "supported", source_id),
        ("Claim two", "disputed", source_id),
    ]
    assert client.get(f"/topics/{uuid.uuid4()}/research").status_code == 404


def test_planned_videos_carry_their_outcomes_and_outline(
    client: TestClient, db: psycopg.Connection
) -> None:
    topic_id = client.post("/topics", json={"title": "Transformers"}).json()["id"]
    db.execute(
        "INSERT INTO videos (topic_id, episode, title, status, plan) VALUES "
        """(%s, 1, 'Tokens', 'not_started', '{"outcomes": ["Tokenise"], "outline": ["Intro"]}')""",
        (topic_id,),
    )

    (video,) = client.get(f"/topics/{topic_id}").json()["videos"]

    assert video["plan"] == {"outcomes": ["Tokenise"], "outline": ["Intro"]}
    assert client.get("/topics").json()[0]["video_count"] == 1


def test_a_shorts_only_topic_lists_its_shorts_as_its_videos(
    client: TestClient, db: psycopg.Connection
) -> None:
    created = client.post("/topics", json={"title": "Interrupts", "shorts_only": True}).json()
    assert created["shorts_only"] is True
    db.execute(
        "INSERT INTO videos (topic_id, episode, title, status, format) VALUES "
        "(%s, 1, 'Pause in one line', 'not_started', 'short'), "
        "(%s, 2, 'Resume with Command', 'not_started', 'short')",
        (created["id"], created["id"]),
    )

    videos = client.get(f"/topics/{created['id']}").json()["videos"]

    assert [(v["episode"], v["format"], v["shorts"]) for v in videos] == [
        (1, "short", []),
        (2, "short", []),
    ]
    assert client.get("/topics").json()[0]["video_count"] == 2
