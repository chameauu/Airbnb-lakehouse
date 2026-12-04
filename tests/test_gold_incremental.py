"""Tests for gold: only new or changed batches are recomputed.

Each test builds a small silver table in a scratch folder, runs the gold refresh, and checks
the Delta state: versions, the operation in `history()`, and which files changed. Marked
integration: they need SeaweedFS on :8333.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pyarrow as pa
import pytest
from deltalake import DeltaTable, write_deltalake

from ingest.storage import STORAGE, lake_uri
from transform import gold

pytestmark = pytest.mark.integration


def silver_rows(batch: str, sha: str, n: int = 3) -> pa.Table:
    return pa.table(
        {
            "listing_id": pa.array([f"{batch}-{i}" for i in range(n)], pa.string()),
            "_batch_id": pa.array([batch] * n, pa.string()),
            "snapshot_date": pa.array([date.fromisoformat(batch)] * n, pa.date32()),
            "neighbourhood": pa.array(["Centrum-West", "De Pijp", "Centrum-West"][:n]),
            "price": pa.array(
                [Decimal("100.00"), None, Decimal("300.00")][:n], pa.decimal128(12, 2)
            ),
            "room_type": pa.array(["Entire home/apt"] * n),
            "availability_365": pa.array([0, 120, 365][:n], pa.int32()),
            "number_of_reviews": pa.array([0, 4, 10][:n], pa.int32()),
            "review_scores_rating": pa.array([None, 4.5, 4.9][:n], pa.float64()),
            "license": pa.array(["0363 1234", None, None][:n]),
            "host_listings_count": pa.array([1, 12, 12][:n], pa.int32()),
            "host_key": pa.array(["h1", "h2", "h2"][:n]),
            "_source_sha256": pa.array([sha] * n, pa.string()),
        }
    )


@pytest.fixture
def lake() -> tuple[str, str]:
    root = lake_uri(f"tests/gold_{uuid.uuid4().hex[:8]}")
    return f"{root}/silver", f"{root}/gold"


def versions(gold_root: str) -> dict[str, int]:
    return {
        name: DeltaTable(f"{gold_root}/{name}", storage_options=STORAGE).version()
        for name in gold.QUERIES
    }


def files_for(uri: str, batch: str) -> set[str]:
    actions = pa.table(DeltaTable(uri, storage_options=STORAGE).get_add_actions(flatten=True))
    paths = actions.column("path").to_pylist()
    batches = actions.column("partition._batch_id").to_pylist()
    return {p for p, b in zip(paths, batches, strict=True) if b == batch}


def test_gold_tables_are_partitioned_by_batch(lake: tuple[str, str]) -> None:
    silver, gold_root = lake
    write_deltalake(silver, silver_rows("2026-03-19", "aaa"), storage_options=STORAGE)
    gold.refresh(silver_uri=silver, gold_root=gold_root)
    for name in gold.QUERIES:
        dt = DeltaTable(f"{gold_root}/{name}", storage_options=STORAGE)
        assert dt.metadata().partition_columns == ["_batch_id"], name


def test_rerun_without_new_batch_creates_no_version(lake: tuple[str, str]) -> None:
    silver, gold_root = lake
    write_deltalake(silver, silver_rows("2026-03-19", "aaa"), storage_options=STORAGE)
    gold.refresh(silver_uri=silver, gold_root=gold_root)
    first = versions(gold_root)

    written = gold.refresh(silver_uri=silver, gold_root=gold_root)

    assert versions(gold_root) == first
    assert all(batches == [] for batches in written.values())


def test_new_batch_rewrites_only_its_partition(lake: tuple[str, str]) -> None:
    silver, gold_root = lake
    write_deltalake(silver, silver_rows("2026-03-19", "aaa"), storage_options=STORAGE)
    gold.refresh(silver_uri=silver, gold_root=gold_root)
    before = versions(gold_root)
    old_files = {n: files_for(f"{gold_root}/{n}", "2026-03-19") for n in gold.QUERIES}

    write_deltalake(
        silver, silver_rows("2026-06-15", "bbb"), mode="append", storage_options=STORAGE
    )
    written = gold.refresh(silver_uri=silver, gold_root=gold_root)

    for name in gold.QUERIES:
        uri = f"{gold_root}/{name}"
        dt = DeltaTable(uri, storage_options=STORAGE)
        assert written[name] == ["2026-06-15"], name
        assert dt.version() == before[name] + 1, name
        last = dt.history(1)[0]
        assert last["operation"] == "WRITE", name
        assert last["operationParameters"]["mode"] == "Overwrite", name
        assert "_batch_id = '2026-06-15'" in last["operationParameters"]["predicate"], name
        assert files_for(uri, "2026-03-19") == old_files[name], f"{name}: old partition touched"


def test_corrected_batch_is_recomputed(lake: tuple[str, str]) -> None:
    """A batch re-published with a new source hash is rewritten; the others are not."""
    silver, gold_root = lake
    write_deltalake(silver, silver_rows("2026-03-19", "aaa"), storage_options=STORAGE)
    write_deltalake(
        silver, silver_rows("2026-06-15", "bbb"), mode="append", storage_options=STORAGE
    )
    gold.refresh(silver_uri=silver, gold_root=gold_root)

    DeltaTable(silver, storage_options=STORAGE).delete("_batch_id = '2026-03-19'")
    write_deltalake(
        silver, silver_rows("2026-03-19", "ccc", n=2), mode="append", storage_options=STORAGE
    )
    written = gold.refresh(silver_uri=silver, gold_root=gold_root)

    assert all(batches == ["2026-03-19"] for batches in written.values())
    hc = DeltaTable(f"{gold_root}/host_concentration", storage_options=STORAGE).to_pyarrow_table()
    rows = {r["_batch_id"]: r["listings"] for r in hc.to_pylist()}
    assert rows == {"2026-03-19": 2, "2026-06-15": 3}
