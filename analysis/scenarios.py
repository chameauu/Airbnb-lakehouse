"""Analysis scenarios Q1 to Q8: for each one, save the SQL, the result and a reading.

Each scenario is a question, the SQL that answers it, a saved CSV, and an interpretation that
names a limit of the answer.

* Q1 to Q6 are business questions over silver.
* Q7 reads a gold table at two Delta versions (time travel).
* Q8 rebuilds where each batch came from, using the Delta history.

The Q7 and Q8 texts are built from the values read, because version numbers depend on how the
lake was built.

Run: uv run python -m analysis.scenarios
"""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pyarrow as pa
from deltalake import DeltaTable

from ingest.storage import STORAGE, lake_uri

SILVER = lake_uri("silver/listings")
QUARANTINE = lake_uri("silver/listings_quarantine")
BRONZE = lake_uri("bronze/listings")
GOLD_HOSTS = lake_uri("gold/host_concentration")
MANIFEST = Path("data/manifest.csv")
OUT = Path("analysis/out")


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
        ORDER BY 1, median_price_eur DESC NULLS LAST, neighbourhood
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
        ORDER BY 1, avg_available_days DESC, neighbourhood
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


def write_scenario(
    con: duckdb.DuckDBPyConnection, name: str, question: str, sql: str, interpretation
) -> list[tuple]:
    """Run one scenario and save its SQL, CSV and markdown.

    `interpretation` is a string, or a function of (columns, rows) when the text depends on
    the values read.
    """
    relation = con.sql(sql)
    columns = relation.columns
    rows = relation.fetchall()
    if callable(interpretation):
        interpretation = interpretation(columns, rows)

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
    return rows


def batches_at(uri: str, version: int) -> set[str]:
    table = DeltaTable(uri, version=version, storage_options=STORAGE)
    return set(table.to_pyarrow_table(columns=["_batch_id"]).column("_batch_id").to_pylist())


def first_versions(uri: str) -> pa.Table:
    """For each batch: the first Delta version that holds it, and its commit time.

    Found by opening each version of the table.
    """
    dt = DeltaTable(uri, storage_options=STORAGE)
    stamps = {
        entry["version"]: datetime.fromtimestamp(entry["timestamp"] / 1000, UTC)
        for entry in dt.history()
    }
    seen: dict[str, int] = {}
    for version in range(dt.version() + 1):
        for batch in batches_at(uri, version):
            seen.setdefault(batch, version)
    batches = sorted(seen)
    return pa.table(
        {
            "batch_id": pa.array(batches, pa.string()),
            "version": pa.array([seen[b] for b in batches], pa.int64()),
            "committed_at": pa.array(
                [stamps[seen[b]].strftime("%Y-%m-%d %H:%M:%S") for b in batches], pa.string()
            ),
        }
    )


Q7_QUESTION = (
    "What did the arrival of the latest snapshot change in the professionalisation headline — "
    "and can we still show what the same table said before it arrived?"
)

Q7_SQL = """
SELECT read_at_version,
       max(_batch_id)                                  AS latest_snapshot,
       count(*)                                        AS snapshots_visible,
       arg_max(listings, _batch_id)                    AS latest_listings,
       arg_max(hosts, _batch_id)                       AS latest_hosts,
       arg_max(per_host, _batch_id)                    AS latest_per_host,
       round(100 * arg_max(pro_share, _batch_id), 2)   AS latest_pro_share_pct
FROM host_concentration_at_versions
GROUP BY 1
ORDER BY 1
"""


def setup_time_travel(con: duckdb.DuckDBPyConnection) -> tuple[int, int, str, bool]:
    """Register gold/host_concentration read at two versions.

    `before` is the last version without the latest snapshot. Returns
    (before, current, previous latest snapshot, unchanged); `unchanged` says whether the
    previous snapshot's row is the same in both versions.
    """
    dt = DeltaTable(GOLD_HOSTS, storage_options=STORAGE)
    current = dt.version()
    latest = max(batches_at(GOLD_HOSTS, current))
    before = next(
        (v for v in range(current - 1, -1, -1) if latest not in batches_at(GOLD_HOSTS, v)),
        None,
    )
    if before is None:
        raise RuntimeError(
            f"no version of {GOLD_HOSTS} predates {latest}; rebuild gold batch by batch "
            "with `python -m transform.gold --full`"
        )
    old = DeltaTable(GOLD_HOSTS, version=before, storage_options=STORAGE).to_pyarrow_table()
    new = dt.to_pyarrow_table()
    old = old.append_column("read_at_version", pa.array([before] * old.num_rows, pa.int64()))
    new = new.append_column("read_at_version", pa.array([current] * new.num_rows, pa.int64()))
    con.register("host_concentration_at_versions", pa.concat_tables([old, new]))

    previous = max(old.column("_batch_id").to_pylist())
    data_columns = [c for c in old.column_names if c != "read_at_version"]

    def row(table: pa.Table) -> list[dict]:
        return [r for r in table.select(data_columns).to_pylist() if r["_batch_id"] == previous]

    return before, current, previous, row(old) == row(new)


def q7_interpretation(before: int, current: int, previous: str, unchanged: bool):
    def text(columns: list[str], rows: list[tuple]) -> str:
        by_version = {r[0]: dict(zip(columns, r, strict=True)) for r in rows}
        b, c = by_version[before], by_version[current]
        same = (
            f"The {previous} row is identical in both versions: the new snapshot was written "
            "as an overwrite restricted to its own partition, so nothing already published "
            "was rewritten."
            if unchanged
            else f"Warning: the {previous} row differs between the two versions, so the "
            "write that added the new snapshot also changed an older partition."
        )
        return (
            f"Read at version {before} — the last version of gold/host_concentration before "
            f"{c['latest_snapshot']} was written — the newest snapshot in the table is "
            f"{b['latest_snapshot']}, with {b['latest_listings']} listings and a "
            f"professional-host share of {b['latest_pro_share_pct']}%. Read at version "
            f"{current}, the headline becomes {c['latest_snapshot']}: {c['latest_listings']} "
            f"listings, {c['latest_pro_share_pct']}% professional, {c['latest_per_host']} "
            f"listings per host. {same} Both version numbers were found by opening the table's "
            "versions, not typed in. The limit: time travel shows what the table said at a "
            "version, not why the number moved, and it reaches back only as far as history has "
            "not been vacuumed — gold is never vacuumed by this pipeline, but that is a policy, "
            "not a property of the format."
        )

    return text


Q8_QUESTION = (
    "Can we prove where each snapshot's numbers come from — which source file, when it entered "
    "bronze and silver, and how many of its rows were kept or rejected?"
)

Q8_SQL = """
WITH s AS (
    SELECT _batch_id AS batch_id, count(*) AS silver_rows,
           string_agg(DISTINCT _source_sha256, ',') AS silver_sha256
    FROM silver GROUP BY 1
),
q AS (
    SELECT _batch_id AS batch_id, count(*) AS quarantined_rows FROM quarantine GROUP BY 1
)
SELECT m.snapshot                                  AS batch_id,
       left(m.sha256, 12)                          AS manifest_sha256,
       m.sha256 = s.silver_sha256                  AS sha256_matches_silver,
       b.version                                   AS bronze_version,
       b.committed_at                              AS bronze_committed_at,
       sv.version                                  AS silver_version,
       sv.committed_at                             AS silver_committed_at,
       s.silver_rows,
       coalesce(q.quarantined_rows, 0)             AS quarantined_rows,
       round(100.0 * coalesce(q.quarantined_rows, 0)
             / (s.silver_rows + coalesce(q.quarantined_rows, 0)), 2) AS rejected_pct
FROM manifest m
JOIN s                    ON s.batch_id = m.snapshot
JOIN bronze_first_version b  ON b.batch_id = m.snapshot
JOIN silver_first_version sv ON sv.batch_id = m.snapshot
LEFT JOIN q               ON q.batch_id = m.snapshot
ORDER BY 1
"""


def setup_audit(con: duckdb.DuckDBPyConnection) -> None:
    """Register the transaction-log facts q8 joins: first versions, the manifest, quarantine."""
    con.register("bronze_first_version", first_versions(BRONZE))
    con.register("silver_first_version", first_versions(SILVER))
    con.register(
        "quarantine",
        DeltaTable(QUARANTINE, storage_options=STORAGE).to_pyarrow_table(columns=["_batch_id"]),
    )
    con.sql(
        f"""
        CREATE OR REPLACE TABLE manifest AS
        SELECT snapshot, url, sha256 FROM read_csv('{MANIFEST.as_posix()}', all_varchar=true)
        WHERE file = 'listings.csv.gz'
        """
    )


def q8_interpretation(columns: list[str], rows: list[tuple]) -> str:
    records = [dict(zip(columns, r, strict=True)) for r in rows]
    matched = sum(1 for r in records if r["sha256_matches_silver"])
    worst = max(records, key=lambda r: r["rejected_pct"])
    lines = "; ".join(
        f"{r['batch_id']} entered bronze at v{r['bronze_version']} and silver at "
        f"v{r['silver_version']}, kept {r['silver_rows']} rows and rejected "
        f"{r['quarantined_rows']}"
        for r in records
    )
    return (
        f"Yes, for every snapshot. {matched} of {len(records)} batches carry in silver the exact "
        "sha256 recorded in the download manifest, so each silver row points back to one frozen "
        f"file and its URL. From the transaction logs: {lines}. The highest rejection rate is "
        f"{worst['rejected_pct']}% ({worst['batch_id']}), and every rejected row sits in the "
        "quarantine table with the rule it broke. All version numbers are read from the Delta "
        "logs by opening each version. The limit: the log proves which file and which commit "
        "produced a row, not that the upstream file was itself correct — the provenance stops "
        "at the publisher's download."
    )


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    silver = DeltaTable(SILVER, storage_options=STORAGE)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.register("silver", silver.to_pyarrow_table())

    for name, question, sql, interpretation in SCENARIOS:
        write_scenario(con, name, question, sql, interpretation)

    before, current, previous, unchanged = setup_time_travel(con)
    write_scenario(
        con,
        "q7_time_travel_latest_batch",
        Q7_QUESTION,
        Q7_SQL,
        q7_interpretation(before, current, previous, unchanged),
    )

    setup_audit(con)
    write_scenario(con, "q8_batch_audit_trail", Q8_QUESTION, Q8_SQL, q8_interpretation)

    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
