"""Unit tests for the Superset dashboard definition (dashboards/superset/dashboard.py).

The structural checks need nothing but the module. The SQL checks run every dataset and every
chart's metrics against serving/lake.duckdb, and are skipped when it has not been exported.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
LAKE = ROOT / "serving" / "lake.duckdb"

_spec = importlib.util.spec_from_file_location(
    "dashboard", ROOT / "dashboards" / "superset" / "dashboard.py"
)
dashboard = importlib.util.module_from_spec(_spec)
sys.modules["dashboard"] = dashboard  # dataclasses resolve types through sys.modules
_spec.loader.exec_module(dashboard)

needs_lake = pytest.mark.skipif(not LAKE.exists(), reason="serving/lake.duckdb not exported")


def test_every_chart_is_placed_exactly_once() -> None:
    placed = dashboard.placed_chart_keys()
    assert sorted(placed) == sorted(c.key for c in dashboard.CHARTS)


def test_uuids_are_unique() -> None:
    uuids = [c.uuid for c in dashboard.CHARTS] + [d.uuid for d in dashboard.DATASETS]
    assert len(uuids) == len(set(uuids))


def test_rows_fit_the_twelve_column_grid() -> None:
    for title, rows in dashboard.TABS:
        for row in rows:
            assert sum(width for _, width, _ in row) <= 12, (title, row)


def test_layout_parents_point_to_real_nodes() -> None:
    position = dashboard.build_position()
    for node_id, node in position.items():
        if not isinstance(node, dict):
            continue
        for parent in node.get("parents", []):
            assert parent in position, (node_id, parent)
        for child in node.get("children", []):
            assert position[child]["parents"][-1] == node_id, (node_id, child)


def test_charts_use_saved_metrics_of_their_dataset() -> None:
    for chart in dashboard.CHARTS:
        missing = set(chart.metrics) - chart.dataset.metric_names()
        assert not missing, (chart.key, missing)


def test_filters_target_real_charts_and_spare_the_trends() -> None:
    keys = {c.key for c in dashboard.CHARTS}
    for f in dashboard.FILTERS:
        assert set(f.applies_to) <= keys, f.key
        assert f.dataset in dashboard.DATASETS
    snapshot = next(f for f in dashboard.FILTERS if f.key == "snapshot")
    assert not set(snapshot.applies_to) & dashboard.NOT_PER_SNAPSHOT


@needs_lake
def test_charts_columns_and_filter_columns_exist_in_the_lake() -> None:
    columns = {name: {c for c, _ in cols} for name, cols in dashboard.describe(LAKE).items()}
    for chart in dashboard.CHARTS:
        missing = set(chart.columns) - columns[chart.dataset.name]
        assert not missing, (chart.key, missing)
    for f in dashboard.FILTERS:
        assert f.column in columns[f.dataset.name], f.key
        for key in f.applies_to:
            chart = dashboard.CHART_BY_KEY[key]
            assert f.column in columns[chart.dataset.name], (f.key, key)


@needs_lake
def test_every_chart_query_runs_on_the_lake() -> None:
    """Group each chart's dimensions by its metric expressions, the way Superset will."""
    con = duckdb.connect(str(LAKE), read_only=True)
    try:
        for chart in dashboard.CHARTS:
            ds = chart.dataset
            source = f"({ds.sql})" if ds.sql else ds.name
            exprs = {m.name: m.expression for m in ds.metrics}
            select = [*chart.columns, *(f"{exprs[m]} AS {m}" for m in chart.metrics)]
            sql = f"SELECT {', '.join(select)} FROM {source} AS t"
            if chart.metrics and chart.columns:
                sql += " GROUP BY ALL"
            rows = con.sql(sql).fetchall()
            assert rows, chart.key
    finally:
        con.close()


@needs_lake
def test_bundle_holds_every_object(tmp_path: Path) -> None:
    out = dashboard.build_bundle(dashboard.describe(LAKE), tmp_path / "bundle.zip")
    with zipfile.ZipFile(out) as bundle:
        names = bundle.namelist()
        meta = json.loads(bundle.read("market_monitor/metadata.yaml"))
    assert meta["type"] == "Dashboard"
    assert sum(n.startswith("market_monitor/charts/") for n in names) == len(dashboard.CHARTS)
    assert sum(n.startswith("market_monitor/datasets/") for n in names) == len(dashboard.DATASETS)
