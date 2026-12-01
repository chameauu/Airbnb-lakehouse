"""Gold — business aggregates, one table per question.

Every table that touches price carries the coverage columns (`listings`, `priced`,
`priced_share`) so a reader can never mistake "median price of the priced half" for
"median price of Amsterdam".

Run: uv run python -m transform.gold
"""

from __future__ import annotations

import duckdb
from deltalake import DeltaTable, write_deltalake

SILVER = "s3://lakehouse/silver/listings"
GOLD = "s3://lakehouse/gold"

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}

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


def main() -> int:
    silver = DeltaTable(SILVER, storage_options=STORAGE)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.register("silver", silver.to_pyarrow_table())

    for name, sql in QUERIES.items():
        table = con.sql(sql).to_arrow_table()
        write_deltalake(
            f"{GOLD}/{name}",
            table,
            mode="overwrite",
            schema_mode="overwrite",
            storage_options=STORAGE,
        )
        print(f"[ok] {name:26} {table.num_rows:>5} rows, {table.num_columns} columns")

    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
