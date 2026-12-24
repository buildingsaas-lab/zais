"""Write the API's OpenAPI schema to web/lib/openapi.json, the source for the web client types.

Run `make api-types` (this, then openapi-typescript). A test fails when the file is out of date.
"""

import json
from pathlib import Path
from typing import Any

from api.main import app

OPENAPI_PATH = Path(__file__).resolve().parent.parent / "web" / "lib" / "openapi.json"


def render_openapi(schema: dict[str, Any]) -> str:
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main() -> None:
    OPENAPI_PATH.write_text(render_openapi(app.openapi()))
    print(f"wrote {OPENAPI_PATH.relative_to(Path.cwd())}")


if __name__ == "__main__":
    main()
