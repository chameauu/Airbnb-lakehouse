"""Reviews as a deduplicated table, because the source dumps are cumulative.

Inside Airbnb publishes the whole review history in every quarterly snapshot. Ingesting four
snapshots therefore stores the same review up to four times: 2,078,940 rows, but only 604,786
distinct review ids. Bronze keeps all of them — it must store what the file contains — and this
module does the deduplication that any count needs.

The result is one row per review id, with the snapshots it appeared in. That is more useful than
a plain `DISTINCT`: `first_seen_batch` and `last_seen_batch` show which snapshot introduced the
row and when it stopped being republished, and `occurrences` makes the duplication visible instead
of hiding it.

Run: uv run python -m transform.reviews
"""

from __future__ import annotations

import sys

import duckdb
from deltalake import DeltaTable, write_deltalake

from ingest.storage import STORAGE

BRONZE = "s3://lakehouse/bronze/reviews"
SILVER = "s3://lakehouse/silver/reviews"


def main() -> int:
    bronze = DeltaTable(BRONZE, storage_options=STORAGE).to_pyarrow_table()
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.register("bronze_reviews", bronze)

    total = con.sql("SELECT count(*) FROM bronze_reviews").fetchall()[0][0]
    distinct = con.sql("SELECT count(DISTINCT id) FROM bronze_reviews").fetchall()[0][0]

    table = con.sql(
        """
        SELECT id,
               any_value(listing_id)     AS listing_id,
               any_value(date)           AS review_date,
               any_value(reviewer_id)    AS reviewer_id,
               any_value(reviewer_name)  AS reviewer_name,
               min(_batch_id)            AS first_seen_batch,
               max(_batch_id)            AS last_seen_batch,
               count(*)                  AS occurrences
        FROM bronze_reviews
        GROUP BY id
        """
    ).to_arrow_table()
    con.close()

    write_deltalake(
        SILVER, table, mode="overwrite", schema_mode="overwrite", storage_options=STORAGE
    )

    duplicated = total - distinct
    print(f"bronze rows        {total:,}")
    print(f"distinct reviews   {distinct:,}")
    print(f"duplicated rows    {duplicated:,}  ({duplicated / total * 100:.1f}% of bronze)")
    print(f"silver/reviews     {table.num_rows:,} rows, {table.num_columns} columns")

    if table.num_rows != distinct:
        print("FAIL: deduplication did not produce one row per review id", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    # delta-rs aborts during interpreter teardown after the work is complete (exit 134), which
    # makes a successful run look like a failure to any caller.
    import os

    os._exit(code)
