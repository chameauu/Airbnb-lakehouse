"""Governance artefacts, generated from the lake rather than written by hand.

Four outputs, all derived from what actually exists on disk:

* `quality_log` — every validity rule, counted independently, per batch. A rule that fires nowhere
  is shown firing nowhere; that is the finding, not a gap to hide.
* `lineage` — each table's Delta history: version, timestamp, operation, and the parameters and
  metrics the commit recorded.
* `catalog` — table, layer, rows, columns, partition key, current version, location.
* `data_dictionary` — column names and types straight from the schema, plus the grain, the null
  policy and the known gaps that make the numbers readable.

Run: uv run python -m governance.report
"""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pyarrow as pa
from deltalake import DeltaTable

from ingest.storage import STORAGE
from transform.rules import MEANING, RULES

OUT = Path("governance/out")

TABLES: list[tuple[str, str, str]] = [
    # (layer, uri, grain)
    ("bronze", "s3://lakehouse/bronze/listings", "one row per listing per snapshot"),
    (
        "bronze",
        "s3://lakehouse/bronze/reviews",
        "one row per review, per snapshot that re-published it",
    ),
    (
        "silver",
        "s3://lakehouse/silver/listings",
        "one row per listing per snapshot, valid rows only",
    ),
    ("silver", "s3://lakehouse/silver/listings_quarantine", "one rejected listing per snapshot"),
    (
        "silver",
        "s3://lakehouse/silver/listing_prices",
        "one listing per snapshot carrying a parseable price",
    ),
    (
        "silver",
        "s3://lakehouse/silver/listing_prices_excluded",
        "one valid listing per snapshot with no price",
    ),
    ("silver", "s3://lakehouse/silver/dim_neighbourhood", "one row per neighbourhood"),
    (
        "silver",
        "s3://lakehouse/silver/reviews",
        "one row per distinct review id, across all snapshots",
    ),
    ("gold", "s3://lakehouse/gold/price_by_neighbourhood", "one neighbourhood per snapshot"),
    ("gold", "s3://lakehouse/gold/host_concentration", "one row per snapshot"),
    ("gold", "s3://lakehouse/gold/availability_pressure", "one neighbourhood per snapshot"),
    ("gold", "s3://lakehouse/gold/license_compliance", "one neighbourhood per snapshot"),
    ("gold", "s3://lakehouse/gold/review_velocity", "one room type per snapshot"),
]

COLUMN_NOTES: dict[str, str] = {
    "listing_id": "the platform identifier of the listing; stable across snapshots",
    "host_key": "pseudonymous host identifier; the join key for host-level questions",
    "snapshot_date": "the inside Airbnb publication date; never derived from a month string",
    "_batch_id": "the snapshot the row arrived in; the partition key and the incremental key",
    "_source_sha256": "sha256 of the source file; a change in this value marks a corrected batch",
    "price": "asking price per night, parsed from a string with a currency symbol",
    "price_per_person": "price divided by accommodates; null when either side is null or zero",
    "is_professional_host": "true when the host lists ten or more properties in the same snapshot",
    "has_license": "true when a municipal registration number is present",
    "minimum_nights": "minimum bookable stay; blank upstream for 276 rows, which are quarantined",
    "median_price": "median asking price of the priced subset only; null when nothing is priced",
    "priced_share": "the fraction of listings the price statistic was computed over",
}


def table_rows(uri: str) -> int:
    """Row count without reading the data: the per-file `num_records` in the log."""
    actions = DeltaTable(uri, storage_options=STORAGE).get_add_actions(flatten=False)
    table = pa.table(actions)
    return sum(int(value) for value in table.column("num_records").to_pylist())


def write_quality_log(con: duckdb.DuckDBPyConnection) -> int:
    """Count each rule on its own, per batch. Independent counts are the point: a rule that only
    ever fires as part of a chain is still untested."""
    select = ",\n           ".join(
        f"count(*) FILTER (WHERE {predicate}) AS {name}" for name, predicate in RULES
    )
    rows = con.sql(
        f"""
        SELECT _batch_id,
               count(*) AS evaluated,
               {select}
        FROM bronze
        GROUP BY 1 ORDER BY 1
        """
    ).fetchall()
    columns = ["batch_id", "evaluated"] + [name for name, _ in RULES]

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "quality_log.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        writer.writerows(rows)

    lines = [
        "# Quality log",
        "",
        "Each rule is evaluated **independently** against every bronze row, not as a fall-through",
        "chain. Silver reports the first rule a row breaks; this table answers a different question:",
        "does the rule fire at all?",
        "",
        "| Rule | What it protects | " + " | ".join(str(r[0]) for r in rows) + " | total |",
        "|---|---|" + "---|" * (len(rows) + 1),
    ]
    for index, (name, _) in enumerate(RULES, start=2):
        counts = [int(row[index]) for row in rows]
        lines.append(
            f"| `{name}` | {MEANING[name]} | "
            + " | ".join(str(c) for c in counts)
            + f" | {sum(counts)} |"
        )
    totals = [int(r[1]) for r in rows]
    lines += [
        "| **rows evaluated** |  | " + " | ".join(str(t) for t in totals) + f" | {sum(totals)} |",
        "",
        "## Reading this honestly",
        "",
        "One rule carries the whole rejection rate; five fire on nothing. That is a property of",
        "this source: inside Airbnb already normalises identifiers, prices, coordinates and room",
        "types, so those guards are **untested against a violation**, not proven correct. They stay",
        "in place because the pipeline exists to survive a worse batch, and because a guard that",
        "has never fired must never be described as validated.",
        "",
        "The one rule that does fire, `minimum_nights_missing`, is missing data rather than a bad",
        "value: the field is blank, so the listing cannot be booked. It is quarantined because no",
        "minimum stay can be computed, not because the row is dishonest.",
    ]
    (OUT / "quality_log.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(rows)


def write_lineage() -> int:
    blocks = ["# Lineage", "", "Generated from each table's Delta transaction log.", ""]
    for layer, uri, grain in TABLES:
        table = DeltaTable(uri, storage_options=STORAGE)
        blocks.append(f"## `{uri.split('lakehouse/')[1]}`")
        blocks.append("")
        blocks.append(f"- layer: **{layer}**")
        blocks.append(f"- grain: {grain}")
        blocks.append(f"- current version: {table.version()}")
        blocks.append("")
        blocks.append("| version | timestamp (UTC) | operation | parameters | metrics |")
        blocks.append("|---|---|---|---|---|")
        for entry in reversed(list(table.history())):
            stamp = datetime.fromtimestamp(entry["timestamp"] / 1000, UTC).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            params = entry.get("operationParameters") or {}
            metrics = entry.get("operationMetrics") or {}
            keep = {
                key: value
                for key, value in params.items()
                if key in {"mode", "partitionBy", "predicate"}
            }
            short = {
                key: value
                for key, value in metrics.items()
                if key in {"numFiles", "numOutputRows", "numAddedFiles", "numRemovedFiles"}
            }
            blocks.append(
                f"| {entry['version']} | {stamp} | {entry.get('operation', '?')} | "
                f"{keep or '—'} | {short or '—'} |"
            )
        blocks.append("")
    (OUT / "lineage.md").write_text("\n".join(blocks) + "\n", encoding="utf-8")
    return len(TABLES)


def write_catalog() -> None:
    lines = [
        "# Catalog",
        "",
        "| table | layer | rows | columns | partitioned by | version |",
        "|---|---|---|---|---|---|",
    ]
    for layer, uri, _ in TABLES:
        table = DeltaTable(uri, storage_options=STORAGE)
        name = uri.split("lakehouse/")[1]
        fields = len(table.schema().fields)
        partition = ", ".join(table.metadata().partition_columns) or "—"
        lines.append(
            f"| `{name}` | {layer} | {table_rows(uri):,} | {fields} | {partition} | "
            f"{table.version()} |"
        )
    lines += [
        "",
        "## Lineage edges",
        "",
        "```",
        "data/frozen/*.csv.gz ──► bronze/listings  ──► silver/listings ──► silver/listing_prices",
        "                    │                    │                    └─► silver/listing_prices_excluded",
        "                    │                    ├─► silver/listings_quarantine",
        "                    │                    ├─► silver/dim_neighbourhood",
        "                    │                    └─► gold/* (five aggregates)",
        "                    └─► bronze/reviews ──► silver/reviews (deduplicated on id)",
        "                                            (demo 6 optimisation; demo 3 erasure)",
        "```",
    ]
    (OUT / "catalog.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_data_dictionary() -> None:
    lines = [
        "# Data dictionary",
        "",
        "Types come from the schemas; the notes are the parts a schema cannot express.",
        "",
    ]
    for _layer, uri, grain in TABLES:
        table = DeltaTable(uri, storage_options=STORAGE)
        name = uri.split("lakehouse/")[1]
        lines += [f"## `{name}`", "", f"**Grain.** {grain}.", ""]
        lines.append("| column | type | notes |")
        lines.append("|---|---|---|")
        for field in table.schema().fields:
            note = COLUMN_NOTES.get(field.name, "")
            lines.append(f"| `{field.name}` | {field.type} | {note} |")
        lines.append("")

    lines += [
        "## Known gaps",
        "",
        "- **The 2025-12-12 snapshot carries no prices.** Every price statistic is computed over the",
        "  priced subset, and `price_by_neighbourhood` contains 22 rows for that snapshot with",
        "  `priced = 0` and a null median. They are kept, not dropped, because absence is the finding.",
        "- **Bronze is text by design.** Every source column stays VARCHAR so the schema difference",
        "  between snapshots survives; casting happens once, in silver.",
        "- **The 85 → 90 column change is a source-column change.** Silver has 27 columns because it",
        "  projects a subset; the 89 → 94 figures quoted by demo 1 count the four technical columns.",
        "  Both numbers are correct and describe different things.",
        "- **Review dumps are cumulative.** Each snapshot re-publishes the whole review history, so",
        "  bronze holds 2,078,940 rows for 604,786 distinct review ids — 70.9% of the rows are",
        "  repeats. `silver/reviews` deduplicates on `id` and records `first_seen_batch`,",
        "  `last_seen_batch` and `occurrences`. Any count taken over bronze reviews overstates the",
        "  population by 3.4x, and a city- or country-level review metric would inherit that error.",
        "- **Article 17 is demonstrated, not enforced upstream.** Inside Airbnb republishes the person",
        "  each quarter; the ingest guard drops them, but the source cannot be obliged to forget.",
    ]
    (OUT / "data_dictionary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    bronze = DeltaTable("s3://lakehouse/bronze/listings", storage_options=STORAGE)
    con.register("bronze", bronze.to_pyarrow_table())

    batches = write_quality_log(con)
    con.close()
    write_lineage()
    write_catalog()
    write_data_dictionary()

    print(f"quality_log       {batches} batches x {len(RULES)} rules -> {OUT}/quality_log.md")
    print(f"lineage           {len(TABLES)} tables -> {OUT}/lineage.md")
    print(f"catalog           {len(TABLES)} tables -> {OUT}/catalog.md")
    print(f"data_dictionary   {len(TABLES)} tables -> {OUT}/data_dictionary.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
