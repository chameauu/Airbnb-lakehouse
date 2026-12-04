"""Demo 2: a correction batch goes through bronze, then a MERGE into silver.

Scenario: the 2026-03-19 snapshot is published again with five corrected prices and one
missing listing. The correction follows the normal path:

1. it lands in bronze as text, with its own batch id `2026-03-19-corr1` and a
   `_corrects_batch_id` column naming the batch it fixes;
2. it is typed and checked with the same SQL rules as silver;
3. it is merged into silver on `(listing_id, original _batch_id)`: five updates and one
   insert, in one commit;
4. the indicator is compared before and after, and the old version is read by time travel.

Everything runs on scratch copies, so the real bronze and silver tables are not changed.

Writes assets/demo2_merge_audit/{before,bronze,merge,after}.txt.

Run: uv run python -m demos.demo2_merge_audit
"""

from __future__ import annotations

import hashlib
import io
import os
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
from deltalake import DeltaTable, write_deltalake

from ingest.storage import STORAGE, lake_uri
from transform.silver import TYPED_SQL

BRONZE = lake_uri("bronze/listings")
SILVER = lake_uri("silver/listings")
SCRATCH_BRONZE = lake_uri("scratch/demo2_bronze")
SCRATCH_SILVER = lake_uri("scratch/demo2_silver")
BATCH = "2026-03-19"
CORRECTION = f"{BATCH}-corr1"
CORRECTION_FILE = f"corrections/{CORRECTION}.csv"
OUT = Path("assets/demo2_merge_audit")

INDICATOR_SQL = """
SELECT count(*)                                   AS listings,
       count(price)                               AS priced,
       round(median(price), 2)                    AS median_price_eur,
       round(sum(price), 2)                       AS total_asking_eur
FROM demo2
"""


def batch_rows(uri: str, batch: str) -> pa.Table:
    table = DeltaTable(uri, storage_options=STORAGE).to_pyarrow_table()
    return table.filter(pc.equal(table.column("_batch_id"), batch))


def indicator(con: duckdb.DuckDBPyConnection, uri: str, version: int | None = None) -> tuple:
    kwargs = {"storage_options": STORAGE}
    if version is not None:
        kwargs["version"] = version
    con.register("demo2", DeltaTable(uri, **kwargs).to_pyarrow_table())
    row = con.sql(INDICATOR_SQL).fetchall()[0]
    con.unregister("demo2")
    return row


def build_correction(bronze: pa.Table, silver: pa.Table) -> tuple[pa.Table, list[str], Decimal]:
    """Build the correction file in bronze shape: text columns plus lineage columns.

    Returns the rows, the five corrected listing ids, and their values before the correction.
    """
    priced = silver.filter(
        pc.and_(pc.is_valid(silver.column("price")), pc.is_valid(silver.column("neighbourhood")))
    )
    picks = sorted(priced.column("listing_id").to_pylist())[:5]
    old_price = {
        r["listing_id"]: r["price"]
        for r in priced.select(["listing_id", "price"]).to_pylist()
        if r["listing_id"] in picks
    }

    source_columns = [c for c in bronze.column_names if not c.startswith("_")]
    rows = [r for r in bronze.select(source_columns).to_pylist() if r["id"].strip() in picks]
    rows.sort(key=lambda r: r["id"])
    for r in rows:
        corrected = (old_price[r["id"].strip()] * Decimal("1.10")).quantize(Decimal("0.01"))
        r["price"] = f"${corrected:,.2f}"
    inserted = dict(rows[0])
    inserted["id"] = f"{rows[0]['id'].strip()}-CORRECTED"
    rows.append(inserted)

    table = pa.Table.from_pylist(rows, schema=bronze.select(source_columns).schema)
    # The hash is of the correction file as it would be published, so the lineage column means
    # what it means for every other batch: this exact content, and nothing else.
    buffer = io.BytesIO()
    pacsv.write_csv(table, buffer)
    sha = hashlib.sha256(buffer.getvalue()).hexdigest()

    n = table.num_rows
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    for name, value in (
        ("_source_file", CORRECTION_FILE),
        ("_source_sha256", sha),
        ("_ingested_at", now),
        ("_batch_id", CORRECTION),
        ("_corrects_batch_id", BATCH),
    ):
        table = table.append_column(name, pa.array([value] * n, pa.string()))
    return table, picks, sum(old_price.values(), Decimal("0"))


def type_correction(con: duckdb.DuckDBPyConnection, bronze_rows: pa.Table) -> pa.Table:
    """Cast and check the correction with the silver SQL, keyed on the batch it fixes."""
    keyed = bronze_rows.drop_columns(["_batch_id"]).rename_columns(
        [
            ("_batch_id" if c == "_corrects_batch_id" else c)
            for c in bronze_rows.column_names
            if c != "_batch_id"
        ]
    )
    con.register("bronze", keyed)
    typed = con.sql(f"WITH s AS ({TYPED_SQL}) SELECT * FROM s ORDER BY listing_id").to_arrow_table()
    con.unregister("bronze")
    return typed


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")

    # Seed scratch copies of the one batch in both layers.
    bronze_seed = batch_rows(BRONZE, BATCH)
    silver_seed = batch_rows(SILVER, BATCH)
    write_deltalake(
        SCRATCH_BRONZE,
        bronze_seed,
        mode="overwrite",
        schema_mode="overwrite",
        partition_by=["_batch_id"],
        storage_options=STORAGE,
    )
    write_deltalake(
        SCRATCH_SILVER,
        silver_seed,
        mode="overwrite",
        schema_mode="overwrite",
        storage_options=STORAGE,
    )
    bronze_before = DeltaTable(SCRATCH_BRONZE, storage_options=STORAGE).version()
    silver_before = DeltaTable(SCRATCH_SILVER, storage_options=STORAGE).version()
    before = indicator(con, SCRATCH_SILVER)
    print(f"before  silver v{silver_before}  {before}")

    # 1. The correction lands in bronze as a batch of its own.
    correction, picks, picked_total = build_correction(bronze_seed, silver_seed)
    write_deltalake(
        SCRATCH_BRONZE,
        correction,
        mode="append",
        schema_mode="merge",
        partition_by=["_batch_id"],
        storage_options=STORAGE,
    )
    bronze_dt = DeltaTable(SCRATCH_BRONZE, storage_options=STORAGE)
    bronze_after = bronze_dt.version()
    bronze_commit = bronze_dt.history(1)[0]
    landed = batch_rows(SCRATCH_BRONZE, CORRECTION)
    all_text = all(pa.types.is_string(f.type) for f in landed.schema)

    # 2. Typed and validated exactly as silver does it.
    typed = type_correction(con, landed)
    violations = [r for r in typed.column("_rule").to_pylist() if r is not None]
    source = typed.drop_columns(["_rule"])

    # 3. MERGE on the stable key: listing id within the batch it corrects.
    merge = (
        DeltaTable(SCRATCH_SILVER, storage_options=STORAGE)
        .merge(
            source=source,
            predicate="t.listing_id = s.listing_id AND t._batch_id = s._batch_id",
            source_alias="s",
            target_alias="t",
        )
        .when_matched_update_all()
        .when_not_matched_insert_all()
        .execute()
    )
    silver_dt = DeltaTable(SCRATCH_SILVER, storage_options=STORAGE)
    silver_after = silver_dt.version()
    silver_commit = silver_dt.history(1)[0]

    # 4. Indicator after, and the old version read back.
    after = indicator(con, SCRATCH_SILVER)
    historical = indicator(con, SCRATCH_SILVER, version=silver_before)
    correction_total = sum(Decimal(str(v)) for v in source.column("price").to_pylist())
    expected = float(correction_total - picked_total)
    delta = float(after[3]) - float(before[3])

    merged = silver_dt.to_pyarrow_table(columns=["listing_id", "_source_sha256"]).to_pylist()
    corrected_ids = set(picks) | {f"{picks[0]}-CORRECTED"}
    sha = correction.column("_source_sha256")[0].as_py()
    lineage_ok = all(r["_source_sha256"] == sha for r in merged if r["listing_id"] in corrected_ids)

    files = {
        "before": [
            "DEMO 2 — indicator before the correction",
            f"silver table   {SCRATCH_SILVER}  (scratch copy of batch {BATCH})",
            f"version        {silver_before}",
            f"listings       {before[0]}",
            f"priced         {before[1]}",
            f"median price   {before[2]} EUR",
            f"total asking   {before[3]} EUR",
        ],
        "bronze": [
            "DEMO 2 — the correction lands in bronze as its own batch",
            f"bronze table   {SCRATCH_BRONZE}  (scratch copy of batch {BATCH})",
            f"version        {bronze_before} -> {bronze_after}",
            f"operation      {bronze_commit.get('operation')} "
            f"{bronze_commit.get('operationParameters', {}).get('mode')}",
            f"_batch_id      {CORRECTION}",
            f"_corrects_batch_id  {BATCH}  (new column, added by schema evolution)",
            f"_source_file   {CORRECTION_FILE}",
            f"_source_sha256 {sha}",
            f"rows           {landed.num_rows}  (5 corrected prices, 1 omitted listing)",
            f"all text       {all_text}  — bronze stays raw: the price arrives as "
            f"{landed.column('price')[0].as_py()!r}",
        ],
        "merge": [
            "DEMO 2 — typed by silver's SQL, then MERGE into silver",
            f"rule violations    {len(violations)}  (the same six rules silver applies)",
            "merge key          (listing_id, _batch_id of the batch corrected)",
            f"source rows        {source.num_rows}",
            f"updated            {merge.get('num_target_rows_updated')}",
            f"inserted           {merge.get('num_target_rows_inserted')}",
            f"silver version     {silver_before} -> {silver_after}  "
            f"({silver_commit.get('operation')})",
            f"merge metrics      {merge}",
            f"lineage            every corrected row now carries _source_sha256 {sha[:12]}…: "
            f"{lineage_ok}",
        ],
        "after": [
            "DEMO 2 — indicator after the correction",
            f"version        {silver_after}",
            f"listings       {after[0]}",
            f"priced         {after[1]}",
            f"median price   {after[2]} EUR",
            f"total asking   {after[3]} EUR",
            f"delta total    {delta:+.2f} EUR (expected {expected:+.2f})",
            f"median         {before[2]} -> {after[2]} EUR — six rows in {before[0]:,} barely "
            "move a median, which is why the total is the indicator that shows the correction",
            "",
            f"time travel to v{silver_before}: total asking {historical[3]} EUR, "
            f"median {historical[2]} EUR",
            "the old version still shows the pre-correction numbers; the merge is auditable "
            "rather than destructive",
        ],
    }
    for name, lines in files.items():
        path = OUT / f"{name}.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n--- {path} ---")
        print("\n".join(lines))
    con.close()

    checks = {
        "bronze gained one version": bronze_after == bronze_before + 1,
        "bronze holds the 6 correction rows as text": landed.num_rows == 6 and all_text,
        "no rule violated": not violations,
        "5 updated": merge.get("num_target_rows_updated") == 5,
        "1 inserted": merge.get("num_target_rows_inserted") == 1,
        "silver gained one version": silver_after == silver_before + 1,
        "listing count +1": after[0] == before[0] + 1,
        "delta total as expected": abs(delta - expected) < 0.05,
        "old version unchanged": float(historical[3]) == float(before[3]),
        "lineage points to the correction file": lineage_ok,
    }
    for label, passed in checks.items():
        print(f"  [{'ok' if passed else 'FAIL'}] {label}")
    ok = all(checks.values())
    print(f"\natomic and auditable: {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
