"""Bronze ingest — raw truth, one partition per snapshot.

Rules enforced here (see AGENTS.md §5):
  * every source column stays VARCHAR — no casts, no dedupe, no filtering;
  * the 85-vs-90 column difference must survive into the table (demo 1 depends on it);
  * one append per `_batch_id`, and re-running a batch is a no-op.

Run: uv run python -m ingest.bronze            # all batches missing
     uv run python -m ingest.bronze --batch 2025-12-12
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

import duckdb
import pyarrow as pa
from deltalake import DeltaTable, write_deltalake

BUCKET = "lakehouse"
URI = f"s3://{BUCKET}/bronze/listings"
MANIFEST = Path("data/manifest.csv")
FROZEN = Path("data/frozen")

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}

TECH_COLUMNS = ["_source_file", "_source_sha256", "_ingested_at", "_batch_id"]


def read_manifest() -> list[dict[str, str]]:
    with MANIFEST.open(newline="") as fh:
        return [r for r in csv.DictReader(fh) if r["file"] == "listings.csv.gz"]


def existing_batches() -> set[str]:
    try:
        dt = DeltaTable(URI, storage_options=STORAGE)
    except Exception:
        return set()
    table = dt.to_pyarrow_table(columns=["_batch_id"])
    return set(table["_batch_id"].unique().to_pylist())


def read_raw(path: Path, batch_id: str, sha256: str) -> pa.Table:
    """Read the gz CSV with every column a string. No inference, no casting."""
    con = duckdb.connect()
    table = con.sql(
        f"SELECT * FROM read_csv('{path.as_posix()}'"
        ", header=true, all_varchar=true, sample_size=-1)"
    ).to_arrow_table()
    con.close()

    n = table.num_rows
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for name, value in (
        ("_source_file", str(path)),
        ("_source_sha256", sha256),
        ("_ingested_at", now),
        ("_batch_id", batch_id),
    ):
        table = table.append_column(name, pa.array([value] * n, type=pa.string()))
    return table


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", help="limit to one snapshot date")
    args = parser.parse_args()

    rows = read_manifest()
    if args.batch:
        rows = [r for r in rows if r["snapshot"] == args.batch]
    if not rows:
        print("manifest has no listings rows for that filter", file=sys.stderr)
        return 1

    done = existing_batches()
    failures = 0

    for row in sorted(rows, key=lambda r: r["snapshot"]):
        batch = row["snapshot"]
        if batch in done:
            print(f"[skip] {batch} already in bronze")
            continue

        path = FROZEN / batch / "listings.csv.gz"
        if not path.exists():
            print(f"[FAIL] {batch}: {path} not frozen yet", file=sys.stderr)
            failures += 1
            continue

        print(f"[ingest] {batch}")
        try:
            table = read_raw(path, batch, row["sha256"])
        except Exception as exc:
            print(f"[FAIL] {batch}: read {type(exc).__name__}: {exc}", file=sys.stderr)
            failures += 1
            continue

        try:
            write_deltalake(
                URI,
                table,
                mode="append",
                schema_mode="merge",
                partition_by=["_batch_id"],
                storage_options=STORAGE,
            )
        except Exception as exc:
            print(f"[FAIL] {batch}: write {type(exc).__name__}: {exc}", file=sys.stderr)
            failures += 1
            continue

        print(f"[ok]     {batch}: {table.num_rows} rows, {table.num_columns} columns")

    try:
        dt = DeltaTable(URI, storage_options=STORAGE)
    except Exception:
        print("\nbronze table does not exist yet")
        return 1 if failures else 0

    print(f"\nbronze version {dt.version()}, files {len(dt.file_uris())}")
    counts = (
        dt.to_pyarrow_table(columns=["_batch_id"])
        .group_by("_batch_id")
        .aggregate([([], "count_all")])
    )
    print(counts.to_pydict())
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
