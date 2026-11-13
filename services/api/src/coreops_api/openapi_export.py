"""Write (or check) the committed OpenAPI spec, docs/api/openapi.json.

    uv run python -m coreops_api.openapi_export          write it   (make openapi)
    uv run python -m coreops_api.openapi_export --check  exit 1 if the committed file is stale (CI)

The app is built with throwaway settings: generating the spec never connects to a database.
"""

import argparse
import json
import sys
from pathlib import Path

from coreops_api.config import Settings
from coreops_api.main import create_app

SPEC_PATH = Path(__file__).resolve().parents[4] / "docs" / "api" / "openapi.json"


def render() -> str:
    settings = Settings(
        database_url="postgresql+psycopg://openapi:unused@127.0.0.1:1/unused",
        jwt_secret="openapi-export-only-this-is-not-a-real-secret",
        api_docs_enabled=True,
        log_level="WARNING",
    )
    spec = create_app(settings).openapi()
    return json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if the committed spec is stale")
    args = parser.parse_args(argv)
    current = render()
    if args.check:
        committed = SPEC_PATH.read_text() if SPEC_PATH.exists() else ""
        if committed != current:
            sys.stderr.write(f"{SPEC_PATH} is out of date: run `make openapi` and commit it.\n")
            return 1
        return 0
    SPEC_PATH.parent.mkdir(parents=True, exist_ok=True)
    SPEC_PATH.write_text(current)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
