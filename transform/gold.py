"""Gold: business aggregates, one table per question, updated batch by batch.

Every gold table is partitioned by `_batch_id`, and each query groups by it. A refresh only
recomputes batches that are new or whose silver data changed, and replaces just that
partition:

    write_deltalake(uri, rows, mode="overwrite", predicate="_batch_id = '<batch>'", ...)

A batch has changed when its source hashes (`_source_sha256`) change. If nothing changed, no
new Delta version is written. Gold keeps these hashes in its own `_source_sha256` column.

Tables with prices also carry `listings`, `priced` and `priced_share`, so the reader knows
how many listings have a price.

Run: uv run python -m transform.gold            # only new or changed batches
     uv run python -m transform.gold --full     # rebuild every table
"""

from __future__ import annotations

import os
import re
import sys

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
from deltalake import DeltaTable, write_deltalake

from ingest.storage import STORAGE, lake_uri

SILVER = lake_uri("silver/listings")
GOLD = lake_uri("gold")
PARTITION = ["_batch_id"]
_SAFE_BATCH = re.compile(r"^[A-Za-z0-9_-]+$")

QUERIES = {
    # Q1 — how does the asking price move per neighbourhood, and who is actually priced?
    "price_by_neighbourhood": """
        SELECT _batch_id, snapshot_date, neighbourhood,
               count(*)                                   AS listings,
               count(price)                               AS priced,
               round(count(price)::DOUBLE / count(*), 4)  AS priced_share,
               median(price)                              AS median_price,
               quantile_cont(price, 0.25)                 AS p25_price,
               quantile_cont(price, 0.75)                 AS p75_price,
               round(avg(price), 2)                       AS mean_price
        FROM silver
        GROUP BY 1, 2, 3
    """,
    # Q2 — is the market professionalising? Share of listings held by multi-listing hosts.
    "host_concentration": """
        SELECT _batch_id, snapshot_date,
               count(*)                                                        AS listings,
               count(DISTINCT host_key)                                        AS hosts,
               round(count(*)::DOUBLE / count(DISTINCT host_key), 2)  AS per_host,
               count(*) FILTER (WHERE host_listings_count >= 10)  AS pro_host_listings,
               round(count(*) FILTER (WHERE host_listings_count >= 10)::DOUBLE
                     / count(*), 4)                                            AS pro_share
        FROM silver
        GROUP BY 1, 2
    """,
    # Q3 — supply pressure: how much of the year is inventory actually available?
    "availability_pressure": """
        SELECT _batch_id, snapshot_date, neighbourhood,
               count(*)                                   AS listings,
               round(avg(availability_365), 1)            AS avg_available_days,
               round(median(availability_365), 1)         AS median_available_days,
               count(*) FILTER (WHERE availability_365 = 0)  AS never_available,
               count(*) FILTER (WHERE availability_365 >= 300) AS almost_always
        FROM silver
        GROUP BY 1, 2, 3
    """,
    # Q4 — regulatory compliance: does the listing carry the municipal registration number?
    "license_compliance": """
        SELECT _batch_id, snapshot_date, neighbourhood,
               count(*)                                              AS listings,
               count(license)                                        AS with_license,
               round(count(license)::DOUBLE / count(*), 4)           AS license_share
        FROM silver
        GROUP BY 1, 2, 3
    """,
    # Q5 — demand signal: review volume per listing, and how much of the stock never sold.
    # Built from the listing-level `number_of_reviews` count the platform publishes, not from
    # the person-level reviews table, so erasing a reviewer never requires recomputing it.
    "review_velocity": """
        SELECT _batch_id, snapshot_date, room_type,
               count(*)                                              AS listings,
               sum(coalesce(number_of_reviews, 0))                   AS reviews_total,
               round(avg(number_of_reviews), 1)                      AS reviews_per_listing,
               count(*) FILTER (WHERE number_of_reviews = 0)         AS never_reviewed,
               round(avg(review_scores_rating), 2)                   AS avg_rating
        FROM silver
        GROUP BY 1, 2, 3
    """,
}


def fingerprints(table: pa.Table) -> dict[str, str]:
    """batch_id -> sorted distinct `_source_sha256` values, comma-joined."""
    con = duckdb.connect()
    con.register("t", table.select(["_batch_id", "_source_sha256"]))
    rows = con.sql(
        """
        SELECT _batch_id, string_agg(DISTINCT _source_sha256, ',' ORDER BY _source_sha256)
        FROM t GROUP BY 1
        """
    ).fetchall()
    con.close()
    return {batch: sha for batch, sha in rows}


def gold_state(uri: str) -> dict[str, str] | None:
    """The source hashes each partition of a gold table was built from.

    None means the table must be built from scratch: it does not exist or uses an older layout.
    """
    try:
        dt = DeltaTable(uri, storage_options=STORAGE)
    except Exception:
        return None
    names = {field.name for field in dt.schema().fields}
    if dt.metadata().partition_columns != PARTITION or "_source_sha256" not in names:
        return None
    table = dt.to_pyarrow_table(columns=["_batch_id", "_source_sha256"])
    return dict(
        zip(
            table.column("_batch_id").to_pylist(),
            table.column("_source_sha256").to_pylist(),
            strict=True,
        )
    )


def aggregate(silver: pa.Table, batch: str, sql: str, fingerprint: str) -> pa.Table:
    """Run one gold query over one batch of silver, stamped with that batch's fingerprint."""
    rows = silver.filter(pc.equal(silver.column("_batch_id"), batch))
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.register("silver", rows)
    table = con.sql(sql).to_arrow_table()
    con.close()
    return table.append_column(
        "_source_sha256", pa.array([fingerprint] * table.num_rows, pa.string())
    )


def refresh(
    silver_uri: str = SILVER, gold_root: str = GOLD, full: bool = False
) -> dict[str, list[str]]:
    """Bring every gold table in line with silver. Returns the batches written per table."""
    silver = DeltaTable(silver_uri, storage_options=STORAGE).to_pyarrow_table()
    wanted = fingerprints(silver)
    for batch in wanted:
        if not _SAFE_BATCH.match(batch):
            raise ValueError(f"refusing to build a predicate from batch id {batch!r}")

    written: dict[str, list[str]] = {}
    for name, sql in QUERIES.items():
        uri = f"{gold_root}/{name}"
        current = None if full else gold_state(uri)
        if current is None:
            todo, gone = sorted(wanted), []
        else:
            todo = sorted(b for b, sha in wanted.items() if current.get(b) != sha)
            gone = sorted(set(current) - set(wanted))

        for index, batch in enumerate(todo):
            rows = aggregate(silver, batch, sql, wanted[batch])
            if current is None and index == 0:
                # First partition of a new (or rebuilt) table: replace whatever is there,
                # layout included. Every later partition is a predicate overwrite.
                write_deltalake(
                    uri,
                    rows,
                    mode="overwrite",
                    schema_mode="overwrite",
                    partition_by=PARTITION,
                    storage_options=STORAGE,
                )
            else:
                write_deltalake(
                    uri,
                    rows,
                    mode="overwrite",
                    predicate=f"_batch_id = '{batch}'",
                    partition_by=PARTITION,
                    storage_options=STORAGE,
                )
        for batch in gone:
            DeltaTable(uri, storage_options=STORAGE).delete(f"_batch_id = '{batch}'")
        written[name] = todo
    return written


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    full = "--full" in argv
    written = refresh(full=full)
    print("full rebuild, batch by batch" if full else "incremental refresh")
    for name, batches in written.items():
        dt = DeltaTable(f"{GOLD}/{name}", storage_options=STORAGE)
        rows = dt.to_pyarrow_table(columns=["_batch_id"]).num_rows
        what = ", ".join(batches) if batches else "nothing new"
        print(f"[ok] {name:24} v{dt.version():<3} {rows:>5} rows  rewrote: {what}")
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    # delta-rs can abort during interpreter teardown after the work is complete; leave first.
    os._exit(code)
