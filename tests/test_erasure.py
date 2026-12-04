"""Tests for ingest.erasure: the register and the ingest filter.

Marked integration: they need SeaweedFS on :8333. Each test uses its own scratch register.
"""

from __future__ import annotations

import uuid

import pyarrow as pa
import pytest

from ingest import erasure
from ingest.storage import lake_uri

pytestmark = pytest.mark.integration


def _scratch_register(monkeypatch) -> str:
    uri = lake_uri(f"scratch/register_test_{uuid.uuid4().hex[:8]}")
    monkeypatch.setenv("LAKEHOUSE_REGISTER_URI", uri)
    return uri


def test_subject_key_is_stable_and_salted(monkeypatch):
    monkeypatch.setenv("LAKEHOUSE_PII_SALT", "unit-test-salt")
    first = erasure.subject_key("12345")
    assert first == erasure.subject_key("12345")
    assert first != erasure.subject_key("12346")
    assert len(first) == 64
    monkeypatch.setenv("LAKEHOUSE_PII_SALT", "another-salt")
    assert erasure.subject_key("12345") != first


def test_suppression_drops_registered_rows_only(monkeypatch):
    monkeypatch.setenv("LAKEHOUSE_PII_SALT", "unit-test-salt")
    _scratch_register(monkeypatch)

    assert erasure.suppressed_keys() == set()

    erased = erasure.subject_key("777")
    erasure.register_erasure(
        subject_key_value=erased,
        table_name="reviews",
        rows_removed=2,
        request_reference="TEST-001",
    )
    assert erasure.suppressed_keys() == {erased}

    table = pa.table(
        {
            "reviewer_id": pa.array(["777", "888", "777"], pa.string()),
            "reviewer_name": pa.array(["a", "b", "c"], pa.string()),
        }
    )
    kept, dropped = erasure.filter_suppressed(table)
    assert dropped == 2
    assert kept.column("reviewer_id").to_pylist() == ["888"]


def test_no_register_means_no_suppression(monkeypatch):
    monkeypatch.setenv("LAKEHOUSE_PII_SALT", "unit-test-salt")
    monkeypatch.setenv("LAKEHOUSE_REGISTER_URI", lake_uri(f"scratch/absent_{uuid.uuid4().hex[:8]}"))
    table = pa.table({"reviewer_id": pa.array(["1", "2"], pa.string())})
    kept, dropped = erasure.filter_suppressed(table)
    assert dropped == 0
    assert kept.num_rows == 2


def test_register_is_idempotent_per_request(monkeypatch):
    """Re-running an erasure must not add a second register entry for the same request."""
    monkeypatch.setenv("LAKEHOUSE_PII_SALT", "unit-test-salt")
    _scratch_register(monkeypatch)
    key = erasure.subject_key("999")
    for _ in range(2):
        erasure.register_erasure(
            subject_key_value=key,
            table_name="bronze/reviews,silver/reviews",
            rows_removed=3,
            request_reference="TEST-IDEMPOTENT",
        )
    assert erasure.register_entries(key) == 1
