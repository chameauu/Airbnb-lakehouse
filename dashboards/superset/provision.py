"""Load the dashboard bundle into Superset, overwriting what an earlier start imported.

`superset import-dashboards` creates the dashboard's datasets and charts only when they do not
exist yet: a chart edited in dashboard.py would never reach a running install. This step imports
the same bundle as datasets, then charts, then the dashboard, each in overwrite mode, so the
definition in dashboard.py is always what Superset serves.

It then links each native filter to its charts. Superset 6 applies a filter only to the charts
listed in its `chartsInScope`, and the importer remaps chart ids in `scope.excluded` but not in
`chartsInScope`; both lists are rewritten here from the ids Superset assigned, matched by UUID.

Run inside the Superset container:
    python /app/dashboards/provision.py /tmp/market_monitor.zip admin
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).parent))

import dashboard as spec  # noqa: E402


def tab_of(position: dict, node_id: str) -> str | None:
    for parent in reversed(position[node_id].get("parents", [])):
        if parent.startswith("TAB-"):
            return parent
    return None


def subset(contents: dict[str, str], prefixes: tuple[str, ...]) -> dict[str, str]:
    """The files for one import command, with a metadata file that declares no type."""
    picked = {k: v for k, v in contents.items() if k.startswith(prefixes)}
    meta = json.loads(contents["metadata.yaml"])
    meta.pop("type", None)
    picked["metadata.yaml"] = json.dumps(meta)
    return picked


def link_filters(db, dash) -> None:  # noqa: ANN001 - Superset objects
    ids = {str(chart.uuid): chart.id for chart in dash.slices}
    missing = [c.key for c in spec.CHARTS if c.uuid not in ids]
    if missing:
        raise SystemExit(f"charts missing from the dashboard: {missing}")
    position = json.loads(dash.position_json)
    metadata = json.loads(dash.json_metadata)
    by_id = {f"NATIVE_FILTER-{f.key}": f for f in spec.FILTERS}
    for config in metadata["native_filter_configuration"]:
        f = by_id[config["id"]]
        in_scope = [ids[spec.CHART_BY_KEY[key].uuid] for key in f.applies_to]
        config["chartsInScope"] = in_scope
        config["scope"]["excluded"] = sorted(set(ids.values()) - set(in_scope))
        config["tabsInScope"] = sorted(
            {tab_of(position, f"CHART-{key}") for key in f.applies_to} - {None}
        )
        print(f"[ok] filter {f.name:14} -> {len(in_scope)} charts")
    dash.json_metadata = json.dumps(metadata)
    db.session.commit()


def main(bundle: str, username: str) -> int:
    from flask import g  # noqa: PLC0415
    from superset.app import create_app  # noqa: PLC0415

    app = create_app()
    with app.app_context():
        from superset import db, security_manager  # noqa: PLC0415
        from superset.commands.chart.importers.dispatcher import (  # noqa: PLC0415
            ImportChartsCommand,
        )
        from superset.commands.dashboard.importers.dispatcher import (  # noqa: PLC0415
            ImportDashboardsCommand,
        )
        from superset.commands.dataset.importers.dispatcher import (  # noqa: PLC0415
            ImportDatasetsCommand,
        )
        from superset.commands.importers.v1.utils import (  # noqa: PLC0415
            get_contents_from_bundle,
        )
        from superset.models.dashboard import Dashboard  # noqa: PLC0415

        g.user = security_manager.find_user(username=username)
        with ZipFile(bundle) as zf:
            contents = get_contents_from_bundle(zf)

        ImportDatasetsCommand(subset(contents, ("databases/", "datasets/")), overwrite=True).run()
        print(f"[ok] {len(spec.DATASETS)} datasets")
        ImportChartsCommand(
            subset(contents, ("databases/", "datasets/", "charts/")), overwrite=True
        ).run()
        print(f"[ok] {len(spec.CHARTS)} charts")
        ImportDashboardsCommand(contents, overwrite=True).run()
        dash = db.session.query(Dashboard).filter_by(slug=spec.SLUG).one()
        print(f"[ok] dashboard '{dash.dashboard_title}' (id {dash.id})")
        link_filters(db, dash)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "admin"))
