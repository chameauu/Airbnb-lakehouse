"""Tests for silver/reviews: one row per review id.

Each snapshot republishes the whole review history, so bronze holds 2,078,940 rows for
604,786 reviews. These tests check that silver keeps each review once.

Marked integration: they read the tables from SeaweedFS. They are skipped when the tables do
not exist yet (for example in CI, where the lake is empty); any other error still fails.
"""

from __future__ import annotations

import pytest
from deltalake import DeltaTable
from deltalake.exceptions import TableNotFoundError

from ingest.storage import STORAGE, lake_uri

BRONZE = lake_uri("bronze/reviews")
SILVER = lake_uri("silver/reviews")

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
    """Bronze really holds many duplicate reviews."""
    bronze_rows = _count(BRONZE)
    distinct = _count(SILVER)
    assert bronze_rows > distinct, "bronze must hold duplicated reviews; dumps are cumulative"
    assert bronze_rows / distinct > 2, "duplication factor should be well above 2"
