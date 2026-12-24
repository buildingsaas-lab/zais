from enum import StrEnum


class Status(StrEnum):
    """The one status vocabulary for every stage, shared by the DB, the API and the web app.

    The web app gets it as a generated type from the OpenAPI schema (`web/lib/api-types.ts`).
    """

    DONE = "done"
    NEEDS_YOU = "needs_you"
    RUNNING = "running"
    NOT_STARTED = "not_started"
    FAILED = "failed"
