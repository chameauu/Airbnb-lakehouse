"""Integration tests: require SeaweedFS on localhost:8333.

Run: uv run pytest -m integration
"""

from __future__ import annotations

import uuid

import pyarrow as pa
import pytest
from deltalake import DeltaTable, write_deltalake
from deltalake.exceptions import DeltaError

pytestmark = pytest.mark.integration

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}


@pytest.fixture
def uri() -> str:
    return f"s3://lakehouse/tests/{uuid.uuid4().hex}"


def sample(price: int, listing_id: int, batch: str) -> pa.Table:
    return pa.table(
        {
            "listing_id": pa.array([listing_id], type=pa.int64()),
            "price": pa.array([price], type=pa.int64()),
            "_batch_id": pa.array([batch], type=pa.string()),
        }
    )


def test_write_read_roundtrip(uri: str) -> None:
    write_deltalake(uri, sample(184, 1, "b1"), mode="overwrite", storage_options=STORAGE)
    dt = DeltaTable(uri, storage_options=STORAGE)
    assert dt.to_pyarrow_table().num_rows == 1
    assert dt.version() == 0


def test_constraint_rejects_write_and_version_does_not_advance(uri: str) -> None:
    write_deltalake(uri, sample(184, 1, "b1"), mode="overwrite", storage_options=STORAGE)

    dt = DeltaTable(uri, storage_options=STORAGE)
    dt.alter.add_constraint({"price_non_negative": "price >= 0"})

    before = DeltaTable(uri, storage_options=STORAGE).version()
    with pytest.raises(DeltaError):
        write_deltalake(uri, sample(-5, 2, "b2"), mode="append", storage_options=STORAGE)

    after = DeltaTable(uri, storage_options=STORAGE)
    assert after.version() == before, "a rejected write must not create a commit"
    assert after.to_pyarrow_table().num_rows == 1, "no row may be written"


def test_schema_merge_adds_column_and_leaves_old_rows_null(uri: str) -> None:
    """Demo 1: a new column must arrive as NULL, never as a zero default."""
    write_deltalake(uri, sample(184, 1, "b1"), mode="overwrite", storage_options=STORAGE)

    widened = sample(184, 2, "b2").append_column("new_col", pa.array(["quoted"], type=pa.string()))
    write_deltalake(uri, widened, mode="append", schema_mode="merge", storage_options=STORAGE)

    table = DeltaTable(uri, storage_options=STORAGE).to_pyarrow_table()
    assert "new_col" in table.schema.names

    old = table.filter(pa.compute.equal(table["_batch_id"], "b1"))
    assert old["new_col"].null_count == old.num_rows


def test_time_travel_and_delete(uri: str) -> None:
    write_deltalake(uri, sample(184, 1, "b1"), mode="overwrite", storage_options=STORAGE)
    write_deltalake(uri, sample(200, 2, "b1"), mode="append", storage_options=STORAGE)

    dt = DeltaTable(uri, storage_options=STORAGE)
    dt.delete("listing_id = 1")

    assert DeltaTable(uri, storage_options=STORAGE).to_pyarrow_table().num_rows == 1
    assert DeltaTable(uri, version=0, storage_options=STORAGE).to_pyarrow_table().num_rows == 1
    assert DeltaTable(uri, version=1, storage_options=STORAGE).to_pyarrow_table().num_rows == 2


def test_merge_updates_matching_rows(uri: str) -> None:
    write_deltalake(uri, sample(184, 1, "b1"), mode="overwrite", storage_options=STORAGE)

    dt = DeltaTable(uri, storage_options=STORAGE)
    (
        dt.merge(
            sample(200, 1, "b2"),
            predicate="t.listing_id = s.listing_id",
            source_alias="s",
            target_alias="t",
        )
        .when_matched_update_all()
        .execute()
    )

    rows = DeltaTable(uri, storage_options=STORAGE).to_pyarrow_table().to_pylist()
    assert len(rows) == 1
    assert rows[0]["price"] == 200
