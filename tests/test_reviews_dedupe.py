"""Contract tests for silver/reviews — the deduplicated review population.

The source re-publishes the whole review history in every snapshot, so bronze holds 2,078,940
rows for 604,786 real reviews. These tests assert the deduplication is total and that the lost
row count is accounted for, so a regression in silver cannot quietly inflate a review metric.

Marked integration: they read the tables from SeaweedFS.

They skip when the lake has not been built — CI runs the integration job on a bare SeaweedFS
with no data in it, and a missing table there is an environment fact, not a regression. A skip
is only allowed for "table absent"; any other failure still fails.
"""

from __future__ import annotations

import pytest
from deltalake import DeltaTable
from deltalake.exceptions import TableNotFoundError

from ingest.storage import STORAGE

BRONZE = "s3://lakehouse/bronze/reviews"
SILVER = "s3://lakehouse/silver/reviews"

pytestmark = pytest.mark.integration


def _read(uri: str, columns: list[str]):
    """Read a table, or skip when the lake has not been built in this environment."""
    try:
        return DeltaTable(uri, storage_options=STORAGE).to_pyarrow_table(columns=columns)
    except TableNotFoundError:
        pytest.skip(f"{uri} is absent; build the lake before running the contract tests")


def _count(uri: str) -> int:
    return _read(uri, ["id"]).num_rows


def test_silver_reviews_are_unique_on_id():
    table = _read(SILVER, ["id", "occurrences"])
    ids = table.column("id").to_pylist()
    assert len(ids) == len(set(ids)), "silver/reviews must hold one row per id"


def test_occurrences_account_for_every_bronze_row():
    table = _read(SILVER, ["occurrences"])
    total = sum(table.column("occurrences").to_pylist())
    assert total == _count(BRONZE), (
        "sum(occurrences) must equal the bronze row count, otherwise rows were dropped rather "
        "than deduplicated"
    )


def test_duplication_is_real_and_large():
    """Guards the finding itself: if this ever stops being true, the docs are wrong."""
    bronze_rows = _count(BRONZE)
    distinct = _count(SILVER)
    assert bronze_rows > distinct, "bronze must hold duplicated reviews; dumps are cumulative"
    assert bronze_rows / distinct > 2, "duplication factor should be well above 2"
