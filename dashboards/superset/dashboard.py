"""The market-monitor dashboard, defined as code and exported as a Superset import bundle.

Everything Superset needs is declared here: the DuckDB connection, the datasets (a small
semantic layer of virtual datasets with saved metrics), 24 charts, the four-tab layout and the
native filters. Running the module writes a ZIP that `superset import-dashboards` loads;
objects carry fixed UUIDs, so re-importing updates them in place instead of duplicating them.

Dataset columns are read from the DuckDB file itself, so the bundle always matches the
exported gold tables. The YAML files in the bundle are written as JSON, which is valid YAML:
no third-party package is needed to build it.

Run: python dashboard.py --duckdb serving/lake.duckdb --out market_monitor.zip
"""

from __future__ import annotations

import argparse
import json
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

NAMESPACE = uuid.UUID("6f1c2a52-8d0e-4b8f-9a51-3c1d2b7e4a10")
VERSION = "1.0.0"
TITLE = "Amsterdam Short-Term Rentals · Market Monitor"
SLUG = "market-monitor"
DATABASE_NAME = "Airbnb lakehouse (gold)"
DATABASE_URI = "duckdb:////data/lake.duckdb?access_mode=read_only"
CERTIFIED_BY = "Airbnb Lakehouse gold layer"

EUR = {"symbol": "EUR", "symbolPosition": "prefix"}


def stable_uuid(kind: str, name: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{kind}:{name}"))


# --------------------------------------------------------------------------------------------
# Semantic layer: datasets and their saved metrics
# --------------------------------------------------------------------------------------------


@dataclass
class Metric:
    name: str
    label: str
    expression: str
    d3format: str
    description: str
    currency: dict[str, str] | None = None


@dataclass
class Dataset:
    name: str
    description: str
    sql: str | None = None  # None: a physical table of the same name
    main_dttm_col: str | None = None
    metrics: list[Metric] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)

    @property
    def uuid(self) -> str:
        return stable_uuid("dataset", self.name)

    def metric_names(self) -> set[str]:
        return {m.name for m in self.metrics}


def share(name: str, label: str, numerator: str, description: str) -> Metric:
    return Metric(
        name,
        label,
        f"SUM({numerator}) * 1.0 / NULLIF(SUM(listings), 0)",
        ".1%",
        description,
    )


LISTINGS = Metric("listings", "Listings", "SUM(listings)", ",d", "Active listings in the snapshot.")

MARKET = Dataset(
    "market_snapshot",
    "One row per snapshot: the city-wide counts behind every headline indicator. Ratios are "
    "computed from summed counts, so they stay correct at any aggregation.",
    sql="""
WITH price AS (
    SELECT _batch_id, sum(priced) AS priced, sum(mean_price * priced) AS price_sum
    FROM gold_price_by_neighbourhood GROUP BY 1
),
availability AS (
    SELECT _batch_id,
           sum(never_available) AS never_available,
           sum(almost_always)   AS almost_always
    FROM gold_availability_pressure GROUP BY 1
),
licence AS (
    SELECT _batch_id, sum(with_license) AS with_license
    FROM gold_license_compliance GROUP BY 1
),
reviews AS (
    SELECT _batch_id, CAST(sum(reviews_total) AS BIGINT) AS reviews_total
    FROM gold_review_velocity GROUP BY 1
)
SELECT h.snapshot_date,
       h._batch_id AS snapshot,
       h.listings,
       h.hosts,
       h.pro_host_listings,
       p.priced,
       p.price_sum,
       a.never_available,
       a.almost_always,
       l.with_license,
       r.reviews_total
FROM gold_host_concentration h
JOIN price p        USING (_batch_id)
JOIN availability a USING (_batch_id)
JOIN licence l      USING (_batch_id)
JOIN reviews r      USING (_batch_id)
""",
    main_dttm_col="snapshot_date",
    metrics=[
        LISTINGS,
        Metric("hosts", "Hosts", "SUM(hosts)", ",d", "Distinct hosts with at least one listing."),
        Metric(
            "listings_per_host",
            "Listings per host",
            "SUM(listings) * 1.0 / NULLIF(SUM(hosts), 0)",
            ".2f",
            "Average portfolio size.",
        ),
        share(
            "pro_host_share",
            "Professional-host share",
            "pro_host_listings",
            "Share of listings held by hosts with 10 or more listings.",
        ),
        share(
            "priced_share",
            "Priced listings",
            "priced",
            "Share of listings that publish a nightly price. Price exists from 2026-03 only.",
        ),
        share(
            "licence_coverage",
            "Licence coverage",
            "with_license",
            "Share of listings that show a municipal registration number.",
        ),
        share(
            "never_available_share",
            "Never available",
            "never_available",
            "Share of listings with zero open days in the next 365.",
        ),
        share(
            "almost_always_share",
            "Open 300+ days",
            "almost_always",
            "Share of listings open at least 300 of the next 365 days.",
        ),
        Metric(
            "partly_available_share",
            "Open 1–299 days",
            "(SUM(listings) - SUM(never_available) - SUM(almost_always)) * 1.0"
            " / NULLIF(SUM(listings), 0)",
            ".1%",
            "Share of listings open between 1 and 299 of the next 365 days.",
        ),
        Metric(
            "mean_price",
            "Mean nightly price",
            "SUM(price_sum) / NULLIF(SUM(priced), 0)",
            ",.0f",
            "Mean asking price per night over priced listings. Empty before 2026-03.",
            EUR,
        ),
        Metric(
            "reviews_per_listing",
            "Reviews per listing",
            "SUM(reviews_total) * 1.0 / NULLIF(SUM(listings), 0)",
            ",.1f",
            "Lifetime reviews per listing, as published by the platform.",
        ),
    ],
    labels={"snapshot": "Snapshot", "snapshot_date": "Snapshot date"},
)

NEIGHBOURHOOD = Dataset(
    "neighbourhood_snapshot",
    "One row per neighbourhood and snapshot: price, availability and licence indicators joined "
    "from three gold tables.",
    sql="""
SELECT p.snapshot_date,
       p._batch_id                       AS snapshot,
       p.neighbourhood,
       p.listings,
       p.priced,
       CAST(p.median_price AS DOUBLE)    AS median_price,
       CAST(p.p25_price AS DOUBLE)       AS p25_price,
       CAST(p.p75_price AS DOUBLE)       AS p75_price,
       p.mean_price,
       p.mean_price * p.priced           AS price_sum,
       a.avg_available_days * a.listings AS available_days,
       a.never_available,
       a.almost_always,
       l.with_license
FROM gold_price_by_neighbourhood p
JOIN gold_availability_pressure a USING (_batch_id, neighbourhood)
JOIN gold_license_compliance l    USING (_batch_id, neighbourhood)
""",
    main_dttm_col="snapshot_date",
    metrics=[
        LISTINGS,
        share("priced_share", "Priced", "priced", "Share of listings with a nightly price."),
        Metric(
            "median_price",
            "Median price",
            "AVG(median_price)",
            ",.0f",
            "Median asking price per night. Exact for one neighbourhood in one snapshot; "
            "averaged when several rows are combined.",
            EUR,
        ),
        Metric(
            "p25_price",
            "Price P25",
            "AVG(p25_price)",
            ",.0f",
            "First quartile of the asking price.",
            EUR,
        ),
        Metric(
            "p75_price",
            "Price P75",
            "AVG(p75_price)",
            ",.0f",
            "Third quartile of the asking price.",
            EUR,
        ),
        Metric(
            "mean_price",
            "Mean price",
            "SUM(price_sum) / NULLIF(SUM(priced), 0)",
            ",.0f",
            "Mean asking price per night over priced listings.",
            EUR,
        ),
        Metric(
            "avg_available_days",
            "Open days / year",
            "SUM(available_days) / NULLIF(SUM(listings), 0)",
            ",.0f",
            "Average open days in the next 365, weighted by listings.",
        ),
        share(
            "never_available_share",
            "Never available",
            "never_available",
            "Share of listings with zero open days in the next 365.",
        ),
        share(
            "licence_coverage",
            "Licence coverage",
            "with_license",
            "Share of listings that show a registration number.",
        ),
    ],
    labels={"snapshot": "Snapshot", "neighbourhood": "Neighbourhood"},
)

ROOM_TYPE = Dataset(
    "room_type_snapshot",
    "One row per room type and snapshot: demand signals from the review counts the platform "
    "publishes per listing (not from person-level reviews).",
    sql="""
SELECT snapshot_date,
       _batch_id                     AS snapshot,
       room_type,
       listings,
       CAST(reviews_total AS BIGINT) AS reviews_total,
       never_reviewed,
       avg_rating
FROM gold_review_velocity
""",
    main_dttm_col="snapshot_date",
    metrics=[
        LISTINGS,
        Metric(
            "reviews_per_listing",
            "Reviews per listing",
            "SUM(reviews_total) * 1.0 / NULLIF(SUM(listings), 0)",
            ",.1f",
            "Lifetime reviews per listing.",
        ),
        share(
            "never_reviewed_share",
            "Never reviewed",
            "never_reviewed",
            "Share of listings without a single review.",
        ),
        Metric(
            "mean_rating",
            "Mean rating",
            "AVG(avg_rating)",
            ".2f",
            "Mean review score (out of 5) of rated listings. Exact for one room type in one "
            "snapshot.",
        ),
    ],
    labels={"snapshot": "Snapshot", "room_type": "Room type"},
)

QUALITY = Dataset(
    "quality_rules",
    "One row per quality rule and snapshot, from meta/quality_log: how many silver rows each "
    "rule evaluated and rejected to quarantine.",
    sql="""
SELECT CAST(batch_id AS DATE) AS snapshot_date,
       batch_id               AS snapshot,
       rule,
       evaluated,
       violations,
       quarantined,
       generated_at
FROM meta_quality_log
""",
    main_dttm_col="snapshot_date",
    metrics=[
        Metric(
            "rows_evaluated",
            "Rows evaluated",
            "MAX(evaluated)",
            ",d",
            "Bronze rows checked (every rule sees the same rows).",
        ),
        Metric("violations", "Violations", "SUM(violations)", ",d", "Rows breaking a rule."),
        Metric(
            "violation_rate",
            "Violation rate",
            "SUM(violations) * 1.0 / NULLIF(SUM(evaluated), 0)",
            ".2%",
            "Violations over rows evaluated.",
        ),
        Metric("quarantined", "Quarantined", "SUM(quarantined)", ",d", "Rows sent to quarantine."),
    ],
    labels={"snapshot": "Snapshot", "rule": "Rule"},
)

LINEAGE = Dataset(
    "meta_lineage",
    "Every Delta commit of the pipeline with the table version it read from (meta/lineage).",
    labels={
        "target_layer": "Layer",
        "target_table": "Table",
        "target_version": "Version",
        "committed_at": "Committed at",
        "operation": "Operation",
        "rows_written": "Rows written",
        "source_table": "Source",
        "source_version": "Source version",
    },
)

FRESHNESS = Dataset(
    "export_info",
    "Which Delta version each dashboard table was copied from, and when.",
    labels={
        "table_name": "Dashboard table",
        "delta_table": "Delta table",
        "delta_version": "Delta version",
        "rows": "Rows",
        "exported_at": "Exported at (UTC)",
    },
)

DATASETS = [MARKET, NEIGHBOURHOOD, ROOM_TYPE, QUALITY, LINEAGE, FRESHNESS]


# --------------------------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------------------------


@dataclass
class Chart:
    key: str
    title: str
    viz_type: str
    dataset: Dataset
    params: dict[str, Any]
    description: str = ""
    # the dataset columns and saved metrics the chart reads (checked by the tests)
    columns: list[str] = field(default_factory=list)
    metrics: list[str] = field(default_factory=list)

    @property
    def uuid(self) -> str:
        return stable_uuid("chart", self.key)


BASE = {"adhoc_filters": [], "extra_form_data": {}, "dashboards": []}


def kpi(key: str, title: str, metric: str, fmt: str, description: str, **extra: Any) -> Chart:
    params = {
        **BASE,
        "x_axis": "snapshot_date",
        "time_grain_sqla": "P1D",
        "metric": metric,
        "compare_lag": 1,
        "compare_suffix": "vs previous snapshot",
        "show_timestamp": True,
        "show_trend_line": True,
        "start_y_axis_at_zero": False,
        "rolling_type": "None",
        "time_format": "%d %b %Y",
        "y_axis_format": fmt,
        "header_font_size": 0.3,
        "subheader_font_size": 0.15,
        **extra,
    }
    return Chart(key, title, "big_number", MARKET, params, description, ["snapshot_date"], [metric])


def timeseries(
    key: str,
    title: str,
    viz_type: str,
    dataset: Dataset,
    metrics: list[str],
    fmt: str,
    description: str,
    **extra: Any,
) -> Chart:
    params = {
        **BASE,
        "x_axis": "snapshot",
        "x_axis_sort": "snapshot",
        "x_axis_sort_asc": True,
        "metrics": metrics,
        "groupby": [],
        "row_limit": 1000,
        "order_desc": True,
        "comparison_type": "values",
        "x_axis_title_margin": 15,
        "y_axis_format": fmt,
        "y_axis_title_margin": 15,
        "rich_tooltip": True,
        "show_legend": True,
        "legendType": "plain",
        "legendOrientation": "top",
        "color_scheme": "presetColors",
        "truncateYAxis": False,
        "zoomable": False,
        **extra,
    }
    return Chart(key, title, viz_type, dataset, params, description, ["snapshot"], metrics)


def category_bar(
    key: str,
    title: str,
    dataset: Dataset,
    dimension: str,
    metric: str,
    fmt: str,
    description: str,
    **extra: Any,
) -> Chart:
    params = {
        **BASE,
        "x_axis": dimension,
        "metrics": [metric],
        "groupby": [],
        "row_limit": 100,
        "x_axis_sort": metric,
        "x_axis_sort_asc": True,
        "orientation": "horizontal",
        "y_axis_format": fmt,
        "show_value": True,
        "show_legend": False,
        "rich_tooltip": True,
        "color_scheme": "presetColors",
        "truncateYAxis": False,
        "x_axis_title": "",
        "y_axis_title": "",
        **extra,
    }
    return Chart(
        key, title, "echarts_timeseries_bar", dataset, params, description, [dimension], [metric]
    )


CHARTS: list[Chart] = [
    # ---- Market overview ------------------------------------------------------------------
    kpi("kpi_listings", "Active listings", "listings", ",d", "Listings in the snapshot."),
    kpi("kpi_hosts", "Hosts", "hosts", ",d", "Distinct hosts."),
    kpi(
        "kpi_pro_share",
        "Pro-host share",
        "pro_host_share",
        ".1%",
        "Share of listings held by hosts with 10+ listings.",
    ),
    kpi(
        "kpi_mean_price",
        "Mean price",
        "mean_price",
        ",.0f",
        "Mean asking price over priced listings. No price before 2026-03.",
        currency_format=EUR,
    ),
    kpi(
        "kpi_licence",
        "Licence coverage",
        "licence_coverage",
        ".1%",
        "Share of listings showing a registration number.",
    ),
    kpi(
        "kpi_never_available",
        "Never available",
        "never_available_share",
        ".1%",
        "Share of listings with no open day in the next year.",
    ),
    Chart(
        "supply_trend",
        "Supply: listings and hosts per snapshot",
        "echarts_timeseries_bar",
        MARKET,
        {
            **BASE,
            "x_axis": "snapshot",
            "metrics": ["listings", "hosts"],
            "groupby": [],
            "row_limit": 100,
            "x_axis_sort": "snapshot",
            "x_axis_sort_asc": True,
            "orientation": "vertical",
            "y_axis_format": ",d",
            "show_value": True,
            "show_legend": True,
            "legendType": "plain",
            "legendOrientation": "top",
            "rich_tooltip": True,
            "color_scheme": "presetColors",
            "x_axis_title": "",
            "y_axis_title": "",
        },
        "The 2026-03-19 file holds 6,503 rows against about 10,500 for the other snapshots: "
        "compare ratios, not raw counts, across it.",
        ["snapshot"],
        ["listings", "hosts"],
    ),
    timeseries(
        "structure_trend",
        "Market structure ratios",
        "echarts_timeseries_line",
        MARKET,
        ["pro_host_share", "priced_share", "licence_coverage", "never_available_share"],
        ".0%",
        "Ratios of summed counts per snapshot. Priced share is 0% in 2025-12: the price field "
        "did not exist yet.",
        markerEnabled=True,
        markerSize=7,
        y_axis_bounds=[0, 1],
    ),
    timeseries(
        "price_trend",
        "Mean nightly asking price",
        "echarts_timeseries_line",
        MARKET,
        ["mean_price"],
        ",.0f",
        "Asking price, not the price paid. The 2025-12 point is missing on purpose: NULL is "
        "not zero.",
        markerEnabled=True,
        markerSize=7,
        currency_format=EUR,
        show_legend=False,
        show_value=True,
    ),
    timeseries(
        "availability_mix",
        "Availability mix (next 365 days)",
        "echarts_timeseries_bar",
        MARKET,
        ["never_available_share", "partly_available_share", "almost_always_share"],
        ".0%",
        "Open days are calendar availability published by the host, not occupancy.",
        stack="Stack",
        show_value=False,
        y_axis_bounds=[0, 1],
    ),
    # ---- Neighbourhoods -------------------------------------------------------------------
    category_bar(
        "nbh_median_price",
        "Median nightly price by neighbourhood (EUR)",
        NEIGHBOURHOOD,
        "neighbourhood",
        "median_price",
        ",.0f",
        "Median asking price of priced listings in the selected snapshot.",
    ),
    Chart(
        "nbh_scorecard",
        "Neighbourhood scorecard",
        "table",
        NEIGHBOURHOOD,
        {
            **BASE,
            "query_mode": "aggregate",
            "groupby": ["neighbourhood"],
            "metrics": [
                "listings",
                "median_price",
                "p25_price",
                "p75_price",
                "priced_share",
                "never_available_share",
                "licence_coverage",
            ],
            "all_columns": [],
            "percent_metrics": [],
            "order_by_cols": [],
            "timeseries_limit_metric": "listings",
            "order_desc": True,
            "row_limit": 100,
            "server_page_length": 25,
            "include_search": True,
            "show_cell_bars": False,
            "align_pn": False,
            "color_pn": False,
            "allow_rearrange_columns": False,
            "currency_format": EUR,
            "column_config": {
                "median_price": {"currencyFormat": EUR, "d3NumberFormat": ",.0f"},
                "p25_price": {"currencyFormat": EUR, "d3NumberFormat": ",.0f"},
                "p75_price": {"currencyFormat": EUR, "d3NumberFormat": ",.0f"},
            },
            "conditional_formatting": [
                {
                    "column": "licence_coverage",
                    "colorScheme": "#ACE1C4",
                    "operator": "≥",
                    "targetValue": 0.98,
                },
                {
                    "column": "licence_coverage",
                    "colorScheme": "#FDE380",
                    "operator": "<",
                    "targetValue": 0.98,
                },
            ],
        },
        "P25 and P75 bound the middle half of asking prices. Licence coverage below 98% is "
        "highlighted.",
        ["neighbourhood"],
        [
            "listings",
            "median_price",
            "p25_price",
            "p75_price",
            "priced_share",
            "never_available_share",
            "licence_coverage",
        ],
    ),
    Chart(
        "nbh_price_heatmap",
        "Median price by neighbourhood and snapshot",
        "heatmap_v2",
        NEIGHBOURHOOD,
        {
            **BASE,
            "x_axis": "snapshot",
            "groupby": ["neighbourhood"],
            "metric": "median_price",
            "row_limit": 10000,
            "sort_x_axis": "alpha_asc",
            "sort_y_axis": "value_desc",
            "normalize_across": "heatmap",
            "legend_type": "continuous",
            "linear_color_scheme": "superset_seq_1",
            "xscale_interval": -1,
            "yscale_interval": -1,
            "left_margin": "auto",
            "bottom_margin": "auto",
            "value_bounds": [None, None],
            "y_axis_format": ",.0f",
            "currency_format": EUR,
            "show_legend": True,
            "show_percentage": False,
            "show_values": True,
            "normalized": False,
        },
        "Every snapshot side by side; the empty 2025-12 column is the missing price field.",
        ["snapshot", "neighbourhood"],
        ["median_price"],
    ),
    Chart(
        "nbh_price_vs_availability",
        "Price versus availability",
        "bubble_v2",
        NEIGHBOURHOOD,
        {
            **BASE,
            "entity": "neighbourhood",
            "x": "mean_price",
            "y": "avg_available_days",
            "size": "listings",
            "row_limit": 100,
            "max_bubble_size": "50",
            "y_axis_title_margin": 40,
            "x_axis_title_margin": 30,
            "opacity": 0.6,
            "show_legend": False,
            "color_scheme": "presetColors",
            "x_axis_label": "Mean nightly price (EUR)",
            "xAxisFormat": ",.0f",
            "y_axis_label": "Open days in the next 365",
            "y_axis_format": ",.0f",
            "tooltipSizeFormat": ",d",
            "logXAxis": False,
            "logYAxis": False,
            "truncateXAxis": False,
            "truncateYAxis": False,
        },
        "Bubble size is the number of listings. Expensive and rarely open areas sit top left.",
        ["neighbourhood"],
        ["mean_price", "avg_available_days", "listings"],
    ),
    # ---- Supply & demand ------------------------------------------------------------------
    category_bar(
        "nbh_never_available",
        "Never-available share by neighbourhood",
        NEIGHBOURHOOD,
        "neighbourhood",
        "never_available_share",
        ".0%",
        "Listings with zero open days ahead: inactive, fully booked or blocked by the host.",
    ),
    Chart(
        "nbh_treemap",
        "Where the listings are",
        "treemap_v2",
        NEIGHBOURHOOD,
        {
            **BASE,
            "groupby": ["neighbourhood"],
            "metric": "listings",
            "row_limit": 100,
            "color_scheme": "presetColors",
            "show_labels": True,
            "show_upper_labels": True,
            "label_type": "key_value",
            "number_format": ",d",
        },
        "Listings per neighbourhood in the selected snapshot.",
        ["neighbourhood"],
        ["listings"],
    ),
    Chart(
        "room_type_mix",
        "Listings by room type",
        "pie",
        ROOM_TYPE,
        {
            **BASE,
            "groupby": ["room_type"],
            "metric": "listings",
            "row_limit": 100,
            "sort_by_metric": True,
            "color_scheme": "presetColors",
            "donut": True,
            "innerRadius": 45,
            "outerRadius": 75,
            "show_labels": True,
            "labels_outside": False,
            "label_line": True,
            "label_type": "percent",
            "number_format": ",d",
            "show_legend": True,
            "legendType": "plain",
            "legendOrientation": "right",
            "show_total": True,
        },
        "Entire homes dominate the Amsterdam supply.",
        ["room_type"],
        ["listings"],
    ),
    category_bar(
        "room_type_reviews",
        "Reviews per listing by room type",
        ROOM_TYPE,
        "room_type",
        "reviews_per_listing",
        ",.0f",
        "Lifetime review count per listing: a demand proxy, biased towards older listings.",
    ),
    Chart(
        "room_type_table",
        "Room-type demand signals",
        "table",
        ROOM_TYPE,
        {
            **BASE,
            "query_mode": "aggregate",
            "groupby": ["room_type"],
            "metrics": ["listings", "reviews_per_listing", "never_reviewed_share", "mean_rating"],
            "all_columns": [],
            "percent_metrics": [],
            "order_by_cols": [],
            "timeseries_limit_metric": "listings",
            "order_desc": True,
            "row_limit": 100,
            "server_page_length": 10,
            "include_search": False,
            "show_cell_bars": False,
            "color_pn": False,
            "allow_rearrange_columns": False,
        },
        "Ratings are platform scores out of 5 and cluster near the top of the scale.",
        ["room_type"],
        ["listings", "reviews_per_listing", "never_reviewed_share", "mean_rating"],
    ),
    # ---- Data quality & lineage -----------------------------------------------------------
    Chart(
        "quality_heatmap",
        "Violation rate by rule and snapshot",
        "heatmap_v2",
        QUALITY,
        {
            **BASE,
            "x_axis": "snapshot",
            "groupby": ["rule"],
            "metric": "violation_rate",
            "row_limit": 1000,
            "sort_x_axis": "alpha_asc",
            "sort_y_axis": "alpha_asc",
            "normalize_across": "heatmap",
            "legend_type": "continuous",
            "linear_color_scheme": "oranges",
            "xscale_interval": -1,
            "yscale_interval": -1,
            "left_margin": "auto",
            "bottom_margin": "auto",
            "value_bounds": [None, None],
            "y_axis_format": ".2%",
            "show_legend": True,
            "show_percentage": False,
            "show_values": True,
            "normalized": False,
        },
        "Each cell is the share of bronze rows that broke a silver rule.",
        ["snapshot", "rule"],
        ["violation_rate"],
    ),
    Chart(
        "quality_scorecard",
        "Quality scorecard per snapshot",
        "table",
        QUALITY,
        {
            **BASE,
            "query_mode": "aggregate",
            "groupby": ["snapshot"],
            "metrics": ["rows_evaluated", "violations", "violation_rate", "quarantined"],
            "all_columns": [],
            "percent_metrics": [],
            "order_by_cols": [],
            "timeseries_limit_metric": "rows_evaluated",
            "order_desc": False,
            "row_limit": 100,
            "server_page_length": 10,
            "include_search": False,
            "show_cell_bars": False,
            "color_pn": False,
            "allow_rearrange_columns": False,
            "conditional_formatting": [
                {
                    "column": "violation_rate",
                    "colorScheme": "#EFA1AA",
                    "operator": ">",
                    "targetValue": 0.01,
                }
            ],
        },
        "A row can break several rules, so violations can exceed quarantined rows.",
        ["snapshot"],
        ["rows_evaluated", "violations", "violation_rate", "quarantined"],
    ),
    Chart(
        "freshness",
        "Data freshness: Delta version behind each table",
        "table",
        FRESHNESS,
        {
            **BASE,
            "query_mode": "raw",
            "all_columns": ["table_name", "delta_table", "delta_version", "rows", "exported_at"],
            "order_by_cols": [json.dumps(["table_name", True])],
            "row_limit": 100,
            "server_page_length": 10,
            "include_search": False,
            "table_timestamp_format": "%Y-%m-%d %H:%M:%S",
            "allow_rearrange_columns": False,
        },
        "Rerun the DuckDB export after each gold refresh; this table tells you which Delta "
        "version every chart reads.",
        ["table_name", "delta_table", "delta_version", "rows", "exported_at"],
        [],
    ),
    Chart(
        "lineage",
        "Lineage: every Delta commit and its source version",
        "table",
        LINEAGE,
        {
            **BASE,
            "query_mode": "raw",
            "all_columns": [
                "target_layer",
                "target_table",
                "target_version",
                "committed_at",
                "operation",
                "rows_written",
                "source_table",
                "source_version",
            ],
            "order_by_cols": [json.dumps(["committed_at", True])],
            "row_limit": 1000,
            "server_page_length": 15,
            "include_search": True,
            "table_timestamp_format": "%Y-%m-%d %H:%M",
            "allow_rearrange_columns": False,
        },
        "Read from meta/lineage. A source version is empty for raw files, which are not Delta "
        "tables.",
        [
            "target_layer",
            "target_table",
            "target_version",
            "committed_at",
            "operation",
            "rows_written",
            "source_table",
            "source_version",
        ],
        [],
    ),
]

CHART_BY_KEY = {c.key: c for c in CHARTS}
CHART_IDS = {c.key: i for i, c in enumerate(CHARTS, start=1)}  # placeholder ids, remapped


# --------------------------------------------------------------------------------------------
# Layout
# --------------------------------------------------------------------------------------------

HEADER_MD = """\
## Amsterdam short-term rentals · market monitor

Inside Airbnb listings for Amsterdam, one quarterly snapshot per batch, served from the
**gold layer** of a Delta Lake warehouse. Pick a quarter with the **Snapshot** filter: trend
charts always show every snapshot. Data: [Inside Airbnb](https://insideairbnb.com),
CC BY 4.0.
"""

NOTES_MD = """\
#### How to read these numbers

- **Price** is the nightly *asking* price, published from the 2026-03-19 snapshot onwards.
  Earlier snapshots show a gap, never a zero.
- **Professional host**: a host with 10 or more listings.
- **Availability** counts open calendar days in the next 365; it is not occupancy.
- **Snapshots** are scrapes of different sizes: the 2026-03-19 file holds 6,503 rows
  against about 10,500 for the others, so compare ratios rather than raw counts across it.
"""

QUALITY_MD = """\
#### Silver quality rules

Each bronze row is checked before it is typed into silver. A row that breaks a rule goes to
`silver/listings_quarantine` with the rule's name; it is never silently dropped.

| Rule | Rejects |
|---|---|
| `id_missing` | a row without a listing id |
| `price_unparseable` | a price that is not a number |
| `price_negative` | a price below zero |
| `room_type_missing` | a row without a room type |
| `minimum_nights_missing` | a minimum stay that is missing or below one night |
| `coordinates_out_of_range` | a latitude or longitude that is missing or impossible |
"""

# (tab title, rows); a row is a list of (chart key | markdown name, width, height)
MARKDOWN = {"notes": NOTES_MD, "quality_rules": QUALITY_MD}
TABS: list[tuple[str, list[list[tuple[str, int, int]]]]] = [
    (
        "Market overview",
        [
            [
                ("kpi_listings", 2, 28),
                ("kpi_hosts", 2, 28),
                ("kpi_pro_share", 2, 28),
                ("kpi_mean_price", 2, 28),
                ("kpi_licence", 2, 28),
                ("kpi_never_available", 2, 28),
            ],
            [("supply_trend", 6, 55), ("structure_trend", 6, 55)],
            [("price_trend", 6, 50), ("availability_mix", 6, 50)],
            [("md:notes", 12, 30)],
        ],
    ),
    (
        "Neighbourhoods",
        [
            [("nbh_median_price", 5, 95), ("nbh_scorecard", 7, 95)],
            [("nbh_price_heatmap", 7, 100), ("nbh_price_vs_availability", 5, 100)],
        ],
    ),
    (
        "Supply & demand",
        [
            [("nbh_never_available", 6, 95), ("nbh_treemap", 6, 95)],
            [("room_type_mix", 4, 60), ("room_type_reviews", 4, 60), ("room_type_table", 4, 60)],
        ],
    ),
    (
        "Data quality & lineage",
        [
            [("md:quality_rules", 4, 60), ("quality_heatmap", 8, 60)],
            [("quality_scorecard", 6, 45), ("freshness", 6, 45)],
            [("lineage", 12, 75)],
        ],
    ),
]


def build_position() -> dict[str, Any]:
    bg = {"background": "BACKGROUND_TRANSPARENT"}
    pos: dict[str, Any] = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"], "parents": []},
        "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": TITLE}},
        "GRID_ID": {
            "id": "GRID_ID",
            "type": "GRID",
            "children": ["ROW-header", "TABS-main"],
            "parents": ["ROOT_ID"],
        },
        "ROW-header": {
            "id": "ROW-header",
            "type": "ROW",
            "children": ["MARKDOWN-header"],
            "parents": ["ROOT_ID", "GRID_ID"],
            "meta": bg,
        },
        "MARKDOWN-header": {
            "id": "MARKDOWN-header",
            "type": "MARKDOWN",
            "children": [],
            "parents": ["ROOT_ID", "GRID_ID", "ROW-header"],
            "meta": {"width": 12, "height": 15, "code": HEADER_MD},
        },
        "TABS-main": {
            "id": "TABS-main",
            "type": "TABS",
            "children": [],
            "parents": ["ROOT_ID", "GRID_ID"],
            "meta": {},
        },
    }
    for t, (tab_title, rows) in enumerate(TABS):
        tab_id = f"TAB-{t}"
        tab_parents = ["ROOT_ID", "GRID_ID", "TABS-main"]
        pos["TABS-main"]["children"].append(tab_id)
        pos[tab_id] = {
            "id": tab_id,
            "type": "TAB",
            "children": [],
            "parents": tab_parents,
            "meta": {"text": tab_title, "defaultText": "Tab title", "placeholder": "Tab title"},
        }
        for r, row in enumerate(rows):
            row_id = f"ROW-{t}-{r}"
            row_parents = [*tab_parents, tab_id]
            pos[tab_id]["children"].append(row_id)
            pos[row_id] = {
                "id": row_id,
                "type": "ROW",
                "children": [],
                "parents": row_parents,
                "meta": bg,
            }
            for item, width, height in row:
                parents = [*row_parents, row_id]
                if item.startswith("md:"):
                    node_id = f"MARKDOWN-{item[3:]}"
                    node = {
                        "id": node_id,
                        "type": "MARKDOWN",
                        "children": [],
                        "parents": parents,
                        "meta": {"width": width, "height": height, "code": MARKDOWN[item[3:]]},
                    }
                else:
                    chart = CHART_BY_KEY[item]
                    node_id = f"CHART-{chart.key}"
                    node = {
                        "id": node_id,
                        "type": "CHART",
                        "children": [],
                        "parents": parents,
                        "meta": {
                            "chartId": CHART_IDS[chart.key],
                            "uuid": chart.uuid,
                            "sliceName": chart.title,
                            "width": width,
                            "height": height,
                        },
                    }
                pos[row_id]["children"].append(node_id)
                pos[node_id] = node
    return pos


def placed_chart_keys() -> list[str]:
    return [item for _, rows in TABS for row in rows for item, _, _ in row if ":" not in item]


# --------------------------------------------------------------------------------------------
# Native filters
# --------------------------------------------------------------------------------------------

# Charts that show every snapshot on purpose, or that have no snapshot column.
NOT_PER_SNAPSHOT = {
    "kpi_listings",
    "kpi_hosts",
    "kpi_pro_share",
    "kpi_mean_price",
    "kpi_licence",
    "kpi_never_available",
    "supply_trend",
    "structure_trend",
    "price_trend",
    "availability_mix",
    "nbh_price_heatmap",
    "quality_heatmap",
    "quality_scorecard",
    "freshness",
    "lineage",
}


@dataclass
class NativeFilter:
    key: str
    name: str
    dataset: Dataset
    column: str
    description: str
    applies_to: list[str]
    multi: bool
    latest_first: bool = False


FILTERS = [
    NativeFilter(
        "snapshot",
        "Snapshot",
        MARKET,
        "snapshot",
        "Quarter shown by the per-snapshot charts. Defaults to the latest batch.",
        [c.key for c in CHARTS if c.key not in NOT_PER_SNAPSHOT],
        multi=False,
        latest_first=True,
    ),
    NativeFilter(
        "neighbourhood",
        "Neighbourhood",
        NEIGHBOURHOOD,
        "neighbourhood",
        "Restrict the neighbourhood charts to one or more areas.",
        [
            "nbh_median_price",
            "nbh_scorecard",
            "nbh_price_heatmap",
            "nbh_price_vs_availability",
            "nbh_never_available",
            "nbh_treemap",
        ],
        multi=True,
    ),
    NativeFilter(
        "room_type",
        "Room type",
        ROOM_TYPE,
        "room_type",
        "Restrict the room-type charts.",
        ["room_type_mix", "room_type_reviews", "room_type_table"],
        multi=True,
    ),
]


def native_filter_config() -> list[dict[str, Any]]:
    config = []
    for f in FILTERS:
        excluded = [CHART_IDS[c.key] for c in CHARTS if c.key not in f.applies_to]
        config.append(
            {
                "id": f"NATIVE_FILTER-{f.key}",
                "name": f.name,
                "filterType": "filter_select",
                "type": "NATIVE_FILTER",
                "description": f.description,
                "targets": [{"datasetUuid": f.dataset.uuid, "column": {"name": f.column}}],
                "controlValues": {
                    "enableEmptyFilter": f.latest_first,
                    "defaultToFirstItem": f.latest_first,
                    "multiSelect": f.multi,
                    "searchAllOptions": False,
                    "inverseSelection": False,
                    "sortAscending": not f.latest_first,
                },
                "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
                "cascadeParentIds": [],
                "requiredFirst": f.latest_first,
                "scope": {"rootPath": ["ROOT_ID"], "excluded": excluded},
            }
        )
    return config


CSS = """
.dashboard-markdown h2 { font-size: 22px; font-weight: 700; margin: 4px 0 6px; }
.dashboard-markdown h4 { font-size: 15px; font-weight: 600; margin: 0 0 8px; }
.dashboard-markdown p, .dashboard-markdown li { font-size: 13px; line-height: 1.55; }
.dashboard-markdown table { font-size: 12px; border-collapse: collapse; width: 100%; }
.dashboard-markdown td, .dashboard-markdown th {
    padding: 3px 8px; border-bottom: 1px solid #e5e7eb;
}
.header-title { font-weight: 700; }
"""


# --------------------------------------------------------------------------------------------
# Bundle
# --------------------------------------------------------------------------------------------


def describe(duckdb_path: Path) -> dict[str, list[tuple[str, str]]]:
    """Column names and DuckDB types of every dataset, read from the exported file."""
    import duckdb  # noqa: PLC0415 - only needed when a real file is introspected

    con = duckdb.connect(str(duckdb_path), read_only=True)
    try:
        out = {}
        for ds in DATASETS:
            sql = ds.sql or f"SELECT * FROM {ds.name}"
            rows = con.sql(f"DESCRIBE {sql}").fetchall()
            out[ds.name] = [(row[0], row[1]) for row in rows]
        return out
    finally:
        con.close()


def dataset_yaml(ds: Dataset, columns: list[tuple[str, str]]) -> dict[str, Any]:
    temporal = ("DATE", "TIMESTAMP")
    return {
        "table_name": ds.name,
        "main_dttm_col": ds.main_dttm_col,
        "description": ds.description,
        "default_endpoint": None,
        "offset": 0,
        "cache_timeout": None,
        "schema": "main",
        "sql": ds.sql.strip() if ds.sql else None,
        "params": None,
        "template_params": None,
        "filter_select_enabled": True,
        "fetch_values_predicate": None,
        "extra": {"certification": {"certified_by": CERTIFIED_BY, "details": ds.description}},
        "normalize_columns": False,
        "always_filter_main_dttm": False,
        "uuid": ds.uuid,
        "metrics": [
            {
                "metric_name": m.name,
                "verbose_name": m.label,
                "metric_type": None,
                "expression": m.expression,
                "description": m.description,
                "d3format": m.d3format,
                "currency": m.currency,
                "extra": {},
                "warning_text": None,
            }
            for m in ds.metrics
        ],
        "columns": [
            {
                "column_name": name,
                "verbose_name": ds.labels.get(name),
                "is_dttm": dtype.startswith(temporal),
                "is_active": True,
                "type": dtype,
                "groupby": True,
                "filterable": True,
                "expression": None,
                "description": None,
                "python_date_format": None,
                "extra": {},
            }
            for name, dtype in columns
        ],
        "version": VERSION,
        "database_uuid": stable_uuid("database", DATABASE_NAME),
    }


def chart_yaml(chart: Chart) -> dict[str, Any]:
    params = {"viz_type": chart.viz_type, **chart.params}
    return {
        "slice_name": chart.title,
        "description": chart.description or None,
        "certified_by": None,
        "certification_details": None,
        "viz_type": chart.viz_type,
        "params": params,
        "query_context": None,
        "cache_timeout": None,
        "uuid": chart.uuid,
        "version": VERSION,
        "dataset_uuid": chart.dataset.uuid,
    }


def dashboard_yaml() -> dict[str, Any]:
    return {
        "dashboard_title": TITLE,
        "description": None,
        "css": CSS,
        "slug": SLUG,
        "certified_by": CERTIFIED_BY,
        "certification_details": "Built from the gold Delta tables through lake.duckdb.",
        "published": True,
        "uuid": stable_uuid("dashboard", SLUG),
        "position": build_position(),
        "metadata": {
            "color_scheme": "presetColors",
            "label_colors": {},
            "shared_label_colors": [],
            "color_scheme_domain": [],
            "cross_filters_enabled": False,
            "refresh_frequency": 0,
            "timed_refresh_immune_slices": [],
            "expanded_slices": {},
            "default_filters": "{}",
            "chart_configuration": {},
            "native_filter_configuration": native_filter_config(),
        },
        "version": VERSION,
    }


def database_yaml() -> dict[str, Any]:
    return {
        "database_name": DATABASE_NAME,
        "sqlalchemy_uri": DATABASE_URI,
        "cache_timeout": None,
        "expose_in_sqllab": True,
        "allow_run_async": False,
        "allow_ctas": False,
        "allow_cvas": False,
        "allow_dml": False,
        "allow_csv_upload": False,
        "extra": {
            "allows_virtual_table_explore": True,
            "metadata_params": {},
            "engine_params": {},
            "schemas_allowed_for_csv_upload": [],
        },
        "uuid": stable_uuid("database", DATABASE_NAME),
        "version": VERSION,
    }


def build_bundle(columns: dict[str, list[tuple[str, str]]], out: Path) -> Path:
    root = "market_monitor"
    files: dict[str, dict[str, Any]] = {
        "metadata.yaml": {
            "version": VERSION,
            "type": "Dashboard",
            "timestamp": datetime.now(UTC).isoformat(),
        },
        "databases/lake.yaml": database_yaml(),
        "dashboards/market_monitor.yaml": dashboard_yaml(),
    }
    for ds in DATASETS:
        files[f"datasets/lake/{ds.name}.yaml"] = dataset_yaml(ds, columns[ds.name])
    for chart in CHARTS:
        files[f"charts/{chart.key}.yaml"] = chart_yaml(chart)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, content in files.items():
            bundle.writestr(f"{root}/{name}", json.dumps(content, indent=2, ensure_ascii=False))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--duckdb", type=Path, required=True, help="exported lake.duckdb")
    parser.add_argument("--out", type=Path, default=Path("market_monitor.zip"))
    args = parser.parse_args()
    path = build_bundle(describe(args.duckdb), args.out)
    print(f"{path}: {len(DATASETS)} datasets, {len(CHARTS)} charts, {len(FILTERS)} filters")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
