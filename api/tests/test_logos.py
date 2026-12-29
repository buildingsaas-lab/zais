"""Logos: uploading one, the default, a video's pick, and removing one."""

from collections.abc import Iterator

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.config import Settings
from api.deps import get_media
from api.main import create_app
from api.tests.test_videos import add_video
from render.theme import BUILDING_SAAS
from workers.tests.fakes import MemoryStore

pytestmark = [pytest.mark.db, pytest.mark.redis]

PNG = b"\x89PNG\r\n\x1a\n" + b"a wordmark"
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"a mark"


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def client(
    database_url: str, db: psycopg.Connection, redis_url: str, store: MemoryStore
) -> Iterator[TestClient]:
    """The API with logos kept in memory, not in the media store."""
    app = create_app(Settings(database_url=database_url, redis_url=redis_url))
    app.dependency_overrides[get_media] = lambda: store
    with TestClient(app) as test_client:
        yield test_client


def upload(client: TestClient, name: str, data: bytes) -> dict[str, object]:
    response = client.post("/logos", files={"file": (name, data, "application/octet-stream")})
    assert response.status_code == 201, response.text
    logo: dict[str, object] = response.json()
    return logo


def shown(client: TestClient, video_id: str) -> dict[str, object]:
    logo: dict[str, object] = client.get(f"/videos/{video_id}/render").json()["logo"]
    return logo


def test_an_uploaded_logo_is_stored_by_its_content_once(
    client: TestClient, store: MemoryStore
) -> None:
    logo = upload(client, "Building SaaS.png", PNG)
    again = upload(client, "copy.png", PNG)

    key = next(iter(store.objects))
    assert key.startswith("logos/") and key.endswith(".png")
    assert store.objects[key] == (PNG, "image/png")
    assert (logo["name"], logo["url"], logo["is_default"]) == (
        "Building SaaS",
        f"memory://{key}",
        False,
    )
    assert again["id"] == logo["id"]
    assert [each["id"] for each in client.get("/logos").json()] == [logo["id"]]


def test_a_logo_must_be_a_small_png_jpeg_or_webp(client: TestClient) -> None:
    text = client.post("/logos", files={"file": ("logo.png", b"not an image", "image/png")})
    svg = client.post("/logos", files={"file": ("logo.svg", b"<svg></svg>", "image/svg+xml")})
    big = client.post("/logos", files={"file": ("big.png", PNG + b"0" * 5 * 1024 * 1024)})

    assert (text.status_code, text.json()["detail"]) == (415, "A logo is a PNG, JPEG or WebP image")
    assert svg.status_code == 415
    assert (big.status_code, big.json()["detail"]) == (413, "The logo is over 5 MB")
    assert upload(client, "mark.webp", WEBP)["name"] == "mark"
    assert client.get("/logos").json()[0]["url"].endswith(".webp")


def test_a_video_shows_the_default_until_it_picks_a_logo(
    client: TestClient, db: psycopg.Connection
) -> None:
    video_id = add_video(db)
    wordmark = upload(client, "wordmark.png", PNG)
    mark = upload(client, "mark.webp", WEBP)
    settings = client.get(f"/videos/{video_id}/render").json()["settings"]

    before = shown(client, video_id)
    defaults = client.put("/logos/default", json={"logo_id": wordmark["id"]}).json()
    after = shown(client, video_id)
    client.put(f"/videos/{video_id}/render/settings", json={**settings, "logo": mark["id"]})
    picked = shown(client, video_id)
    client.put(f"/videos/{video_id}/render/settings", json={**settings, "logo": "none"})
    nothing = shown(client, video_id)
    gone = client.put(
        f"/videos/{video_id}/render/settings",
        json={**settings, "logo": "00000000-0000-0000-0000-000000000000"},
    )

    assert (settings["logo"], settings["logo_size"]) == ("default", "medium")
    assert client.get(f"/videos/{video_id}/render").json()["logo_box"] == {
        "frame_width": 1920,
        "frame_height": 1080,
        "top": 60,
        "right": 72,
        "width": 280,
        "height": 72,
    }
    assert before == {"kind": "mark", "logo_id": None, "name": f"{BUILDING_SAAS.name} mark"}
    assert [each["is_default"] for each in defaults] == [True, False]
    assert (after["kind"], after["logo_id"], after["name"]) == (
        "uploaded",
        wordmark["id"],
        "wordmark",
    )
    assert (picked["logo_id"], nothing["kind"]) == (mark["id"], "none")
    assert (gone.status_code, gone.json()["detail"]) == (422, "That logo is gone")


def test_one_default_at_a_time_and_null_goes_back_to_the_mark(client: TestClient) -> None:
    first = upload(client, "first.png", PNG)
    second = upload(client, "second.webp", WEBP)

    client.put("/logos/default", json={"logo_id": first["id"]})
    moved = client.put("/logos/default", json={"logo_id": second["id"]}).json()
    cleared = client.put("/logos/default", json={"logo_id": None}).json()
    missing = client.put("/logos/default", json={"logo_id": "00000000-0000-0000-0000-000000000000"})

    assert [each["is_default"] for each in moved] == [False, True]
    assert [each["is_default"] for each in cleared] == [False, False]
    assert missing.status_code == 404


def test_removing_a_logo_sends_its_videos_back_to_the_default(
    client: TestClient, db: psycopg.Connection, store: MemoryStore
) -> None:
    video_id = add_video(db)
    logo = upload(client, "wordmark.png", PNG)
    client.put("/logos/default", json={"logo_id": logo["id"]})
    settings = client.get(f"/videos/{video_id}/render").json()["settings"]
    client.put(
        f"/videos/{video_id}/render/settings",
        json={**settings, "logo": logo["id"], "logo_size": "large"},
    )

    removed = client.delete(f"/logos/{logo['id']}")
    after = client.get(f"/videos/{video_id}/render").json()

    assert removed.status_code == 204
    assert (after["settings"]["logo"], after["settings"]["logo_size"]) == ("default", "large")
    assert after["logo"]["kind"] == "mark"  # it was the default too
    assert (after["logos"], store.objects) == ([], {})
    assert client.delete(f"/logos/{logo['id']}").status_code == 404


def test_the_brand_mark_is_served_for_the_page(client: TestClient) -> None:
    response = client.get("/logos/mark")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == BUILDING_SAAS.mark.read_bytes()
