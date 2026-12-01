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

import sys

import duckdb
from deltalake import DeltaTable, write_deltalake

BRONZE = "s3://lakehouse/bronze/listings"
SILVER = "s3://lakehouse/silver/listings"
QUARANTINE = "s3://lakehouse/silver/listings_quarantine"
PRICES = "s3://lakehouse/silver/listing_prices"
PRICES_EXCLUDED = "s3://lakehouse/silver/listing_prices_excluded"

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}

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


def main() -> int:
    bronze = DeltaTable(BRONZE, storage_options=STORAGE)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.register("bronze", bronze.to_pyarrow_table())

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
    con.close()

    for uri, table in (
        (SILVER, clean),
        (QUARANTINE, invalid),
        (PRICES, priced),
        (PRICES_EXCLUDED, unpriced),
    ):
        write_deltalake(
            uri, table, mode="overwrite", schema_mode="overwrite", storage_options=STORAGE
        )

    total = clean.num_rows + invalid.num_rows
    invalid_rate = invalid.num_rows / total * 100 if total else 0.0
    unpriced_rate = unpriced.num_rows / clean.num_rows * 100 if clean.num_rows else 0.0

    print(f"\nsilver          {clean.num_rows} rows, {clean.num_columns} columns")
    print(f"quarantine      {invalid.num_rows} rows — validity rejection {invalid_rate:.2f}%")
    print(f"listing_prices  {priced.num_rows} rows")
    print(f"price excluded    {unpriced.num_rows} rows — unusable for pricing {unpriced_rate:.2f}%")

    if invalid_rate > 5:
        print("WARNING: validity rejection above 5% — inspect the rules", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
