"""Unit tests for the `.env` configuration: no network, no object storage."""

from __future__ import annotations

import pytest

from ingest.storage import build_storage, parse_env


def test_parse_env_handles_comments_quotes_and_export() -> None:
    text = """
    # a comment
    AWS_ACCESS_KEY_ID=abc
    export AWS_SECRET_ACCESS_KEY="s3cr=et"
    LAKEHOUSE_S3_ENDPOINT='http://localhost:8333'
    not a line
    """
    assert parse_env(text) == {
        "AWS_ACCESS_KEY_ID": "abc",
        "AWS_SECRET_ACCESS_KEY": "s3cr=et",
        "LAKEHOUSE_S3_ENDPOINT": "http://localhost:8333",
    }


def test_build_storage_maps_the_endpoint_and_keeps_path_style() -> None:
    storage = build_storage(
        {
            "AWS_ACCESS_KEY_ID": "k",
            "AWS_SECRET_ACCESS_KEY": "s",
            "LAKEHOUSE_S3_ENDPOINT": "http://example:8333",
        }
    )
    assert storage["AWS_ENDPOINT_URL"] == "http://example:8333"
    assert storage["AWS_S3_ADDRESSING_STYLE"] == "path"
    assert storage["AWS_REGION"] == "us-east-1"


def test_build_storage_fails_closed_naming_the_missing_keys() -> None:
    with pytest.raises(RuntimeError, match="AWS_SECRET_ACCESS_KEY.*\\.env\\.example"):
        build_storage({"AWS_ACCESS_KEY_ID": "k", "LAKEHOUSE_S3_ENDPOINT": "http://x"})
