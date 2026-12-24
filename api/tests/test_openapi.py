from api.main import app
from api.openapi import OPENAPI_PATH, render_openapi
from api.status import Status


def test_saved_openapi_schema_is_up_to_date() -> None:
    # Out of date? Run `make api-types` and commit web/lib/openapi.json + web/lib/api-types.ts.
    assert OPENAPI_PATH.read_text() == render_openapi(app.openapi())


def test_status_enum_is_published_to_the_web_client() -> None:
    status_schema = app.openapi()["components"]["schemas"]["Status"]

    assert status_schema["enum"] == [status.value for status in Status]
    assert status_schema["enum"] == ["done", "needs_you", "running", "not_started", "failed"]
