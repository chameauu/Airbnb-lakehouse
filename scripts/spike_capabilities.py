"""Gate 0 capability matrix.

Answers, before any pipeline code is written:
  1. Can delta-rs 1.6.6 write and read a Delta table on SeaweedFS?
  2. Does `alter.add_constraint` actually reject a violating write
     (version must NOT advance)?
  3. What is the real `optimize.z_order` signature?
  4. Can DuckDB read the same Delta table?

Run: uv run python scripts/spike_capabilities.py
"""

from __future__ import annotations

import inspect
import sys
import traceback

import duckdb
import pyarrow as pa
from deltalake import DeltaTable, write_deltalake

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}

URI = "s3://lakehouse/bronze/capability_probe"

results: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def table(price: int, listing_id: int) -> pa.Table:
    return pa.table(
        {
            "listing_id": pa.array([listing_id], type=pa.int64()),
            "price": pa.array([price], type=pa.int64()),
            "neighbourhood": pa.array(["Noord"], type=pa.string()),
        }
    )


# ---------------------------------------------------------------- 1. write/read
try:
    write_deltalake(URI, table(184, 1), mode="overwrite", storage_options=STORAGE)
    dt = DeltaTable(URI, storage_options=STORAGE)
    n = dt.to_pyarrow_table().num_rows
    record("delta-rs write+read on SeaweedFS", n == 1, f"{n} row(s), version {dt.version()}")
except Exception:
    record(
        "delta-rs write+read on SeaweedFS",
        False,
        traceback.format_exc(limit=2).strip().splitlines()[-1],
    )

# ------------------------------------------------- 2. constraint enforcement
try:
    dt = DeltaTable(URI, storage_options=STORAGE)
    dt.alter.add_constraint({"price_non_negative": "price >= 0"})
    dt = DeltaTable(URI, storage_options=STORAGE)
    version_before = dt.version()
    try:
        write_deltalake(URI, table(-5, 2), mode="append", storage_options=STORAGE)
        version_after = DeltaTable(URI, storage_options=STORAGE).version()
        rejected = version_after == version_before
        rows = DeltaTable(URI, storage_options=STORAGE).to_pyarrow_table().num_rows
        detail = (
            f"violating append {'REJECTED' if rejected else 'ACCEPTED'}; "
            f"version {version_before} -> {version_after}; rows={rows}"
        )
        record("add_constraint rejects violating write", rejected, detail)
    except Exception as exc:
        version_after = DeltaTable(URI, storage_options=STORAGE).version()
        detail = f"raised {type(exc).__name__}; version {version_before} -> {version_after}"
        record("add_constraint rejects violating write", version_after == version_before, detail)
except Exception:
    record(
        "add_constraint rejects violating write",
        False,
        traceback.format_exc(limit=2).strip().splitlines()[-1],
    )

# ------------------------------------------------------- 3. z_order signature
try:
    dt = DeltaTable(URI, storage_options=STORAGE)
    sig = inspect.signature(dt.optimize.z_order)
    record("optimize.z_order exists", True, str(sig))
except Exception:
    record("optimize.z_order exists", False, traceback.format_exc(limit=2).strip().splitlines()[-1])

# ------------------------------------------------------------- 4. DuckDB read
try:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    arrow_tbl = DeltaTable(URI, storage_options=STORAGE).to_pyarrow_table()
    con.register("probe", arrow_tbl)
    total = con.execute("SELECT count(*) FROM probe").fetchone()[0]
    record("DuckDB reads the Delta table via Arrow", total >= 1, f"{total} row(s)")
except Exception:
    record(
        "DuckDB reads the Delta table via Arrow",
        False,
        traceback.format_exc(limit=2).strip().splitlines()[-1],
    )

# ------------------------------------------------------------------- summary
print("\n--- Gate 0 matrix ---")
for name, ok, _ in results:
    print(f"{'PASS' if ok else 'FAIL'}  {name}")

failed = [n for n, ok, _ in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
sys.exit(1 if failed else 0)
