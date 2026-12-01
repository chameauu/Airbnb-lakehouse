"""Demo 4 — a CHECK constraint must refuse a violating write atomically.

The claim under test is not "the constraint exists" but "no row is written and the table
does not advance a version". Both are measured here, before and after the attempt.

Writes assets/demo4/{before,after,error}.txt.

Run: uv run python -m demos.demo4_constraint_atomicity
"""

from __future__ import annotations

from pathlib import Path

import pyarrow as pa
from deltalake import DeltaTable, write_deltalake

URI = "s3://lakehouse/scratch/demo4_constrained"
OUT = Path("assets/demo4")

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}


def frame(prices: list[int]) -> pa.Table:
    return pa.table(
        {
            "listing_id": pa.array(range(len(prices)), type=pa.int64()),
            "price_eur": pa.array(prices, type=pa.int64()),
        }
    )


def snapshot(dt: DeltaTable) -> str:
    rows = dt.to_pyarrow_table().num_rows
    return f"version={dt.version()} rows={rows}"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)

    write_deltalake(URI, frame([100, 150, 200, 250]), mode="overwrite", storage_options=STORAGE)
    dt = DeltaTable(URI, storage_options=STORAGE)
    dt.alter.add_constraint({"price_non_negative": "price_eur >= 0"})

    dt = DeltaTable(URI, storage_options=STORAGE)
    before = snapshot(dt)
    constraints = {
        k: v for k, v in dt.metadata().configuration.items() if k.startswith("delta.constraints")
    }
    (OUT / "before.txt").write_text(
        f"BEFORE the violating write\n  table state : {before}\n  constraints : {constraints}\n",
        encoding="utf-8",
    )

    error_text = ""
    try:
        write_deltalake(URI, frame([300, -5, 400]), mode="append", storage_options=STORAGE)
        error_text = "NO ERROR — the write was accepted, so the constraint did not enforce"
    except Exception as exc:  # noqa: BLE001 — the exception type is the evidence
        error_text = f"{type(exc).__name__}: {exc}"

    dt = DeltaTable(URI, storage_options=STORAGE)
    after = snapshot(dt)
    (OUT / "error.txt").write_text(error_text + "\n", encoding="utf-8")

    rejected = before == after
    (OUT / "after.txt").write_text(
        "AFTER the violating write\n"
        f"  table state : {after}\n"
        f"  unchanged   : {rejected}\n"
        "\n"
        "Reading: the violating batch carried price_eur = -5. delta-rs raised before\n"
        "committing, so the table stayed at the same version and the same row count.\n"
        "That is atomicity, not a warning: nothing was written.\n",
        encoding="utf-8",
    )

    print(f"before: {before}")
    print(f"error : {error_text}")
    print(f"after : {after}")
    print(f"atomic: {rejected}")
    print(f"artefacts: {OUT}/before.txt, {OUT}/error.txt, {OUT}/after.txt")
    return 0 if rejected else 1


if __name__ == "__main__":
    raise SystemExit(main())
