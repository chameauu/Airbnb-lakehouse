"""Connection settings for the local S3 storage, read from `.env`.

Every module gets `STORAGE` and `lake_uri` from here, so the endpoint, keys and bucket are
defined in one place.

Settings come from environment variables first, then from the `.env` file at the repository
root (copy `.env.example` to start). A small parser reads `KEY=value` lines, `#` comments and
optional quotes.

SeaweedFS needs path-style addressing, plain HTTP and `AWS_S3_ALLOW_UNSAFE_RENAME`. That last
option makes each commit a copy then a delete, which is safe with one writer only, so the
pipeline never runs two writers at once.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"

REQUIRED = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "LAKEHOUSE_S3_ENDPOINT")


def parse_env(text: str) -> dict[str, str]:
    """Parse `KEY=value` lines. Blank lines and `#` comments are ignored; quotes are stripped."""
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def load_env(path: Path = ENV_FILE) -> None:
    """Copy `.env` values into `os.environ`, never overriding a variable that is already set."""
    if not path.exists():
        return
    for key, value in parse_env(path.read_text(encoding="utf-8")).items():
        os.environ.setdefault(key, value)


def build_storage(env: dict[str, str] | os._Environ) -> dict[str, str]:
    """Build the delta-rs storage options. Stops with a clear message if a setting is missing."""
    missing = [key for key in REQUIRED if not env.get(key)]
    if missing:
        raise RuntimeError(
            f"missing configuration: {', '.join(missing)}. "
            "Copy .env.example to .env at the repository root, or export the variables."
        )
    return {
        "AWS_ACCESS_KEY_ID": env["AWS_ACCESS_KEY_ID"],
        "AWS_SECRET_ACCESS_KEY": env["AWS_SECRET_ACCESS_KEY"],
        "AWS_REGION": env.get("AWS_REGION") or "us-east-1",
        "AWS_ENDPOINT_URL": env["LAKEHOUSE_S3_ENDPOINT"],
        "AWS_ALLOW_HTTP": "true",
        "AWS_S3_ADDRESSING_STYLE": "path",
        "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
    }


load_env()

STORAGE = build_storage(os.environ)
BUCKET = os.environ.get("LAKEHOUSE_BUCKET") or "lakehouse"
LAKE = f"s3://{BUCKET}"


def lake_uri(path: str) -> str:
    """`lake_uri("silver/listings")` -> `s3://<bucket>/silver/listings`."""
    return f"{LAKE}/{path.strip('/')}"
