"""Erasure register: keep erased people out of every future ingest.

A DELETE removes rows today, but the next snapshot publishes the same person again. So the
rows must be dropped at ingest, before they are written.

This module provides:

* ``subject_key``: a salted hash of the platform id. The register never stores the id.
* ``register_erasure``: add a row to the erasure register.
* ``suppressed_keys``: the set of erased keys.
* ``filter_suppressed``: drop those keys from an Arrow table during ingest.

The salt comes from the ``LAKEHOUSE_PII_SALT`` environment variable. Without it, the module
still works but prints a warning.

Used by ``ingest.bronze_reviews`` and ``demos.demo3_erasure``.
"""

from __future__ import annotations

import hashlib
import os
import sys

import pyarrow as pa
import pyarrow.compute as pc
from deltalake import DeltaTable, write_deltalake

from ingest.storage import STORAGE, lake_uri

_DEFAULT_REGISTER = lake_uri("governance/erasure_register")


def register_uri() -> str:
    """Location of the erasure register; tests can change it to use a scratch one."""
    return os.environ.get("LAKEHOUSE_REGISTER_URI", _DEFAULT_REGISTER)


_FALLBACK_SALT = "insecure-demo-salt"
_salt_warned = False


def salt() -> str:
    """The salt for subject keys, read from the environment."""
    global _salt_warned
    value = os.environ.get("LAKEHOUSE_PII_SALT")
    if value:
        return value
    if not _salt_warned:
        print(
            "warning: LAKEHOUSE_PII_SALT is unset, using the insecure demo salt; "
            "hashes are reproducible by anyone holding this repository",
            file=sys.stderr,
        )
        _salt_warned = True
    return _FALLBACK_SALT


def subject_key(identifier: str) -> str:
    """Salted sha256 of a platform identifier. Never store the identifier itself."""
    return hashlib.sha256(f"{salt()}:{identifier}".encode()).hexdigest()


def _exists(uri: str) -> bool:
    try:
        DeltaTable(uri, storage_options=STORAGE)
    except Exception:
        return False
    return True


def register_erasure(
    *,
    subject_key_value: str,
    table_name: str,
    rows_removed: int,
    request_reference: str,
    files_purged: int = 0,
) -> bool:
    """Add one row to the erasure register; return False if this request is already there.

    The register is append-only: rows are never changed or removed. Running the same request
    again (same subject key and reference) does not add a second row.
    """
    from datetime import UTC, datetime

    if _exists(register_uri()):
        existing = DeltaTable(register_uri(), storage_options=STORAGE).to_pyarrow_table(
            columns=["subject_key", "request_reference"]
        )
        if (subject_key_value, request_reference) in zip(
            existing.column("subject_key").to_pylist(),
            existing.column("request_reference").to_pylist(),
            strict=True,
        ):
            return False

    row = pa.table(
        {
            "subject_key": pa.array([subject_key_value], pa.string()),
            "table_name": pa.array([table_name], pa.string()),
            "rows_removed": pa.array([rows_removed], pa.int64()),
            "files_purged": pa.array([files_purged], pa.int64()),
            "request_reference": pa.array([request_reference], pa.string()),
            "erased_at": pa.array([datetime.now(UTC).isoformat(timespec="seconds")], pa.string()),
        }
    )
    write_deltalake(
        register_uri(),
        row,
        mode="append",
        schema_mode="merge",
        storage_options=STORAGE,
    )
    return True


def register_entries(subject_key_value: str) -> int:
    """How many register rows name this subject key. Zero when no register exists yet."""
    if not _exists(register_uri()):
        return 0
    table = DeltaTable(register_uri(), storage_options=STORAGE).to_pyarrow_table(
        columns=["subject_key"]
    )
    return table.column("subject_key").to_pylist().count(subject_key_value)


def suppressed_keys() -> set[str]:
    """Every subject key that has been erased. Empty when no register exists yet."""
    if not _exists(register_uri()):
        return set()
    table = DeltaTable(register_uri(), storage_options=STORAGE).to_pyarrow_table()
    return set(table.column("subject_key").to_pylist())


def filter_suppressed(table: pa.Table, key_column: str = "reviewer_id") -> tuple[pa.Table, int]:
    """Drop rows whose subject key is in the register.

    Returns the filtered table and the number of rows dropped, so the ingest log can show it.
    """
    keys = suppressed_keys()
    if not keys or table.num_rows == 0:
        return table, 0

    hashes = [subject_key(value) for value in table.column(key_column).to_pylist()]
    key_set = pa.array(sorted(keys), pa.string())
    mask = pc.invert(pc.is_in(pa.array(hashes, pa.string()), value_set=key_set))
    kept = table.filter(mask)
    return kept, table.num_rows - kept.num_rows
