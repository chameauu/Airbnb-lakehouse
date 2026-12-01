"""Demo 1 — schema evolution between two bronze batches.

Shows the five columns that appeared when the 2026-03 release landed, using the table's own
version history rather than a written claim, and then answers the question the assignment
actually asks: why NULL and not 0 for the earlier batch.

Writes assets/demo1/{before,after}.txt.

Run: uv run python -m demos.demo1_schema_evolution
"""

from __future__ import annotations

from pathlib import Path

import duckdb
from deltalake import DeltaTable

URI = "s3://lakehouse/bronze/listings"
OUT = Path("assets/demo1")

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}

NEW_COLUMNS = [
    "price_quote_checkin_date",
    "price_quote_checkout_date",
    "price_quote_total_price",
    "price_quote_price_per_night",
    "price_quote_raw",
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    dt = DeltaTable(URI, storage_options=STORAGE)

    history = list(dt.history())
    first_version = min(h["version"] for h in history)

    before_dt = DeltaTable(URI, storage_options=STORAGE, version=first_version)
    after_dt = DeltaTable(URI, storage_options=STORAGE, version=dt.version())

    before_cols = [f.name for f in before_dt.schema().fields]
    after_cols = [f.name for f in after_dt.schema().fields]
    added = [c for c in after_cols if c not in before_cols]

    before_lines = [
        f"BEFORE — bronze/listings at version {first_version}",
        "",
        f"operation : {history[-1]['operation']}",
        f"columns   : {len(before_cols)}",
        "",
        "column list:",
        *["  " + c for c in before_cols],
    ]
    (OUT / "before.txt").write_text("\n".join(before_lines) + "\n", encoding="utf-8")

    # The NULL-vs-0 evidence, measured per batch.
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.register("t", after_dt.to_pyarrow_table())
    rows = con.sql(
        """
        SELECT _batch_id,
               count(*)                                            AS rows,
               count(price_quote_price_per_night)                  AS filled,
               count(*) - count(price_quote_price_per_night)       AS nulls,
               count(*) FILTER (WHERE price_quote_price_per_night = 0) AS literal_zeros
        FROM t
        GROUP BY 1 ORDER BY 1
        """
    ).fetchall()
    con.close()

    after_lines = [
        f"AFTER — bronze/listings at version {dt.version()}",
        "",
        f"columns   : {len(after_cols)}",
        f"added     : {len(added)}",
        "",
        "columns that appeared:",
        *["  + " + c for c in added],
        "",
        "Why NULL and not 0 for the earlier batches:",
        "  price_quote_price_per_night did not exist before 2026-03. A NULL means",
        "  'this measurement was not collected'. A 0 would mean 'the measured price",
        "  was zero euros', which is a different and false claim. avg() ignores NULL",
        "  and would happily include a 0, dragging every mean down.",
        "",
        "measured per batch:",
        "  batch        rows   filled    nulls   literal zeros",
    ]
    for batch, n, filled, nulls, zeros in rows:
        after_lines.append(f"  {batch}  {n:>6}   {filled:>6}   {nulls:>6}   {zeros:>6}")

    after_lines += [
        "",
        "Reading: the pre-change batch is 100% NULL and 0% zero. That is the",
        "difference between an absent measurement and a zero value, and it is the",
        "reason bronze keeps every column as text instead of casting on ingest.",
    ]
    (OUT / "after.txt").write_text("\n".join(after_lines) + "\n", encoding="utf-8")

    print("\n".join(before_lines[:6]))
    print("...")
    print("\n".join(after_lines))
    print(f"\nartefacts: {OUT}/before.txt, {OUT}/after.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
