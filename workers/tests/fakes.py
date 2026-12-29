"""Fakes for the services a job gets, beyond the model and research fakes."""

from pathlib import Path


class MemoryStore:
    """A MediaStore that keeps objects in a dict."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    async def put_file(self, key: str, path: Path, content_type: str) -> None:
        self.objects[key] = (path.read_bytes(), content_type)

    async def get(self, key: str, path: Path) -> None:
        path.write_bytes(self.objects[key][0])

    def link(self, key: str) -> str:
        return f"memory://{key}"

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)
