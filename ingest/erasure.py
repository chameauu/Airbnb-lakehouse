"""Erasure suppression — the part that must live in the pipeline, not in a demo.

Article 17 is not a `DELETE`. A delete removes rows from the current version; the next
snapshot re-publishes the same person, and the pipeline ingests them again. Suppression has
to happen *at ingest*, before the rows are written, or the erasure is undone by the next
quarterly batch.

This module is the single source of truth for:

* ``subject_key`` — a salted hash of the platform identifier. The register never holds the
  identifier itself, because the register is personal data too.
* ``register_erasure`` — append a row to the erasure register.
* ``suppressed_keys`` — read the register and return the set of hashed keys to drop.
* ``filter_suppressed`` — apply it to an Arrow table during ingest.

The salt is read from the ``LAKEHOUSE_PII_SALT`` environment variable. A hard-coded salt is
a fake: anyone with the repository could re-derive every hash. When the variable is absent,
the module still works but says so on stderr, so a demo run is never silently unsalted.

Run: nothing. Imported by ``ingest.bronze_reviews`` and ``demos.demo3_erasure``.
"""

from __future__ import annotations

import hashlib
import os
import sys

import pyarrow as pa
import pyarrow.compute as pc
from deltalake import DeltaTable, write_deltalake

from ingest.storage import STORAGE

_DEFAULT_REGISTER = "s3://lakehouse/governance/erasure_register"


def register_uri() -> str:
    """The erasure register location; overridable so tests never write the real one."""
    return os.environ.get("LAKEHOUSE_REGISTER_URI", _DEFAULT_REGISTER)


_FALLBACK_SALT = "insecure-demo-salt"
_salt_warned = False


def salt() -> str:
    """The salt used for subject keys, from the environment where possible."""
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
) -> None:
    """Append one row to the erasure register.

    The register records what was erased and when. It is append-only: an erasure is a fact
    about the lakehouse, and rewriting the log of erasures would defeat the audit.
    """
    from datetime import UTC, datetime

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


def suppressed_keys() -> set[str]:
    """Every subject key that has been erased. Empty when no register exists yet."""
    if not _exists(register_uri()):
        return set()
    table = DeltaTable(register_uri(), storage_options=STORAGE).to_pyarrow_table()
    return set(table.column("subject_key").to_pylist())


def filter_suppressed(table: pa.Table, key_column: str = "reviewer_id") -> tuple[pa.Table, int]:
    """Drop rows whose subject key is in the register.

    Returns the filtered table and the number of rows dropped, so the ingest log can state
    that suppression happened rather than leaving it implicit.
    """
    keys = suppressed_keys()
    if not keys or table.num_rows == 0:
        return table, 0

    hashes = [subject_key(value) for value in table.column(key_column).to_pylist()]
    key_set = pa.array(sorted(keys), pa.string())
    mask = pc.invert(pc.is_in(pa.array(hashes, pa.string()), value_set=key_set))
    kept = table.filter(mask)
    return kept, table.num_rows - kept.num_rows
