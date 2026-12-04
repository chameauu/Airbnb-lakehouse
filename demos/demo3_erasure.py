"""Demo 3: erase one person from every table that holds them, and record it.

A DELETE only hides a row: older versions still show it, and the next snapshot brings it
back. So erasure is done in steps for each table: delete, show the old version still has the
rows, vacuum the history, then record the person in a register so the next ingest drops them.

The person is a reviewer. They appear in two tables:

* `bronze/reviews`: every review, once per snapshot that published it;
* `silver/reviews`: one row per review id.

No gold table uses reviewer data; the demo checks this.

Both tables are erased on scratch copies, so the real tables keep their history (demo 5
reads it). The register stores only a salted hash, never the id or the name.

Writes assets/demo3_erasure/{before,deleted,time_travel,purged,gold,reingest_guard,register}.txt.

Run: uv run python -m demos.demo3_erasure
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import duckdb
import pyarrow.compute as pc
from deltalake import DeltaTable, write_deltalake

from ingest import erasure
from ingest.erasure import filter_suppressed
from ingest.storage import STORAGE, lake_uri
from transform import gold

LAYERS = [
    # (label, source table, scratch copy)
    ("bronze/reviews", lake_uri("bronze/reviews"), lake_uri("scratch/demo3_bronze_reviews")),
    ("silver/reviews", lake_uri("silver/reviews"), lake_uri("scratch/demo3_silver_reviews")),
]
REQUEST = "DEMO-ERASURE-001"
OUT = Path("assets/demo3_erasure")


def count_for(uri: str, reviewer_id: str, version: int | None = None) -> int:
    kwargs = {"storage_options": STORAGE}
    if version is not None:
        kwargs["version"] = version
    column = DeltaTable(uri, **kwargs).to_pyarrow_table(columns=["reviewer_id"])
    return int(pc.sum(pc.equal(column.column("reviewer_id"), reviewer_id)).as_py() or 0)


def total_rows(uri: str) -> int:
    return (
        DeltaTable(uri, storage_options=STORAGE).to_pyarrow_table(columns=["reviewer_id"]).num_rows
    )


def pick_subject() -> tuple[str, int]:
    """Pick a reviewer present in at least two snapshots, with few reviews.

    Two snapshots are needed to show erasure across batches. The choice is deterministic, so
    each run picks the same person.
    """
    con = duckdb.connect()
    con.register(
        "b",
        DeltaTable(LAYERS[0][1], storage_options=STORAGE).to_pyarrow_table(
            columns=["reviewer_id", "_batch_id"]
        ),
    )
    reviewer_id, n = con.sql(
        """
        SELECT reviewer_id, count(*) AS n
        FROM b
        -- An ordinary platform id: a one-character id is an artefact of the source, not a
        -- representative person, and would make every check on the register trivially fuzzy.
        WHERE reviewer_id IS NOT NULL AND regexp_matches(reviewer_id, '^[0-9]{5,}$')
        GROUP BY 1 HAVING count(DISTINCT _batch_id) >= 2 AND count(*) BETWEEN 2 AND 6
        ORDER BY count(DISTINCT _batch_id) DESC, n ASC, reviewer_id
        LIMIT 1
        """
    ).fetchall()[0]
    con.close()
    return reviewer_id, int(n)


def erase(label: str, source: str, scratch: str, reviewer_id: str) -> dict:
    """On a fresh scratch copy: DELETE, read the old version, VACUUM, check it is gone."""
    write_deltalake(
        scratch,
        DeltaTable(source, storage_options=STORAGE).to_pyarrow_table(),
        mode="overwrite",
        schema_mode="overwrite",
        storage_options=STORAGE,
    )
    r: dict = {"label": label, "scratch": scratch}
    r["before_version"] = DeltaTable(scratch, storage_options=STORAGE).version()
    r["total_before"] = total_rows(scratch)
    r["rows_before"] = count_for(scratch, reviewer_id)

    # 1. Delete from the current version.
    DeltaTable(scratch, storage_options=STORAGE).delete(f"reviewer_id = '{reviewer_id}'")
    r["deleted_version"] = DeltaTable(scratch, storage_options=STORAGE).version()
    r["rows_now"] = count_for(scratch, reviewer_id)
    r["total_now"] = total_rows(scratch)

    # 2. The rows are still readable in the version before the delete.
    r["rows_in_history"] = count_for(scratch, reviewer_id, version=r["before_version"])

    # 3. Vacuum that history away. Both defaults must be overridden or nothing is deleted.
    dt = DeltaTable(scratch, storage_options=STORAGE)
    r["planned"] = len(dt.vacuum(retention_hours=0, dry_run=True, enforce_retention_duration=False))
    r["removed"] = len(
        dt.vacuum(retention_hours=0, dry_run=False, enforce_retention_duration=False)
    )

    # 4. The old version must now be unreachable.
    r["purge_error"] = "no error — history still readable"
    try:
        count_for(scratch, reviewer_id, version=r["before_version"])
    except Exception as exc:
        r["purge_error"] = f"{type(exc).__name__}: {str(exc).splitlines()[0][:140]}"

    r["checks"] = {
        "subject found": r["rows_before"] > 0,
        "deleted from current": r["rows_now"] == 0,
        "still in history": r["rows_in_history"] == r["rows_before"],
        "no collateral deletion": r["total_now"] == r["total_before"] - r["rows_before"],
        "vacuum removed files": r["removed"] > 0,
        "old version unreachable": "no error" not in r["purge_error"],
    }
    return r


def section(results: list[dict], render) -> list[str]:
    lines: list[str] = []
    for r in results:
        lines += [f"[{r['label']}]  scratch copy {r['scratch']}", *render(r), ""]
    return lines


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    reviewer_id, expected_bronze = pick_subject()
    key = erasure.subject_key(reviewer_id)

    results = [erase(label, src, scratch, reviewer_id) for label, src, scratch in LAYERS]
    bronze_r, silver_r = results

    # Gold: does any gold query read a reviews table? Checked from the queries themselves.
    gold_readers = [
        name
        for name, sql in gold.QUERIES.items()
        if any("review" in source for source in re.findall(r"\bFROM\s+(\w+)", sql))
    ]

    # The register: one entry for this request, covering both tables.
    erasure.register_erasure(
        subject_key_value=key,
        table_name=",".join(r["label"] for r in results),
        rows_removed=sum(r["rows_before"] for r in results),
        files_purged=sum(r["removed"] for r in results),
        request_reference=REQUEST,
    )
    entries = erasure.register_entries(key)
    register = DeltaTable(erasure.register_uri(), storage_options=STORAGE).to_pyarrow_table()
    row = next(
        r
        for r in register.to_pylist()
        if r["subject_key"] == key and r["request_reference"] == REQUEST
    )

    # Re-ingest guard: the next snapshot of the same source still contains the person.
    upstream = DeltaTable(LAYERS[0][1], storage_options=STORAGE).to_pyarrow_table(
        columns=["reviewer_id"]
    )
    would_reingest = count_for(LAYERS[0][1], reviewer_id)
    kept, _ = filter_suppressed(upstream)
    surviving = int(pc.sum(pc.equal(kept.column("reviewer_id"), reviewer_id)).as_py() or 0)

    files = {
        "before": [
            "DEMO 3 — before erasure",
            "subject            [redacted in this artefact; only its salted hash is stored]",
            "",
            *section(
                results,
                lambda r: [
                    f"version            {r['before_version']}",
                    f"total rows         {r['total_before']}",
                    f"subject rows       {r['rows_before']}",
                ],
            ),
            "bronze holds one row per snapshot that re-published the review; silver holds one",
            "row per distinct review, so the two counts differ for the same person.",
        ],
        "deleted": [
            "DEMO 3 — after DELETE from the current version",
            "",
            *section(
                results,
                lambda r: [
                    f"version            {r['before_version']} -> {r['deleted_version']}",
                    f"subject rows now   {r['rows_now']}",
                    f"total rows         {r['total_now']}  "
                    f"(expected {r['total_before'] - r['rows_before']})",
                ],
            ),
            "the rows are gone from the current version of both tables, and nothing else moved",
        ],
        "time_travel": [
            "DEMO 3 — the same rows, still readable in the old version",
            "",
            *section(
                results,
                lambda r: [
                    f"reading version    {r['before_version']}",
                    f"subject rows       {r['rows_in_history']}",
                ],
            ),
            "this is the point: a DELETE hides a row, it does not erase it. Anyone who can read",
            "an old version can still see the person — in bronze and in silver.",
        ],
        "purged": [
            "DEMO 3 — VACUUM",
            "retention_hours=0, dry_run=False, enforce_retention_duration=False",
            "",
            *section(
                results,
                lambda r: [
                    f"files planned      {r['planned']}",
                    f"files removed      {r['removed']}",
                    f"re-reading v{r['before_version']}      {r['purge_error']}",
                ],
            ),
            "both defaults had to be overridden: dry_run defaults to True and would delete",
            "nothing, and enforce_retention_duration defaults to True and refuses under 7 days.",
            "The history that held the person is gone from both layers.",
        ],
        "gold": [
            "DEMO 3 — gold",
            f"gold tables reading a reviews table   {gold_readers or 'none'}",
            "gold/review_velocity aggregates the listing-level number_of_reviews count the",
            "platform publishes, not person-level reviews. No gold partition holds the subject,",
            "so there is nothing to recompute. If a gold table ever read silver/reviews, the",
            "erasure would have to rewrite its affected partitions with a predicate overwrite.",
        ],
        "reingest_guard": [
            "DEMO 3 — the snapshot problem",
            f"rows still in the source   {would_reingest}",
            f"rows surviving the guard   {surviving}",
            "the next snapshot of the same source still contains this person. Without a",
            "register applied at ingest, the erasure silently undoes itself on the next load.",
        ],
        "register": [
            "DEMO 3 — erasure register (append-only, one entry per request)",
            f"entries for this subject   {entries}",
            f"subject_key        {row['subject_key']}",
            f"erased_at          {row['erased_at']}",
            f"table_name         {row['table_name']}",
            f"rows_removed       {row['rows_removed']}  "
            f"(bronze {bronze_r['rows_before']} + silver {silver_r['rows_before']})",
            f"files_purged       {row['files_purged']}",
            f"request_reference  {row['request_reference']}",
            "",
            "the register is itself personal data, so the identifier is stored as a salted hash",
            "and the name is never read, let alone written",
        ],
    }
    for name, lines in files.items():
        path = OUT / f"{name}.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n--- {path} ---")
        print("\n".join(lines))

    checks = {f"{r['label']}: {k}": v for r in results for k, v in r["checks"].items()}
    checks |= {
        "bronze count matches selection": bronze_r["rows_before"] == expected_bronze,
        "no gold table holds reviews": not gold_readers,
        "register holds exactly one entry": entries == 1,
        "register stores no identifier": all(str(v) != reviewer_id for v in row.values()),
        "guard suppresses reingest": surviving == 0,
        "source still has the person": would_reingest > 0,
    }
    for label, passed in checks.items():
        print(f"  [{'ok' if passed else 'FAIL'}] {label}")
    ok = all(checks.values())
    print(f"\nerasure verified: {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
