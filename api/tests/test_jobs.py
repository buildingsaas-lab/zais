import json
import uuid
from typing import Any

import psycopg
import pytest
import redis
from fastapi.testclient import TestClient

from workers.queue import QUEUE_KEY

pytestmark = [pytest.mark.db, pytest.mark.redis]

SseMessage = dict[str, Any]  # {"id": ..., "data": ...}


def start_analysis(client: TestClient, **topic: object) -> str:
    response = client.post("/topics", json={"title": "LangGraph interrupts", **topic})
    assert response.status_code == 201
    job_id: str = response.json()["analysis_job_id"]
    return job_id


def read_stream(
    client: TestClient, url: str, headers: dict[str, str] | None = None
) -> list[SseMessage]:
    """Every SSE message until the server ends the stream, as {id, data}."""
    messages: list[SseMessage] = []
    with client.stream("GET", url, headers=headers) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        message: SseMessage = {}
        for line in response.iter_lines():
            if line.startswith("id: "):
                message["id"] = line.removeprefix("id: ")
            elif line.startswith("data: "):
                message["data"] = json.loads(line.removeprefix("data: "))
            elif line == "" and message:
                messages.append(message)
                message = {}
    return messages


def test_creating_a_topic_queues_its_analysis(client: TestClient, sync_redis: redis.Redis) -> None:
    job_id = start_analysis(client, budget_usd=0.5)

    job = client.get(f"/jobs/{job_id}").json()
    assert job["kind"] == "analyze_topic"
    assert job["status"] == "not_started"
    assert job["budget_usd"] == 0.5
    assert [record["event"]["message"] for record in job["events"]] == ["Queued"]
    assert sync_redis.xlen(QUEUE_KEY) == 1


def test_topic_points_to_its_latest_analysis(client: TestClient) -> None:
    response = client.post("/topics", json={"title": "Evals"})
    topic_id, job_id = response.json()["id"], response.json()["analysis_job_id"]

    assert client.get(f"/topics/{topic_id}").json()["analysis_job_id"] == job_id


def test_budget_defaults_to_the_api_setting(client: TestClient) -> None:
    job_id = start_analysis(client)

    assert client.get(f"/jobs/{job_id}").json()["budget_usd"] == 1.0


def test_event_stream_replays_then_ends_with_the_final_event(client: TestClient) -> None:
    job_id = start_analysis(client)
    client.post(f"/jobs/{job_id}/cancel")

    messages = read_stream(client, f"/jobs/{job_id}/events")

    assert [m["data"]["message"] for m in messages] == ["Queued", "Cancelled"]
    assert messages[-1]["data"]["status"] == "failed"
    assert messages[-1]["data"]["stop_reason"] == "cancelled"


def test_event_stream_carries_on_after_last_event_id(client: TestClient) -> None:
    job_id = start_analysis(client)
    client.post(f"/jobs/{job_id}/cancel")
    first = client.get(f"/jobs/{job_id}").json()["events"][0]["id"]

    by_header = read_stream(client, f"/jobs/{job_id}/events", {"Last-Event-ID": first})
    by_query = read_stream(client, f"/jobs/{job_id}/events?after={first}")

    assert [m["data"]["message"] for m in by_header] == ["Cancelled"]
    assert by_query == by_header


def test_unknown_job_is_404(client: TestClient) -> None:
    missing = uuid.uuid4()

    assert client.get(f"/jobs/{missing}").status_code == 404
    assert client.get(f"/jobs/{missing}/events").status_code == 404
    assert client.post(f"/jobs/{missing}/cancel").status_code == 404


def test_cancelling_a_running_job_asks_the_worker_to_stop(
    client: TestClient, db: psycopg.Connection
) -> None:
    job_id = start_analysis(client)
    db.execute("UPDATE jobs SET status = 'running' WHERE id = %s", (job_id,))

    response = client.post(f"/jobs/{job_id}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "running"  # the worker stops it at its next step
    row = db.execute("SELECT cancel_requested FROM jobs WHERE id = %s", (job_id,)).fetchone()
    assert row == (True,)


def test_cancelling_a_finished_job_is_a_conflict(client: TestClient) -> None:
    job_id = start_analysis(client)
    client.post(f"/jobs/{job_id}/cancel")

    assert client.post(f"/jobs/{job_id}/cancel").status_code == 409


def test_resume_raises_the_budget_and_queues_again(
    client: TestClient, db: psycopg.Connection, sync_redis: redis.Redis
) -> None:
    job_id = start_analysis(client, budget_usd=0.2)
    db.execute(
        "UPDATE jobs SET status = 'needs_you', stop_reason = 'over_budget', cost_usd = 0.25 "
        "WHERE id = %s",
        (job_id,),
    )

    too_low = client.post(f"/jobs/{job_id}/resume", json={"budget_usd": 0.25})
    resumed = client.post(f"/jobs/{job_id}/resume", json={"budget_usd": 1})

    assert too_low.status_code == 422
    assert resumed.status_code == 200
    job = resumed.json()
    assert (job["status"], job["stop_reason"], job["budget_usd"]) == ("not_started", None, 1.0)
    assert job["events"][-1]["event"]["message"] == "Budget raised to $1.00, queued again"
    assert sync_redis.xlen(QUEUE_KEY) == 2


def test_only_a_job_paused_over_budget_can_resume(client: TestClient) -> None:
    job_id = start_analysis(client)

    response = client.post(f"/jobs/{job_id}/resume", json={"budget_usd": 2})

    assert response.status_code == 409


def test_render_demo_queues_a_render_job(client: TestClient) -> None:
    response = client.post("/jobs/render-demo", json={"scene_position": 3})

    assert response.status_code == 201
    assert response.json()["kind"] == "render"
    assert response.json()["topic_id"] is None
