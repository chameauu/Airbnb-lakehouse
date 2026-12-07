"""Copy the gold and meta tables into one DuckDB file for dashboards.

Dashboard tools such as Apache Superset read DuckDB easily but not Delta on S3. This module
reads each table with delta-rs and writes `serving/lake.duckdb` with:

* one table per Delta table: `gold_<name>` and `meta_<name>`;
* `export_info`: the Delta version each copy comes from, and when it was taken;
* `dash_snapshot_kpis`: a view with the main indicators, one row per snapshot.

The Delta tables stay the source of truth: rerun this after each gold refresh. The file is
written to a temporary name, then renamed, so a dashboard never reads a half-written file.
The erasure register is not exported, because it is personal data. The Superset container
mounts `serving/` read-only (see docker-compose.yml).

Run: uv run python -m analysis.export_duckdb             # writes serving/lake.duckdb
     LAKEHOUSE_DUCKDB=/path/lake.duckdb uv run python -m analysis.export_duckdb
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import duckdb
from deltalake import DeltaTable

from ingest.storage import STORAGE, lake_uri
from transform.gold import QUERIES

TABLES = {f"gold_{name}": f"gold/{name}" for name in QUERIES} | {
    "meta_quality_log": "meta/quality_log",
    "meta_lineage": "meta/lineage",
}

KPI_VIEW = """
CREATE VIEW dash_snapshot_kpis AS
WITH price AS (
    SELECT _batch_id, sum(listings) AS listings, sum(priced) AS priced
    FROM gold_price_by_neighbourhood GROUP BY 1
),
availability AS (
    SELECT _batch_id, sum(never_available) AS never_available, sum(listings) AS listings
    FROM gold_availability_pressure GROUP BY 1
),
license AS (
    SELECT _batch_id, sum(with_license) AS with_license, sum(listings) AS listings
    FROM gold_license_compliance GROUP BY 1
)
SELECT h._batch_id                                              AS snapshot,
       h.snapshot_date,
       h.listings,
       h.hosts,
       h.per_host                                               AS listings_per_host,
       round(100 * h.pro_share, 2)                              AS pro_host_share_pct,
       round(100.0 * p.priced / p.listings, 2)                  AS priced_share_pct,
       round(100.0 * a.never_available / a.listings, 2)         AS never_available_pct,
       round(100.0 * l.with_license / l.listings, 2)            AS license_share_pct
FROM gold_host_concentration h
JOIN price p        USING (_batch_id)
JOIN availability a USING (_batch_id)
JOIN license l      USING (_batch_id)
ORDER BY 1
"""


def main() -> int:
    target = Path(os.environ.get("LAKEHOUSE_DUCKDB", "serving/lake.duckdb")).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.unlink(missing_ok=True)

    con = duckdb.connect(str(tmp))
    con.execute("SET TimeZone = 'UTC'")
    exported_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
    info: list[tuple[str, str, int, int, str]] = []
    for name, path in TABLES.items():
        dt = DeltaTable(lake_uri(path), storage_options=STORAGE)
        arrow = dt.to_pyarrow_table()
        con.register("src", arrow)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM src")
        con.unregister("src")
        info.append((name, path, dt.version(), arrow.num_rows, exported_at))
        print(f"[ok] {name:32} v{dt.version():<4} {arrow.num_rows:>6} rows")

    con.execute(
        """CREATE TABLE export_info (table_name VARCHAR, delta_table VARCHAR,
                                     delta_version BIGINT, rows BIGINT,
                                     exported_at TIMESTAMP)"""
    )
    con.executemany("INSERT INTO export_info VALUES (?, ?, ?, ?, ?)", info)
    con.execute(KPI_VIEW)
    kpis = con.sql("SELECT * FROM dash_snapshot_kpis").fetchall()
    con.close()

    os.replace(tmp, target)
    print(f"\n{target}  ({len(TABLES)} tables, export_info, dash_snapshot_kpis)")
    for row in kpis:
        print("  ", row)
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
