"""Stage 0 — freeze the source snapshots.

Downloads listings.csv.gz and reviews.csv.gz for every Amsterdam snapshot,
records bytes + sha256 in manifest.csv, and never re-downloads a file that
already matches its recorded hash.

Whitelist note: Inside Airbnb's archive is a rolling 12-month window, so this
is the only irreversible step in the project.

Run: uv run python scripts/freeze_source.py
"""

from __future__ import annotations

import csv
import hashlib
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://data.insideairbnb.com/the-netherlands/north-holland/amsterdam/{date}/data/{file}"
SNAPSHOTS = ["2025-12-12", "2026-03-19", "2026-06-15", "2026-09-16"]
FILES = ["listings.csv.gz", "reviews.csv.gz"]

ROOT = Path("data/frozen")
MANIFEST = Path("data/manifest.csv")
UA = "airbnb-lakehouse/0.1 (academic project)"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_manifest() -> dict[tuple[str, str], dict[str, str]]:
    if not MANIFEST.exists():
        return {}
    with MANIFEST.open(newline="") as fh:
        return {(r["snapshot"], r["file"]): r for r in csv.DictReader(fh)}


def write_manifest(rows: dict[tuple[str, str], dict[str, str]]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    fields = ["snapshot", "file", "url", "retrieved_at", "bytes", "sha256"]
    with MANIFEST.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for key in sorted(rows):
            w.writerow({k: rows[key][k] for k in fields})


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    started = time.time()
    with urllib.request.urlopen(req, timeout=180) as resp, tmp.open("wb") as out:
        total = int(resp.headers.get("content-length") or 0)
        done = 0
        while chunk := resp.read(1 << 20):
            out.write(chunk)
            done += len(chunk)
    tmp.replace(dest)
    print(
        f"    {done / 1e6:.1f} MB in {time.time() - started:.1f}s "
        f"(server said {total / 1e6:.1f} MB)"
    )


def main() -> int:
    manifest = read_manifest()
    failures = 0

    for snap in SNAPSHOTS:
        for name in FILES:
            dest = ROOT / snap / name
            key = (snap, name)
            expected = manifest.get(key, {}).get("sha256")

            if dest.exists() and expected and sha256_of(dest) == expected:
                print(f"[skip] {snap}/{name} already frozen and verified")
                continue

            url = BASE.format(date=snap, file=name)
            print(f"[fetch] {snap}/{name}")
            try:
                download(url, dest)
            except Exception as exc:
                failures += 1
                print(f"[FAIL] {snap}/{name}: {type(exc).__name__}: {exc}")
                continue

            manifest[key] = {
                "snapshot": snap,
                "file": name,
                "url": url,
                "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "bytes": str(dest.stat().st_size),
                "sha256": sha256_of(dest),
            }
            write_manifest(manifest)
            digest = manifest[key]["sha256"][:16]
            print(f"[ok]    {snap}/{name} {manifest[key]['bytes']} B sha256={digest}…")

    write_manifest(manifest)
    print(f"\nmanifest: {MANIFEST} ({len(manifest)} entries)")
    for (snap, name), row in sorted(manifest.items()):
        print(f"  {snap}  {name:16}  {int(row['bytes']) / 1e6:8.1f} MB  {row['sha256'][:12]}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
