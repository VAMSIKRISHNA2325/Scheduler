"""Export or verify the deterministic FastAPI OpenAPI contract."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import create_app

OUTPUT_PATH = Path(__file__).resolve().parents[1] / "openapi" / "openapi.json"


def rendered_openapi() -> str:
    schema = create_app().openapi()
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--stdout", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    rendered = rendered_openapi()
    if args.stdout:
        print(rendered, end="")
        return 0
    if args.check:
        return int(not OUTPUT_PATH.exists() or OUTPUT_PATH.read_text(encoding="utf-8") != rendered)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(rendered, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
