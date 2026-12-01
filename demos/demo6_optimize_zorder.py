"""Demo 6 — compaction and Z-order, with the effect measured rather than asserted.

Two questions, answered with numbers:

* **Compaction.** A table written in many small files is rewritten into few large ones. We
  measure the file count before and after.
* **Z-order.** Rows clustered on a column let the engine skip files whose statistics cannot
  match a filter. We deliberately write a *mis-clustered* copy first, because on a well-ordered
  file the effect is invisible — and a demo that shows no difference proves nothing.

Artefacts: assets/demo6/{baseline,compacted,zorder}.txt
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

import duckdb
import pyarrow.compute as pc
from deltalake import DeltaTable, write_deltalake

SOURCE = "s3://lakehouse/bronze/reviews"
BATCH = "2025-12-12"
COMPACT_URI = "s3://lakehouse/scratch/demo6_compact"
ZORDER_URI = "s3://lakehouse/scratch/demo6_zorder"
CONTROL_URI = "s3://lakehouse/scratch/demo6_control"
OUT = Path("assets/demo6")

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}


def file_stats(uri: str) -> tuple[int, int]:
    """File count and total bytes, read from the Delta log rather than the filesystem."""
    dt = DeltaTable(uri, storage_options=STORAGE)
    sizes = [int(v) for v in dt.get_add_actions().column("size_bytes").to_pylist()]
    return len(sizes), sum(sizes)


def files_covering(uri: str, column: str, value: str) -> tuple[int, int]:
    """How many files could possibly match a filter, judged by per-file min/max statistics.

    This is the metric Z-order is meant to move: fewer files whose value range covers the
    target means fewer files the engine has to open at all.
    """
    dt = DeltaTable(uri, storage_options=STORAGE)
    actions = dt.get_add_actions(flatten=True)
    low = actions.column(f"min.{column}").to_pylist()
    high = actions.column(f"max.{column}").to_pylist()
    files = len(dt.get_add_actions().column("size_bytes").to_pylist())
    covering = sum(
        1
        for lo, hi in zip(low, high, strict=False)
        if lo is not None and hi is not None and str(lo) <= value <= str(hi)
    )
    return covering, files


def scan_seconds(uri: str, predicate: str, repeats: int = 3) -> tuple[float, int]:
    """Median wall time and matched rows for a filtered scan."""
    dt = DeltaTable(uri, storage_options=STORAGE)
    dataset = dt.to_pyarrow_dataset()
    times: list[float] = []
    matched = 0
    for _ in range(repeats):
        start = time.perf_counter()
        table = dataset.to_table(filter=predicate, columns=["listing_id"])
        times.append(time.perf_counter() - start)
        matched = table.num_rows
    return statistics.median(times), matched


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")

    source = DeltaTable(SOURCE, storage_options=STORAGE)
    con.register("src", source.to_pyarrow_table())
    total = con.sql(f"SELECT count(*) FROM src WHERE _batch_id = '{BATCH}'").fetchall()[0][0]

    # A listing with enough reviews to be a meaningful filter.
    target = con.sql(
        f"""
        SELECT listing_id FROM src
        WHERE _batch_id = '{BATCH}' AND listing_id IS NOT NULL
        GROUP BY 1 ORDER BY count(*) DESC LIMIT 1
        """
    ).fetchall()[0][0]
    predicate = pc.field("listing_id") == target

    # --- compaction: many small files -> few -------------------------------------------------
    fresh = con.sql(f"SELECT * FROM src WHERE _batch_id = '{BATCH}'").to_arrow_table()
    write_deltalake(
        COMPACT_URI,
        fresh,
        mode="overwrite",
        schema_mode="overwrite",
        target_file_size=1_000_000,
        storage_options=STORAGE,
    )
    files_before, bytes_before = file_stats(COMPACT_URI)

    dt = DeltaTable(COMPACT_URI, storage_options=STORAGE)
    compact = dt.optimize.compact(target_size=32 * 1024 * 1024)
    files_after, bytes_after = file_stats(COMPACT_URI)

    baseline_lines = [
        "DEMO 6a — many small files",
        f"table          {COMPACT_URI}",
        f"rows           {total}",
        f"files          {files_before}",
        f"bytes          {bytes_before:,}",
    ]
    compacted_lines = [
        "DEMO 6a — after compact()",
        f"rows           {total}",
        f"files          {files_after}",
        f"bytes          {bytes_after:,}",
        f"optimize       {compact}",
    ]

    # --- Z-order: controlled comparison ----------------------------------------------------
    # Two arms, identical in everything except the final z_order call. Each is written with
    # the same small target_file_size and then compacted to the same target, so the only
    # difference is clustering. Comparing a many-small-file table against a clustered one
    # would measure compaction, not clustering.
    shuffled = con.sql(
        f"""
        SELECT * FROM src WHERE _batch_id = '{BATCH}'
        ORDER BY md5(listing_id || id)
        """
    ).to_arrow_table()

    for uri in (CONTROL_URI, ZORDER_URI):
        write_deltalake(
            uri,
            shuffled,
            mode="overwrite",
            schema_mode="overwrite",
            target_file_size=2_000_000,
            storage_options=STORAGE,
        )
        DeltaTable(uri, storage_options=STORAGE).optimize.compact(target_size=32 * 1024 * 1024)

    control_files, control_bytes = file_stats(CONTROL_URI)
    cover_control, _ = files_covering(CONTROL_URI, "listing_id", target)
    t_control, matched = scan_seconds(CONTROL_URI, predicate)

    zres = DeltaTable(ZORDER_URI, storage_options=STORAGE).optimize.z_order(
        ["listing_id"], target_size=32 * 1024 * 1024
    )
    zt_files_after, zt_bytes_after = file_stats(ZORDER_URI)
    cover_after, _ = files_covering(ZORDER_URI, "listing_id", target)
    t_after, matched_after = scan_seconds(ZORDER_URI, predicate)

    speedup = t_control / t_after if t_after else 0.0
    zorder_lines = [
        "DEMO 6b — Z-order against a compaction-only control",
        f"filter            listing_id = {target}",
        f"matching rows     {matched}",
        "",
        f"control  {CONTROL_URI}",
        f"  files           {control_files}  ({control_bytes:,} bytes)",
        f"  files covering  {cover_control} of {control_files}",
        f"  scan            {t_control * 1000:.1f} ms (median of 3)",
        "",
        f"z-ordered {ZORDER_URI}",
        f"  files           {zt_files_after}  ({zt_bytes_after:,} bytes)",
        f"  files covering  {cover_after} of {zt_files_after}",
        f"  scan            {t_after * 1000:.1f} ms (median of 3)",
        f"  z_order         {zres}",
        "",
        f"speed-up          {speedup:.2f}x",
        "both arms were written and compacted identically; only the clustering differs,",
        "so the difference in files covering the filter is attributable to z_order alone",
    ]

    for name, lines in (
        ("baseline", baseline_lines),
        ("compacted", compacted_lines),
        ("zorder", zorder_lines),
    ):
        path = OUT / f"{name}.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n--- {path} ---")
        print("\n".join(lines))

    con.close()

    ok = files_after < files_before and matched == matched_after and cover_after < cover_control
    print(
        f"\ncompaction reduced files: {files_after < files_before}; "
        f"rows stable: {matched == matched_after}; "
        f"clustering narrowed the filter: {cover_after < cover_control}"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
