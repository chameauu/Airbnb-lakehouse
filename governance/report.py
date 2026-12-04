"""Governance reports, generated from the lake.

Four outputs:

* `quality_log`: how many rows break each rule, per batch;
* `lineage`: each table's Delta history (version, time, operation, parameters, metrics);
* `catalog`: each table's layer, rows, columns, partition key, version and location;
* `data_dictionary`: column names and types from the schema, with notes on grain and nulls.

The quality log and the lineage are also saved as Delta tables, `meta/quality_log` and
`meta/lineage`, so they can be queried like any other table.

Run: uv run python -m governance.report
"""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pyarrow as pa
from deltalake import DeltaTable, write_deltalake

from ingest.erasure import register_uri
from ingest.storage import STORAGE, lake_uri
from transform.rules import MEANING, RULES

OUT = Path("governance/out")
META_QUALITY = lake_uri("meta/quality_log")
META_LINEAGE = lake_uri("meta/lineage")
MANIFEST = Path("data/manifest.csv")

# Which table each table is built from. A bronze table is built from frozen files, recorded per
# batch from the manifest rather than as a table edge.
SOURCES: dict[str, str] = {
    "silver/listings": "bronze/listings",
    "silver/listings_quarantine": "bronze/listings",
    "silver/listing_prices": "bronze/listings",
    "silver/listing_prices_excluded": "bronze/listings",
    "silver/dim_neighbourhood": "silver/listings",
    "silver/reviews": "bronze/reviews",
    "gold/price_by_neighbourhood": "silver/listings",
    "gold/host_concentration": "silver/listings",
    "gold/availability_pressure": "silver/listings",
    "gold/license_compliance": "silver/listings",
    "gold/review_velocity": "silver/listings",
}
RAW_FILES = {"bronze/listings": "listings.csv.gz", "bronze/reviews": "reviews.csv.gz"}
# Operations that read a source. DELETE, VACUUM, OPTIMIZE and constraint changes rewrite or
# remove files of the table itself and have no upstream.
READS_SOURCE = {"WRITE", "MERGE", "CREATE TABLE", "CREATE OR REPLACE TABLE", "UPDATE"}

TABLES: list[tuple[str, str, str]] = [
    # (layer, uri, grain)
    ("bronze", lake_uri("bronze/listings"), "one row per listing per snapshot"),
    (
        "bronze",
        lake_uri("bronze/reviews"),
        "one row per review, per snapshot that re-published it",
    ),
    (
        "silver",
        lake_uri("silver/listings"),
        "one row per listing per snapshot, valid rows only",
    ),
    ("silver", lake_uri("silver/listings_quarantine"), "one rejected listing per snapshot"),
    (
        "silver",
        lake_uri("silver/listing_prices"),
        "one listing per snapshot carrying a parseable price",
    ),
    (
        "silver",
        lake_uri("silver/listing_prices_excluded"),
        "one valid listing per snapshot with no price",
    ),
    ("silver", lake_uri("silver/dim_neighbourhood"), "one row per neighbourhood"),
    (
        "silver",
        lake_uri("silver/reviews"),
        "one row per distinct review id, across all snapshots",
    ),
    ("gold", lake_uri("gold/price_by_neighbourhood"), "one neighbourhood per snapshot"),
    ("gold", lake_uri("gold/host_concentration"), "one row per snapshot"),
    ("gold", lake_uri("gold/availability_pressure"), "one neighbourhood per snapshot"),
    ("gold", lake_uri("gold/license_compliance"), "one neighbourhood per snapshot"),
    ("gold", lake_uri("gold/review_velocity"), "one room type per snapshot"),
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
    """Row count read from the Delta log, without reading the data."""
    actions = DeltaTable(uri, storage_options=STORAGE).get_add_actions(flatten=False)
    table = pa.table(actions)
    return sum(int(value) for value in table.column("num_records").to_pylist())


def write_quality_log(con: duckdb.DuckDBPyConnection) -> int:
    """Count each rule on its own, per batch.

    Rules are counted separately so that each one is tested, not only the first one a row breaks.
    """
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


def table_path(uri: str) -> str:
    return uri.split(f"{lake_uri('')}")[-1].lstrip("/")


def commit_times(uri: str) -> list[tuple[int, int, dict]]:
    """(version, timestamp ms, entry) for every commit, oldest first."""
    entries = DeltaTable(uri, storage_options=STORAGE).history()
    return sorted(((e["version"], e["timestamp"], e) for e in entries), key=lambda t: t[0])


def rows_written(metrics: dict) -> int | None:
    for key in ("numOutputRows", "num_output_rows", "num_added_rows", "numAddedRows"):
        if key in metrics:
            return int(metrics[key])
    return None


def write_meta_quality(con: duckdb.DuckDBPyConnection) -> int:
    """Write meta/quality_log: one row per (batch, rule).

    `violations` counts the rule on its own in bronze. `quarantined` counts the rows silver
    quarantined under that rule (the first rule a row breaks). Both are kept because they
    answer different questions.
    """
    union = " UNION ALL ".join(
        f"SELECT _batch_id AS batch_id, '{name}' AS rule, count(*) AS evaluated, "
        f"count(*) FILTER (WHERE {predicate}) AS violations FROM bronze GROUP BY 1"
        for name, predicate in RULES
    )
    con.register(
        "quarantine",
        DeltaTable(
            lake_uri("silver/listings_quarantine"), storage_options=STORAGE
        ).to_pyarrow_table(columns=["_batch_id", "_rule"]),
    )
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
    table = con.sql(
        f"""
        WITH v AS ({union}),
        q AS (SELECT _batch_id AS batch_id, _rule AS rule, count(*) AS quarantined
              FROM quarantine GROUP BY 1, 2)
        SELECT v.batch_id, v.rule, v.evaluated::BIGINT AS evaluated,
               v.violations::BIGINT AS violations,
               round(100.0 * v.violations / v.evaluated, 4) AS violation_pct,
               coalesce(q.quarantined, 0)::BIGINT AS quarantined,
               TIMESTAMP '{generated}' AS generated_at
        FROM v LEFT JOIN q ON q.batch_id = v.batch_id AND q.rule = v.rule
        ORDER BY 1, 2
        """
    ).to_arrow_table()
    write_deltalake(
        META_QUALITY, table, mode="overwrite", schema_mode="overwrite", storage_options=STORAGE
    )
    return table.num_rows


def write_meta_lineage() -> int:
    """Write meta/lineage: one row per commit of every table, with its source.

    Delta does not record which source version a write read, so `source_version` is the
    latest source version committed before the write; `source_version_method` says so.
    Bronze commits list the source files of the batch, with their sha256 from the manifest.
    """
    manifest = {}
    with MANIFEST.open(newline="") as fh:
        for r in csv.DictReader(fh):
            manifest[(r["snapshot"], r["file"])] = r["sha256"]

    rows: list[dict] = []
    for layer, uri, _ in TABLES:
        name = table_path(uri)
        source = SOURCES.get(name)
        source_commits = commit_times(lake_uri(source)) if source else []
        previous: set[str] = set()
        for version, stamp, entry in commit_times(uri):
            operation = entry.get("operation", "?")
            params = entry.get("operationParameters") or {}
            base = {
                "target_table": name,
                "target_layer": layer,
                "target_version": version,
                "committed_at": datetime.fromtimestamp(stamp / 1000, UTC).replace(tzinfo=None),
                "operation": operation,
                "predicate": params.get("predicate"),
                "rows_written": rows_written(entry.get("operationMetrics") or {}),
                "source_table": None,
                "source_version": None,
                "source_detail": None,
                "source_version_method": None,
            }
            if name in RAW_FILES:
                batches = set(
                    DeltaTable(uri, version=version, storage_options=STORAGE)
                    .to_pyarrow_table(columns=["_batch_id"])
                    .column("_batch_id")
                    .unique()
                    .to_pylist()
                )
                for batch in sorted(batches - previous):
                    sha = manifest.get((batch, RAW_FILES[name]))
                    rows.append(
                        base
                        | {
                            "source_table": f"frozen/{batch}/{RAW_FILES[name]}",
                            "source_detail": f"sha256 {sha}" if sha else "not in manifest",
                            "source_version_method": "file first visible in this version",
                        }
                    )
                if not batches - previous:
                    rows.append(base)
                previous = batches
                continue
            if source and operation in READS_SOURCE:
                upstream = [v for v, t, _ in source_commits if t <= stamp]
                base |= {
                    "source_table": source,
                    "source_version": upstream[-1] if upstream else None,
                    "source_version_method": "latest source commit at or before this commit",
                }
            rows.append(base)

    schema = pa.schema(
        [
            ("target_table", pa.string()),
            ("target_layer", pa.string()),
            ("target_version", pa.int64()),
            ("committed_at", pa.timestamp("us")),
            ("operation", pa.string()),
            ("predicate", pa.string()),
            ("rows_written", pa.int64()),
            ("source_table", pa.string()),
            ("source_version", pa.int64()),
            ("source_detail", pa.string()),
            ("source_version_method", pa.string()),
        ]
    )
    table = pa.Table.from_pylist(rows, schema=schema)
    write_deltalake(
        META_LINEAGE, table, mode="overwrite", schema_mode="overwrite", storage_options=STORAGE
    )
    return table.num_rows


def meta_tables() -> list[tuple[str, str, str]]:
    """The metadata tables for the catalog and dictionary; the register only if it exists."""
    tables = [
        ("meta", META_QUALITY, "one row per snapshot per validity rule"),
        ("meta", META_LINEAGE, "one row per commit of every table, with its source"),
    ]
    try:
        DeltaTable(register_uri(), storage_options=STORAGE)
        tables.append(("meta", register_uri(), "one row per erasure request"))
    except Exception:
        pass
    return tables


def write_lineage() -> int:
    blocks = ["# Lineage", "", "Generated from each table's Delta transaction log.", ""]
    for layer, uri, grain in TABLES:
        table = DeltaTable(uri, storage_options=STORAGE)
        blocks.append(f"## `{table_path(uri)}`")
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
    (OUT / "lineage.md").write_text("\n".join(blocks).rstrip("\n") + "\n", encoding="utf-8")
    return len(TABLES)


def write_catalog() -> None:
    lines = [
        "# Catalog",
        "",
        "| table | layer | rows | columns | partitioned by | version |",
        "|---|---|---|---|---|---|",
    ]
    for layer, uri, _ in TABLES + meta_tables():
        table = DeltaTable(uri, storage_options=STORAGE)
        name = table_path(uri)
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
    for _layer, uri, grain in TABLES + meta_tables():
        table = DeltaTable(uri, storage_options=STORAGE)
        name = table_path(uri)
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
    bronze = DeltaTable(lake_uri("bronze/listings"), storage_options=STORAGE)
    con.register("bronze", bronze.to_pyarrow_table())

    batches = write_quality_log(con)
    quality_rows = write_meta_quality(con)
    con.close()
    lineage_rows = write_meta_lineage()
    write_lineage()
    write_catalog()
    write_data_dictionary()

    print(f"quality_log       {batches} batches x {len(RULES)} rules -> {OUT}/quality_log.md")
    print(f"meta/quality_log  {quality_rows} rows -> {META_QUALITY}")
    print(f"meta/lineage      {lineage_rows} rows -> {META_LINEAGE}")
    print(f"lineage           {len(TABLES)} tables -> {OUT}/lineage.md")
    print(f"catalog           {len(TABLES) + len(meta_tables())} tables -> {OUT}/catalog.md")
    print(f"data_dictionary   {len(TABLES)} tables -> {OUT}/data_dictionary.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
