"""Bronze for reviews — volume, and the only genuinely person-level table.

Reviews are ingested to bronze only. They are not modelled in silver or gold: no analysis
in the current plan needs them, and modelling them would delay the demos. What they buy
here is concrete:

* the lakehouse actually holds the 254 MB the volume claim rests on;
* OPTIMIZE / Z-order (demo 6) gets a table big enough for the measurement to be real;
* art. 17 erasure (demo 3) targets `reviewer_id` / `reviewer_name`, and demo 3 must erase
  from every layer — loading this after demo 3 would mean redoing it.

Every column stays VARCHAR, exactly like listings.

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
from ingest.storage import STORAGE

FROZEN = Path("data/frozen")
URI = "s3://lakehouse/bronze/reviews"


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

        # Suppression belongs here, not in a demo: an erased reviewer is re-published by the
        # next quarterly snapshot, and ingesting them again silently undoes article 17.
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
