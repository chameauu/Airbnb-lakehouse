"""Unit tests: no network, no Docker, no object storage."""

from __future__ import annotations

import tomllib
from pathlib import Path

import deltalake
import duckdb
import pyarrow

ROOT = Path(__file__).resolve().parents[1]


def test_pinned_versions_importable() -> None:
    assert deltalake.__version__ == "1.6.6"
    assert duckdb.__version__ == "2.0.0"
    assert pyarrow.__version__ == "26.0.1"


def test_pyproject_pins_match_runtime() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    deps = {d.split("==")[0]: d.split("==")[1] for d in project["dependencies"] if "==" in d}
    assert deps["deltalake"] == deltalake.__version__
    assert deps["duckdb"] == duckdb.__version__
    assert deps["pyarrow"] == pyarrow.__version__


def test_python_requirement_excludes_314() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    spec = project["requires-python"]
    assert "3.11" in spec, spec
    assert "<3.14" in spec, spec


def test_duckdb_arrow_export_api_is_the_20_name() -> None:
    """DuckDB 2.0.0 renamed the Arrow exports; guard against stale snippets."""
    con = duckdb.connect()
    assert hasattr(con, "to_arrow_table")
    assert hasattr(con, "to_arrow_reader")
    assert not hasattr(con, "fetch_arrow_table")
    assert not hasattr(con, "arrow")


def test_duckdb_reads_csv_as_all_varchar() -> None:
    """Bronze depends on every source column staying a string."""
    con = duckdb.connect()
    table = con.sql(
        "SELECT * FROM (VALUES ('1', '$184.00', '2025-12-12')) t(id, price, dt)"
    ).to_arrow_table()
    assert str(table.schema.field("price").type) == "string"
