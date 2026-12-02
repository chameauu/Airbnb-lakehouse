"""Silver — cast once, deduplicate, quarantine what fails a rule.

Bronze keeps every value as text on purpose. Silver is the only place a cast happens.

Two different questions are answered by two different tables, because they are not the
same question:

* **Validity** — is this row well formed? A row with no `id`, impossible coordinates or
  no `minimum_nights` cannot be trusted at all, so it leaves the clean table and goes to
  quarantine with the rule it broke.
* **Usability for pricing** — a row can be perfectly valid and still carry no price.
  Inside Airbnb withholds `price` for many Amsterdam listings (all of the 2025-12
  snapshot). Those rows are not errors and must not sit in a quarantine table, which
  would corrupt the rejection rate: they go to `listing_prices_excluded` with an
  `_exclusion_reason`, and the validity rate stays honest at 0.72%.

Run: uv run python -m transform.silver
"""

from __future__ import annotations

import contextlib
import os
import sys

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
from deltalake import DeltaTable, write_deltalake

from ingest.storage import STORAGE

BRONZE = "s3://lakehouse/bronze/listings"
SILVER = "s3://lakehouse/silver/listings"
QUARANTINE = "s3://lakehouse/silver/listings_quarantine"
PRICES = "s3://lakehouse/silver/listing_prices"
PRICES_EXCLUDED = "s3://lakehouse/silver/listing_prices_excluded"
NEIGHBOURHOOD = "s3://lakehouse/silver/dim_neighbourhood"

# Five validity rules. Each yields the name of the first rule the row breaks, or NULL.
RULE_SQL = """
CASE
    WHEN id IS NULL OR trim(id) = ''                        THEN 'id_missing'
    WHEN price IS NOT NULL AND trim(price) <> ''
     AND TRY_CAST(regexp_replace(price, '[$,]', '', 'g') AS DECIMAL(12,2)) IS NULL
                                                            THEN 'price_unparseable'
    WHEN TRY_CAST(regexp_replace(price, '[$,]', '', 'g') AS DECIMAL(12,2)) < 0
                                                            THEN 'price_negative'
    WHEN TRY_CAST(latitude AS DOUBLE) IS NULL
      OR TRY_CAST(latitude AS DOUBLE) NOT BETWEEN -90 AND 90
      OR TRY_CAST(longitude AS DOUBLE) IS NULL
      OR TRY_CAST(longitude AS DOUBLE) NOT BETWEEN -180 AND 180
                                                            THEN 'coordinates_out_of_range'
    WHEN room_type IS NULL OR trim(room_type) = ''          THEN 'room_type_missing'
    WHEN TRY_CAST(minimum_nights AS INTEGER) IS NULL
      OR TRY_CAST(minimum_nights AS INTEGER) < 1            THEN 'minimum_nights_missing'
END
"""

TYPED_SQL = f"""
WITH src AS (SELECT * FROM bronze),
typed AS (
    SELECT
        {RULE_SQL.strip()} AS _rule,
        trim(id)                                            AS listing_id,
        _batch_id,
        CAST(_batch_id AS DATE)                             AS snapshot_date,
        NULLIF(trim(name), '')                              AS name,
        TRY_CAST(regexp_replace(price, '[$,]', '', 'g') AS DECIMAL(12,2)) AS price,
        NULLIF(trim(room_type), '')                         AS room_type,
        TRY_CAST(accommodates AS INTEGER)                   AS accommodates,
        TRY_CAST(bedrooms AS INTEGER)                        AS bedrooms,
        TRY_CAST(beds AS INTEGER)                            AS beds,
        TRY_CAST(latitude AS DOUBLE)                        AS latitude,
        TRY_CAST(longitude AS DOUBLE)                       AS longitude,
        NULLIF(trim(neighbourhood_cleansed), '')            AS neighbourhood,
        NULLIF(trim(neighbourhood_group_cleansed), '')      AS district,
        NULLIF(trim(property_type), '')                     AS property_type,
        TRY_CAST(minimum_nights AS INTEGER)                 AS minimum_nights,
        TRY_CAST(availability_365 AS INTEGER)               AS availability_365,
        TRY_CAST(number_of_reviews AS INTEGER)              AS number_of_reviews,
        TRY_CAST(review_scores_rating AS DOUBLE)            AS review_scores_rating,
        NULLIF(trim(license), '')                           AS license,
        TRY_CAST(calculated_host_listings_count AS INTEGER) AS host_listings_count,
        NULLIF(trim(host_id), '')                           AS host_key,
        -- Derived columns. Each is a decision, not a reformatting, so each is computed once
        -- here and never recomputed downstream.
        round(TRY_CAST(regexp_replace(price, '[$,]', '', 'g') AS DECIMAL(12,2))
              / nullif(TRY_CAST(accommodates AS INTEGER), 0), 2) AS price_per_person,
        coalesce(TRY_CAST(calculated_host_listings_count AS INTEGER) >= 10,
                 false)                                     AS is_professional_host,
        (NULLIF(trim(license), '') IS NOT NULL)             AS has_license,
        TRY_CAST(price_quote_price_per_night AS DECIMAL(12,2)) AS price_quote_per_night,
        _source_sha256,
        _ingested_at
    FROM src
),
ranked AS (
    SELECT *, row_number() OVER (PARTITION BY listing_id, _batch_id ORDER BY _ingested_at) AS rn
    FROM typed
)
SELECT * EXCLUDE (rn) FROM ranked WHERE rn = 1
"""


def build(con: duckdb.DuckDBPyConnection, sql: str) -> tuple:
    return con.sql(f"WITH s AS ({TYPED_SQL}) {sql}").to_arrow_table()


def write_neighbourhood(con: duckdb.DuckDBPyConnection) -> None:
    """The reference dimension: one row per neighbourhood, rebuilt from the whole of silver.

    It is small and derived, so it is replaced each run rather than appended — unlike the
    fact tables, where re-appending a batch would duplicate it.
    """
    try:
        table = DeltaTable(SILVER, storage_options=STORAGE).to_pyarrow_table()
    except Exception:
        return
    con.register("silver_all", table)
    dim = con.sql(
        """
        SELECT neighbourhood,
               any_value(district)                   AS district,
               count(DISTINCT listing_id)            AS distinct_listings,
               count(DISTINCT host_key)              AS distinct_hosts,
               round(avg(latitude), 6)               AS centroid_latitude,
               round(avg(longitude), 6)              AS centroid_longitude
        FROM silver_all
        WHERE neighbourhood IS NOT NULL
        GROUP BY 1
        ORDER BY 1
        """
    ).to_arrow_table()
    con.unregister("silver_all")
    write_deltalake(
        NEIGHBOURHOOD, dim, mode="overwrite", schema_mode="overwrite", storage_options=STORAGE
    )
    print(f"dim_neighbourhood {dim.num_rows} rows")


def table_rows(uri: str) -> int:
    """Row count of a Delta table, or zero when it does not exist yet."""
    try:
        return (
            DeltaTable(uri, storage_options=STORAGE)
            .to_pyarrow_table(columns=["_batch_id"])
            .num_rows
        )
    except Exception:
        return 0


def batch_shas(uri: str) -> dict[str, str]:
    """batch_id -> its source sha256, read from a Delta table. Empty if the table is absent.

    Comparing hashes and not just ids means a source file corrected and re-published under the
    same snapshot date is detected and reprocessed. An id-only check would silently keep the
    stale rows, which is the one failure mode that would make "incremental" a lie.
    """
    try:
        table = DeltaTable(uri, storage_options=STORAGE).to_pyarrow_table(
            columns=["_batch_id", "_source_sha256"]
        )
    except Exception:
        return {}
    pairs = zip(
        table.column("_batch_id").to_pylist(),
        table.column("_source_sha256").to_pylist(),
        strict=False,
    )
    return {batch: sha for batch, sha in pairs}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    rebuild = "--full" in argv

    bronze = DeltaTable(BRONZE, storage_options=STORAGE)
    bronze_table = bronze.to_pyarrow_table()
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")

    # Incremental by default: process batches silver does not hold, and batches whose source hash
    # changed (a corrected file re-published under the same date). New ones are appended; stale
    # ones are deleted first so the append cannot duplicate them.
    done = {} if rebuild else batch_shas(SILVER)
    bronze_shas = batch_shas(BRONZE)
    new_batches = sorted(b for b in bronze_shas if b not in done)
    stale_batches = sorted(b for b, sha in bronze_shas.items() if b in done and done[b] != sha)
    if not rebuild and not new_batches and not stale_batches:
        print(f"silver already covers every bronze batch ({len(done)}); nothing to do")
        write_neighbourhood(con)
        con.close()
        return 0

    if not rebuild:
        wanted = new_batches + stale_batches
        keep = pc.is_in(
            bronze_table.column("_batch_id"),
            value_set=pa.array(wanted, pa.string()),
        )
        bronze_table = bronze_table.filter(keep)
        print(f"incremental run: {len(new_batches)} new batch(es) {', '.join(new_batches) or '-'}")
        if stale_batches:
            joined = ", ".join(stale_batches)
            print(f"  reprocessing {len(stale_batches)} corrected batch(es): {joined}")
    else:
        print("full rebuild: every batch is reprocessed and the tables are replaced")

    con.register("bronze", bronze_table)

    print("validity outcomes:")
    for rule, n in con.sql(
        f"WITH s AS ({TYPED_SQL}) SELECT _rule, count(*) FROM s GROUP BY 1 ORDER BY 1"
    ).fetchall():
        print(f"  {rule or 'valid':28} {n:>7}")

    clean = build(con, "SELECT * EXCLUDE (_rule) FROM s WHERE _rule IS NULL")
    invalid = build(con, "SELECT * FROM s WHERE _rule IS NOT NULL")

    priced = build(
        con,
        "SELECT * EXCLUDE (_rule) FROM s WHERE _rule IS NULL AND price IS NOT NULL",
    )
    unpriced = build(
        con,
        """SELECT listing_id, _batch_id, snapshot_date, room_type, neighbourhood,
                  'price_missing' AS _exclusion_reason
           FROM s WHERE _rule IS NULL AND price IS NULL""",
    )

    print("\npricing coverage:")
    for batch, n, with_price in con.sql(
        f"""WITH s AS ({TYPED_SQL})
            SELECT _batch_id, count(*) AS n, count(price) AS with_price
            FROM s WHERE _rule IS NULL GROUP BY 1 ORDER BY 1"""
    ).fetchall():
        pct = with_price / n * 100 if n else 0
        print(f"  {batch}  {with_price:>6}/{n:<6} have a price ({pct:5.1f}%)")

    # A corrected batch already exists downstream; remove it before appending the new version.
    if stale_batches:
        predicate = "_batch_id IN (" + ", ".join(f"'{b}'" for b in stale_batches) + ")"
        for uri in (SILVER, QUARANTINE, PRICES, PRICES_EXCLUDED):
            with contextlib.suppress(Exception):
                DeltaTable(uri, storage_options=STORAGE).delete(predicate)

    mode = "overwrite" if rebuild else "append"
    schema_mode = "overwrite" if rebuild else "merge"
    for uri, table in (
        (SILVER, clean),
        (QUARANTINE, invalid),
        (PRICES, priced),
        (PRICES_EXCLUDED, unpriced),
    ):
        write_deltalake(uri, table, mode=mode, schema_mode=schema_mode, storage_options=STORAGE)

    write_neighbourhood(con)
    con.close()

    # Totals, not this run. In an incremental run the batch just processed is a fraction of
    # the table, and quoting its rejection rate as the project's rate would be a lie.
    totals = {uri: table_rows(uri) for uri in (SILVER, QUARANTINE, PRICES, PRICES_EXCLUDED)}
    total = totals[SILVER] + totals[QUARANTINE]
    invalid_rate = totals[QUARANTINE] / total * 100 if total else 0.0
    unpriced_rate = totals[PRICES_EXCLUDED] / totals[SILVER] * 100 if totals[SILVER] else 0.0

    print(f"\nthis run        {clean.num_rows} valid, {invalid.num_rows} rejected")
    print(f"silver totals   {totals[SILVER]} rows, {clean.num_columns} columns")
    print(f"quarantine      {totals[QUARANTINE]} rows — validity rejection {invalid_rate:.2f}%")
    print(f"listing_prices  {totals[PRICES]} rows")
    print(
        f"price excluded  {totals[PRICES_EXCLUDED]} rows — "
        f"unusable for pricing {unpriced_rate:.2f}%"
    )

    if invalid_rate > 5:
        print("WARNING: validity rejection above 5% — inspect the rules", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    # delta-rs aborts during interpreter teardown after the work is complete (SIGABRT,
    # exit 134), which makes a successful run look like a failure to any caller. Flush the
    # output and leave before teardown runs.
    os._exit(code)
