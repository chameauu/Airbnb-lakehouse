"""Demo 3 — erasure of a data subject across layers, with a register.

The honest problem this demonstrates: a DELETE only hides a row. It stays readable through time
travel, and the next snapshot of the same source republishes the person. So erasure is three
operations, not one — delete, prove the old version still holds it, then vacuum that history away —
followed by a register that stops the next ingest from resurrecting it.

The subject is a reviewer. That is the person-level record in this dataset: a reviewer id, a name
and free text, appearing across several snapshots.

Artefacts: assets/demo3/{before,deleted,time_travel,purged,reingest_guard,register}.txt
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import duckdb
from deltalake import DeltaTable, write_deltalake

from ingest import erasure
from ingest.erasure import filter_suppressed
from ingest.storage import STORAGE

SOURCE = "s3://lakehouse/bronze/reviews"
SCRATCH = "s3://lakehouse/scratch/demo3_reviews"
OUT = Path("assets/demo3")

# The register and the salt belong to the pipeline, not to this script. A demo with its own
# salt writes hashes the ingest guard cannot match — which is exactly how an erasure silently
# fails and the person reappears in the next batch.
subject_key = erasure.subject_key
REGISTER = erasure.register_uri()


def count_for(uri: str, column: str, value: str, version: int | None = None) -> int:
    kwargs = {"storage_options": STORAGE}
    if version is not None:
        kwargs["version"] = version
    con = duckdb.connect()
    con.register("t", DeltaTable(uri, **kwargs).to_pyarrow_table())
    n = con.sql(f"SELECT count(*) FROM t WHERE {column} = '{value}'").fetchall()[0][0]
    con.close()
    return int(n)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")

    # Seed a scratch copy of the whole reviews table — every batch — so erasure is demonstrated
    # across layers and across snapshots, not on one convenient slice.
    src = DeltaTable(SOURCE, storage_options=STORAGE)
    con.register("src", src.to_pyarrow_table())
    seed = con.sql("SELECT * FROM src").to_arrow_table()
    con.unregister("src")
    write_deltalake(
        SCRATCH, seed, mode="overwrite", schema_mode="overwrite", storage_options=STORAGE
    )

    # Pick a subject present in more than one snapshot: if they appear once, cross-batch
    # erasure cannot be shown and the demo quietly becomes a single-row delete.
    con.register("seed", seed)
    subject = con.sql(
        """
        SELECT reviewer_id, any_value(reviewer_name) AS name,
               count(*) AS n, count(DISTINCT _batch_id) AS batches
        FROM seed
        WHERE reviewer_id IS NOT NULL AND reviewer_name IS NOT NULL
        GROUP BY 1 HAVING count(DISTINCT _batch_id) >= 2 AND count(*) BETWEEN 2 AND 6
        ORDER BY batches DESC, n ASC
        LIMIT 1
        """
    ).fetchall()[0]
    con.unregister("seed")
    reviewer_id, _reviewer_name = subject[0], subject[1]
    expected = int(subject[2])

    before_version = DeltaTable(SCRATCH, storage_options=STORAGE).version()
    total_before = DeltaTable(SCRATCH, storage_options=STORAGE).to_pyarrow_table().num_rows
    rows_before = count_for(SCRATCH, "reviewer_id", reviewer_id)

    # 1. Delete from the current version.
    dt = DeltaTable(SCRATCH, storage_options=STORAGE)
    dt.delete(f"reviewer_id = '{reviewer_id}'")
    deleted_version = DeltaTable(SCRATCH, storage_options=STORAGE).version()
    rows_now = count_for(SCRATCH, "reviewer_id", reviewer_id)
    total_now = DeltaTable(SCRATCH, storage_options=STORAGE).to_pyarrow_table().num_rows

    # 2. Prove the row is still readable in the version before the delete.
    rows_in_history = count_for(SCRATCH, "reviewer_id", reviewer_id, version=before_version)

    # 3. Vacuum that history away. Both defaults must be overridden or nothing is deleted.
    dt = DeltaTable(SCRATCH, storage_options=STORAGE)
    planned = dt.vacuum(retention_hours=0, dry_run=True, enforce_retention_duration=False)
    removed = dt.vacuum(retention_hours=0, dry_run=False, enforce_retention_duration=False)

    # 4. The old version must now be unreachable.
    purge_error = "no error — history still readable"
    try:
        count_for(SCRATCH, "reviewer_id", reviewer_id, version=before_version)
    except Exception as exc:
        purge_error = f"{type(exc).__name__}: {str(exc).splitlines()[0][:140]}"

    # 5. Re-ingest guard: the next snapshot of the same source still contains the person.
    # The register lives in the pipeline (ingest.erasure), not in this script — which is the
    # difference between an erasure that survives the next quarterly batch and one that does not.
    row = {
        "subject_key": subject_key(reviewer_id),
        "erased_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "table_name": "reviews",
        "rows_removed": rows_before,
        "files_purged": len(removed),
        "request_reference": "DEMO-ERASURE-001",
    }
    erasure.register_erasure(
        subject_key_value=row["subject_key"],
        table_name=row["table_name"],
        rows_removed=row["rows_removed"],
        files_purged=row["files_purged"],
        request_reference=row["request_reference"],
    )

    # Re-run the pipeline's own filter against an upstream re-publication of the person.
    upstream = src.to_pyarrow_table()
    upstream_ids = [str(r) for r in upstream.column("reviewer_id").to_pylist()]
    would_reingest = sum(1 for r in upstream_ids if r == reviewer_id)
    kept, suppressed_rows = filter_suppressed(upstream)
    kept_ids = [str(r) for r in kept.column("reviewer_id").to_pylist()]
    surviving = sum(1 for r in kept_ids if r == reviewer_id)
    con.close()

    files = [
        (
            "before",
            [
                "DEMO 3 — before erasure",
                f"table              {SCRATCH}",
                "batches            all four snapshots",
                f"version            {before_version}",
                f"total rows         {total_before}",
                f"subject rows       {rows_before}",
                "subject            [redacted in this artefact]",
            ],
        ),
        (
            "deleted",
            [
                "DEMO 3 — after DELETE from the current version",
                f"version            {before_version} -> {deleted_version}",
                f"subject rows now   {rows_now}",
                f"total rows         {total_now}  (expected {total_before - rows_before})",
                "the row is gone from the current version, and nothing else moved",
            ],
        ),
        (
            "time_travel",
            [
                "DEMO 3 — the same row, still readable in the old version",
                f"reading version    {before_version}",
                f"subject rows       {rows_in_history}",
                "this is the point: a DELETE hides a row, it does not erase it. Anyone who can",
                "read an old version can still see the person.",
            ],
        ),
        (
            "purged",
            [
                "DEMO 3 — VACUUM",
                f"files planned      {len(planned)}",
                f"files removed      {len(removed)}",
                "retention_hours=0, dry_run=False, enforce_retention_duration=False",
                "both defaults had to be overridden: dry_run defaults to True and would delete",
                "nothing, and enforce_retention_duration defaults to True and refuses under 7 days",
                "",
                f"re-reading version {before_version}: {purge_error}",
                "the history that held the person is gone, which is what makes the erasure real",
            ],
        ),
        (
            "reingest_guard",
            [
                "DEMO 3 — the snapshot problem",
                f"rows still in the source   {would_reingest}",
                f"rows surviving the guard   {surviving}",
                "the next snapshot of the same source still contains this person. Without a",
                "register applied at ingest, the erasure silently undoes itself on the next load.",
                "The register stores a salted hash, never the identifier itself.",
            ],
        ),
        (
            "register",
            [
                "DEMO 3 — erasure register (append-only)",
                f"subject_key        {row['subject_key']}",
                f"erased_at          {row['erased_at']}",
                f"table_name         {row['table_name']}",
                f"rows_removed       {row['rows_removed']}",
                f"files_purged       {row['files_purged']}",
                f"request_reference  {row['request_reference']}",
                "",
                "the register is itself personal data, so the identifier is stored as a hash and",
                "the name is never written here",
            ],
        ),
    ]

    for name, lines in files:
        path = OUT / f"{name}.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n--- {path} ---")
        print("\n".join(lines))

    checks = {
        "subject rows found == expected": rows_before == expected,
        "deleted from current": rows_now == 0,
        "still in history": rows_in_history == expected,
        "no collateral deletion": total_now == total_before - rows_before,
        "vacuum removed files": len(removed) > 0,
        "old version unreachable": "no error" not in purge_error,
        "guard suppresses reingest": surviving == 0,
        "source still has the person": would_reingest > 0,
    }
    for label, passed in checks.items():
        print(f"  [{'ok' if passed else 'FAIL'}] {label}")
    ok = (
        rows_before == expected
        and rows_now == 0
        and rows_in_history == expected
        and total_now == total_before - rows_before
        and len(removed) > 0
        and "no error" not in purge_error
        and surviving == 0
        and would_reingest > 0
    )
    print(f"\nerasure verified: {ok}")
    return 0 if ok else 1


def _exists(uri: str) -> bool:
    try:
        DeltaTable(uri, storage_options=STORAGE)
        return True
    except Exception:
        return False


def _register_keys() -> list[str]:
    if not _exists(REGISTER):
        return []
    table = DeltaTable(REGISTER, storage_options=STORAGE).to_pyarrow_table()
    return table.column("subject_key").to_pylist()


if __name__ == "__main__":
    sys.exit(main())
