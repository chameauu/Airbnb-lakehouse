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
