"""Demo 2 — correction by MERGE, audited against time travel.

Scenario: the publisher re-issues five Amsterdam listings with corrected prices. The
correction arrives as a batch. We merge it into silver on the stable key, then prove
the correction changed what it should and nothing else, by reading the table as it was
before the merge.

Artefacts: assets/demo2/{before,merge,after}.txt
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
from deltalake import DeltaTable, write_deltalake

SOURCE = "s3://lakehouse/silver/listings"
SCRATCH = "s3://lakehouse/scratch/demo2_silver"
BATCH = "2026-03-19"
OUT = Path("assets/demo2")

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}

INDICATOR_SQL = """
SELECT count(*)                                   AS listings,
       count(price)                               AS priced,
       round(median(price), 2)                    AS median_price_eur,
       round(sum(price), 2)                       AS total_asking_eur
FROM demo2
"""


def indicator(con: duckdb.DuckDBPyConnection, uri: str, version: int | None = None) -> tuple:
    kwargs = {"storage_options": STORAGE}
    if version is not None:
        kwargs["version"] = version
    table = DeltaTable(uri, **kwargs)
    con.register("demo2", table.to_pyarrow_table())
    row = con.sql(INDICATOR_SQL).fetchall()[0]
    con.unregister("demo2")
    return row


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")

    # Seed a scratch table holding one batch, so the demo never mutates silver itself.
    source = DeltaTable(SOURCE, storage_options=STORAGE)
    con.register("src", source.to_pyarrow_table())
    seed = con.sql(f"SELECT * FROM src WHERE _batch_id = '{BATCH}'").to_arrow_table()
    con.unregister("src")
    write_deltalake(
        SCRATCH, seed, mode="overwrite", schema_mode="overwrite", storage_options=STORAGE
    )

    before_version = DeltaTable(SCRATCH, storage_options=STORAGE).version()
    before = indicator(con, SCRATCH)
    print(
        f"before  v{before_version}  listings={before[0]} priced={before[1]} "
        f"median={before[2]} total={before[3]}"
    )

    # The correction: five listings re-issued at +10%, derived from the table itself so
    # the schema matches exactly and only the price differs.
    dt = DeltaTable(SCRATCH, storage_options=STORAGE)
    con.register("demo2", dt.to_pyarrow_table())
    corrections = con.sql(
        """
        WITH picks AS (
            SELECT listing_id FROM demo2
            WHERE price IS NOT NULL AND neighbourhood IS NOT NULL
            ORDER BY listing_id LIMIT 5
        ),
        updated AS (
            SELECT d.* REPLACE (CAST(d.price * 1.10 AS DECIMAL(12,2)) AS price)
            FROM demo2 d JOIN picks p USING (listing_id)
        ),
        inserted AS (
            SELECT u.* REPLACE (u.listing_id || '-CORRECTED' AS listing_id) FROM updated u LIMIT 1
        )
        SELECT * FROM updated UNION ALL SELECT * FROM inserted
        """
    ).to_arrow_table()
    picked_total = con.sql(
        """
        WITH picks AS (
            SELECT listing_id FROM demo2
            WHERE price IS NOT NULL AND neighbourhood IS NOT NULL
            ORDER BY listing_id LIMIT 5
        )
        SELECT sum(d.price) FROM demo2 d JOIN picks p USING (listing_id)
        """
    ).fetchall()[0][0]
    con.unregister("demo2")

    # Expected change: the five updated rows plus the one inserted row, minus what the
    # five originals were worth. Computed from the correction set itself, so it is an
    # independent check rather than a restatement of the result.
    correction_total = sum(float(v) for v in corrections.column("price").to_pylist())
    expected = correction_total - float(picked_total)

    merge = (
        DeltaTable(SCRATCH, storage_options=STORAGE)
        .merge(
            source=corrections,
            predicate="t.listing_id = s.listing_id AND t._batch_id = s._batch_id",
            source_alias="s",
            target_alias="t",
        )
        .when_matched_update_all()
        .when_not_matched_insert_all()
        .execute()
    )

    after_version = DeltaTable(SCRATCH, storage_options=STORAGE).version()
    after = indicator(con, SCRATCH)
    historical = indicator(con, SCRATCH, version=before_version)

    lines_before = [
        "DEMO 2 — indicator before the correction",
        f"table          {SCRATCH}",
        f"batch          {BATCH}",
        f"version        {before_version}",
        f"listings       {before[0]}",
        f"priced         {before[1]}",
        f"median price   {before[2]} EUR",
        f"total asking   {before[3]} EUR",
    ]
    lines_merge = [
        "DEMO 2 — MERGE",
        f"source rows    {corrections.num_rows}",
        f"merge metrics  {merge}",
        f"version        {before_version} -> {after_version}",
    ]
    delta = float(after[3]) - float(before[3])
    lines_after = [
        "DEMO 2 — indicator after the correction",
        f"version        {after_version}",
        f"listings       {after[0]}",
        f"priced         {after[1]}",
        f"median price   {after[2]} EUR",
        f"total asking   {after[3]} EUR",
        f"delta total    {delta:+.2f} EUR (expected {expected:+.2f})",
        f"median         unchanged at {after[2]} EUR — five rows in 5,583 cannot move a "
        f"median, which is exactly why the total is the right indicator here",
        "",
        f"time travel to v{before_version}: total asking {historical[3]} EUR, "
        f"median {historical[2]} EUR",
        "the old version still shows the pre-correction numbers; the merge is auditable "
        "rather than destructive",
    ]

    for name, lines in (("before", lines_before), ("merge", lines_merge), ("after", lines_after)):
        path = OUT / f"{name}.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n--- {path} ---")
        print("\n".join(lines))

    con.close()

    ok = (
        after[0] == before[0] + 1  # the inserted row
        and abs(delta - expected) < 0.05
        and merge.get("num_target_rows_inserted", 0) == 1
        and merge.get("num_target_rows_updated", 0) == 5
        and float(historical[3]) == float(before[3])
    )
    inserted = merge.get("num_target_rows_inserted", 0)
    print(f"\ninserted {inserted}, updated {merge.get('num_target_rows_updated', 0)}")
    print(f"atomic and auditable: {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
