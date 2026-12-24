"""Fakes for the services a job gets, beyond the model and research fakes."""


class MemoryStore:
    """A MediaStore that keeps objects in a dict."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def link(self, key: str) -> str:
        return f"memory://{key}"
