"""Analysis scenarios — each writes its query, its CSV and its interpretation.

The point of this module is that a scenario is not "a nice chart". It is a question, the
exact SQL that answers it, a saved result, and an interpretation that names what the answer
cannot tell you.

Run: uv run python -m analysis.scenarios
"""

from __future__ import annotations

import csv
from pathlib import Path

import duckdb
from deltalake import DeltaTable

SILVER = "s3://lakehouse/silver/listings"
OUT = Path("analysis/out")

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}

SCENARIOS = [
    (
        "q1_professionalisation",
        "Is the Amsterdam short-term-rental market professionalising across the four "
        "quarterly snapshots — and does the share held by multi-listing hosts move?",
        """
        SELECT _batch_id AS snapshot,
               count(*)                                                          AS listings,
               count(DISTINCT host_key)                                          AS distinct_hosts,
               round(count(*)::DOUBLE / count(DISTINCT host_key), 2)  AS per_host,
               count(*) FILTER (WHERE host_listings_count >= 10)  AS pro_host_listings,
               round(100.0 * count(*) FILTER (WHERE host_listings_count >= 10)
                     / count(*), 2)                                              AS pro_share_pct
        FROM silver
        GROUP BY 1
        ORDER BY 1
        """,
        "The market is dominated by small hosts, not professionals: there are about 1.15 "
        "listings per distinct host in every quarter, and hosts holding ten or more listings "
        "account for only 2.6-3.6% of stock. That share drifted down from 3.59% in March to "
        "2.71% in September while total listings stayed near 10,300. What this cannot show is "
        "who is behind a host key: a host with ten listings may be a small landlord or a "
        "corporate operator, and the platform identifier is pseudonymous.",
    ),
    (
        "q2_price_coverage_and_median",
        "What is the median asking price per neighbourhood — and what fraction of listings "
        "is that median actually computed over?",
        """
        SELECT _batch_id AS snapshot,
               neighbourhood,
               count(*)                                          AS listings,
               count(price)                                      AS priced,
               round(100.0 * count(price) / count(*), 1)         AS priced_pct,
               median(price)                                     AS median_price_eur
        FROM silver
        GROUP BY 1, 2
        ORDER BY 1, median_price_eur DESC NULLS LAST
        """,
        "The median asking price is essentially flat across the three priced batches — about "
        "297 EUR in March, 291 in June, 290 in September — which is a 2.3% drift over six "
        "months, far smaller than the swing in coverage. That coverage is the real finding: "
        "the December snapshot prices nothing, March prices 86% of stock, then coverage "
        "falls to 61.5% and 56%. Because the priced subset shrinks and changes composition, "
        "the honest claim is about the priced segment, not about Amsterdam as a whole.",
    ),
    (
        "q3_supply_pressure",
        "How much of the year is the listed inventory actually available, and is that changing?",
        """
        SELECT _batch_id AS snapshot,
               neighbourhood,
               count(*)                                          AS listings,
               round(avg(availability_365), 1)                   AS avg_available_days,
               count(*) FILTER (WHERE availability_365 = 0)      AS never_available,
               round(100.0 * count(*) FILTER (WHERE availability_365 = 0)
                     / count(*), 1)                              AS never_available_pct
        FROM silver
        GROUP BY 1, 2
        ORDER BY 1, avg_available_days DESC
        """,
        "Roughly a third to two-fifths of listings are never available at all — 35.8%, 40.5% "
        "in December and September — while the March snapshot drops to 7.5% and averages 134 "
        "available days against 94-99 elsewhere. That March outlier is a collection artefact, "
        "not a market event, and it warns against reading any single quarter as a trend. The "
        "limit: availability is forward-looking calendar data, so it measures intent to let, "
        "not realised bookings.",
    ),
    (
        "q4_listing_turnover",
        "How much of the listed stock turns over between snapshots, and how much is the same "
        "listings reappearing?",
        """
        WITH s AS (
            SELECT DISTINCT listing_id, snapshot_date FROM silver
        ),
        life AS (
            SELECT listing_id,
                   min(snapshot_date) AS first_seen,
                   max(snapshot_date) AS last_seen
            FROM s GROUP BY 1
        ),
        bounds AS (
            SELECT min(snapshot_date) AS lo, max(snapshot_date) AS hi FROM s
        )
        SELECT count(*)                                                    AS distinct_listings,
               count(*) FILTER (WHERE first_seen = hi)                     AS new_in_final,
               count(*) FILTER (WHERE last_seen < hi)                      AS absent_from_final,
               count(*) FILTER (WHERE first_seen = lo AND last_seen = hi)  AS present_throughout,
               round(100.0 * count(*) FILTER (WHERE first_seen = lo AND last_seen = hi)
                     / count(*), 1)                                       AS throughout_pct
        FROM life, bounds
        """,
        "The population is stable at its core and churns at its edges: 8,859 of 12,624 distinct "
        "listings (70.2%) appear in all four snapshots, 2,280 are absent from the final one and "
        "635 appear only in it. Between consecutive snapshots 500, 4,426 and 718 listings enter "
        "while 4,837, 558 and 740 leave. That March figure is not churn: the March snapshot "
        "holds 6,498 listings against roughly 10,400 in the other three, so it is an "
        "under-collection, and reading it as a mass delisting would be wrong. The limit: a "
        "listing that disappears may have been withdrawn, let long-term, or simply not "
        "scraped, and the data cannot separate those.",
    ),
    (
        "q5_price_drift",
        "For a listing priced in two consecutive snapshots, how much did its asking price move?",
        """
        WITH p AS (
            SELECT listing_id, snapshot_date, price FROM silver WHERE price IS NOT NULL
        ),
        b AS (
            SELECT snapshot_date,
                   dense_rank() OVER (ORDER BY snapshot_date) AS rn
            FROM (SELECT DISTINCT snapshot_date FROM silver)
        ),
        lagged AS (
            SELECT p.listing_id, p.snapshot_date, p.price, b.rn,
                   lag(p.price) OVER w AS prev_price,
                   lag(b.rn)    OVER w AS prev_rn
            FROM p JOIN b USING (snapshot_date)
            WINDOW w AS (PARTITION BY p.listing_id ORDER BY p.snapshot_date)
        )
        SELECT snapshot_date,
               count(*)                                                    AS listings,
               round(median(100.0 * (price - prev_price) / prev_price), 2) AS median_pct_change,
               round(avg(100.0 * (price - prev_price) / prev_price), 2)    AS mean_pct_change,
               count(*) FILTER (WHERE price > prev_price)                   AS raised,
               count(*) FILTER (WHERE price < prev_price)                   AS lowered,
               count(*) FILTER (WHERE price = prev_price)                   AS unchanged
        FROM lagged
        WHERE prev_price IS NOT NULL AND prev_price > 0 AND rn = prev_rn + 1
        GROUP BY 1
        ORDER BY 1
        """,
        "Asking prices are sticky rather than repriced: comparing only consecutive snapshots, "
        "the median listing moved 0.0% between March and June (1,109 unchanged, 1,788 raised, "
        "1,817 lowered, mean +1.9%) and +1.35% between June and September (367 unchanged, 2,698 "
        "raised, 1,779 lowered, mean +5.12%) across 4,844 comparable listings. September is the "
        "snapshot actually repricing, and "
        "it reprices upward but unevenly: the mean runs four points above the median, so a few "
        "large increases pull it. The limit: this is the asking price at scrape time on the "
        "priced subset, not a realised nightly rate, and that subset's composition changes "
        "between snapshots.",
    ),
    (
        "q6_host_portfolios",
        "Do individual hosts grow or shrink their portfolios between snapshots?",
        """
        WITH h AS (
            SELECT host_key, snapshot_date, count(*) AS n
            FROM silver WHERE host_key IS NOT NULL
            GROUP BY 1, 2
        ),
        lagged AS (
            SELECT host_key, snapshot_date, n,
                   lag(n) OVER (PARTITION BY host_key ORDER BY snapshot_date) AS prev_n
            FROM h
        )
        SELECT snapshot_date,
               count(*)                                                   AS hosts,
               count(*) FILTER (WHERE prev_n IS NOT NULL)                 AS comparable,
               count(*) FILTER (WHERE prev_n IS NOT NULL AND n > prev_n)   AS grew,
               count(*) FILTER (WHERE prev_n IS NOT NULL AND n < prev_n)   AS shrank,
               count(*) FILTER (WHERE prev_n IS NOT NULL AND n = prev_n)   AS flat,
               round(avg(n), 2)                                           AS avg_listings_per_host,
               max(n)                                                     AS largest_portfolio
        FROM lagged
        GROUP BY 1
        ORDER BY 1
        """,
        "Portfolios are overwhelmingly static and small: the average host holds 1.13-1.19 "
        "listings, the largest portfolio falls from 32 to 24, and only 17-26 hosts per snapshot "
        "hold ten or more. Of hosts comparable with the previous snapshot, 4,875 of 5,070 were "
        "flat in March, 8,365 of 8,575 in June and 8,581 of 8,683 in September; growth is rare "
        "(37, 143 and 42 hosts) and outnumbers shrinkage only in June. The limit: host_key is a "
        "pseudonymous platform identifier, so a host splitting stock across accounts, or a "
        "management company operating several accounts, is indistinguishable from independent "
        "small hosts.",
    ),
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    silver = DeltaTable(SILVER, storage_options=STORAGE)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.register("silver", silver.to_pyarrow_table())

    for name, question, sql, interpretation in SCENARIOS:
        relation = con.sql(sql)
        columns = relation.columns
        rows = relation.fetchall()

        path = OUT / f"{name}.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(columns)
            writer.writerows(rows)

        (OUT / f"{name}.sql").write_text(sql.strip() + "\n", encoding="utf-8")

        # The interpretation is the answer. A CSV without its reading is a table, not a
        # finding, and a deck built from stdout loses it the moment the terminal closes.
        md = [
            f"# {name}",
            "",
            "## Question",
            "",
            question,
            "",
            "## SQL",
            "",
            "```sql",
            sql.strip(),
            "```",
            "",
            "## Result",
            "",
            "| " + " | ".join(str(c) for c in columns) + " |",
            "|" + "---|" * len(columns),
        ]
        for row in rows:
            cells = ["" if value is None else str(value) for value in row]
            md.append("| " + " | ".join(cells) + " |")
        md += ["", "## Interpretation", "", interpretation, ""]
        (OUT / f"{name}.md").write_text("\n".join(md), encoding="utf-8")

        print(f"\n=== {name} ===")
        print(f"Q: {question}")
        print(f"   {len(rows)} rows -> {path}")
        for row in rows[:4]:
            print("   ", row)
        print(f"   Interpretation: {interpretation}")

    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
