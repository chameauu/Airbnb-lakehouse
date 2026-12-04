"""Bronze ingest for reviews: the largest table, and the only one about people.

Every column stays text, as for listings. Reviewers listed in the erasure register are
dropped before writing (see `ingest.erasure`).

The table is used by:
* silver/reviews, which removes the duplicates between snapshots;
* demo 3, which erases a reviewer.

Run: uv run python -m ingest.bronze_reviews
"""

from __future__ import annotations

import hashlib
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import duckdb
from deltalake import DeltaTable, write_deltalake

from ingest.erasure import filter_suppressed
from ingest.storage import STORAGE, lake_uri

FROZEN = Path("data/frozen")
URI = lake_uri("bronze/reviews")


def sha256_of(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def existing_batches() -> set[str]:
    try:
        dt = DeltaTable(URI, storage_options=STORAGE)
    except Exception:
        return set()
    return {row["_batch_id"] for row in dt.to_pyarrow_table(columns=["_batch_id"]).to_pylist()}


def main() -> int:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    done = existing_batches()
    total = 0

    for batch_dir in sorted(FROZEN.iterdir()):
        if not batch_dir.is_dir():
            continue
        batch_id = batch_dir.name
        src = batch_dir / "reviews.csv.gz"

        if batch_id in done:
            print(f"[skip] {batch_id} already in bronze")
            continue
        if not src.exists():
            print(f"[skip] {batch_id} has no reviews.csv.gz")
            continue

        digest = sha256_of(src)
        # all_varchar keeps the source honest: no cast is allowed to happen here.
        table = con.sql(
            f"""
            SELECT * FROM read_csv('{src}', auto_detect=true,
                                   all_varchar=true, sample_size=-1)
            """
        ).to_arrow_table()

        ingested = datetime.now(UTC).isoformat(timespec="seconds")
        import pyarrow as pa

        # Drop erased reviewers here: the next snapshot publishes them again, and
        # writing them back would undo the erasure.
        table, suppressed = filter_suppressed(table, key_column="reviewer_id")

        table = table.append_column("_source_file", pa.array([src.name] * table.num_rows))
        table = table.append_column("_source_sha256", pa.array([digest] * table.num_rows))
        table = table.append_column("_ingested_at", pa.array([ingested] * table.num_rows))
        table = table.append_column("_batch_id", pa.array([batch_id] * table.num_rows))

        write_deltalake(
            URI,
            table,
            mode="append",
            schema_mode="merge",
            partition_by=["_batch_id"],
            storage_options=STORAGE,
        )
        total += table.num_rows
        print(
            f"[ok]   {batch_id}  {table.num_rows:>8} rows  "
            f"{table.num_columns} cols  {src.stat().st_size:,} B"
            + (f"  ({suppressed} suppressed)" if suppressed else "")
        )

    con.close()
    print(f"\nreview rows ingested this run: {total:,}")
    dt = DeltaTable(URI, storage_options=STORAGE)
    print(
        f"table version {dt.version()}, "
        f"{dt.to_pyarrow_table(columns=['_batch_id']).num_rows:,} rows total"
    )
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    # delta-rs aborts during interpreter teardown after the work is complete (SIGABRT,
    # exit 134), which makes a successful run look like a failure to any caller. Flush the
    # output and leave before teardown runs.
    os._exit(code)
