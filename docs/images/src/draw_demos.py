"""Draw one before -> after picture per demo, from the files the demos saved in `assets/`.

Every number is read from `assets/<demo>/*.txt`, so rerunning the demos then this script
updates the pictures. Writes `docs/images/demos/<demo>.<lang>.svg`; with `--png`, renders
each one to PNG with headless Firefox and keeps only the PNG. Uses the same drawing helpers
as the architecture diagram, and only the standard library.

Run from the repository root:
    uv run python docs/images/src/draw_demos.py --png
"""

from __future__ import annotations

import base64
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import draw_architecture as sketch  # noqa: E402  (same hand-drawn primitives as the diagram)

ROOT = HERE.parents[2]
ASSETS = ROOT / "assets"
OUT = ROOT / "docs" / "images" / "demos"
W, H = 1500, 600
SCALE = 1.5
MARGIN = 40
PANEL_Y, PANEL_H = 84, 365

# Text colours; each panel colour also has a hatched fill, the way the diagram fills its boxes.
INK, MUTED = sketch.INK, "#495057"
BEFORE, STEP, AFTER, BAD, ACCENT = "#495057", "#d9480f", "#2b8a3e", sketch.RED, "#e8590c"
FILL = {
    BEFORE: sketch.SILVER,
    STEP: sketch.BRONZE,
    AFTER: sketch.GREEN,
    INK: sketch.VIOLET,
    BAD: "#ffa8a8",
}
FONT = "Virgil"
MONO = "Virgil"

LANG = "fr"


def t(fr: str, en: str) -> str:
    return fr if LANG == "fr" else en


# --------------------------------------------------------------------------- evidence


def read(demo: str, name: str) -> str:
    return (ASSETS / demo / name).read_text(encoding="utf-8")


def field(text: str, pattern: str) -> str:
    match = re.search(pattern, text, re.MULTILINE)
    if not match:
        raise SystemExit(f"pattern not found in evidence: {pattern!r}")
    return match.group(1)


def num(value: float | int | str, decimals: int = 0) -> str:
    """Format a number the way the reader's language writes it."""
    text = f"{float(value):,.{decimals}f}"
    if LANG == "fr":
        text = text.replace(",", " ").replace(".", ",")
    return text


def eur(value: float | str) -> str:
    return f"{num(value, 2)} €" if LANG == "fr" else f"{num(value, 2)} EUR"


def mb(byte_count: str) -> str:
    return f"{num(int(byte_count.replace(',', '')) / 1e6, 1)} {t('Mo', 'MB')}"


# --------------------------------------------------------------------------- drawing
# Every helper draws into `sketch.parts`, like the architecture diagram, and returns "" so the
# demo builders can keep concatenating their pieces in reading order.


def fit(graphic_h: float, max_lines: int, width: float = 1500) -> None:
    """Start a new picture, sized to the tallest panel of the current demo."""
    global PANEL_H, H, W
    W = width
    sketch.parts.clear()
    sketch.rng.seed(7)
    PANEL_H = 128 + graphic_h + 34 + 30 * max_lines + 6
    H = PANEL_Y + PANEL_H + 104


def text(x, y, s, size=20, weight="normal", fill=INK, anchor="start", font=FONT) -> str:
    sketch.parts.append(
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="{font}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(s)}</text>'
    )
    return ""


Graphic = Callable[[float, float, float], None]


def panel(x, w, head, color, big, lines, graphic: Graphic | None = None, gh=0) -> str:
    y = PANEL_Y
    sketch.rect(x, y, w, 52, fill=FILL[color], width=0.01)
    sketch.rect(x, y, w, PANEL_H)
    sketch.line(x, y + 52, x + w, y + 52)
    text(x + w / 2, y + 35, head, 23, "bold", INK, "middle")
    size = 40 if len(big) <= 15 else 31
    text(x + w / 2, y + 110, big, size, "bold", color, "middle")
    cy = y + 132
    if graphic:
        graphic(x + 26, cy, w - 52)
        cy += gh
    cy += 34
    for line in lines:
        style = {}
        if isinstance(line, tuple):
            line, style = line
        text(
            x + w / 2,
            cy,
            line,
            style.get("size", 20) + 1,
            style.get("weight", "normal"),
            style.get("fill", MUTED),
            "middle",
        )
        cy += 30
    return ""


def arrow(x1, x2, labels, below=(), color=INK) -> str:
    y = PANEL_Y + PANEL_H / 2
    mid = (x1 + x2) / 2
    label_colour = BAD if color == BAD else sketch.RED
    sketch.arrow(x1 + 12, y, x2 - 12, y, color=color, width=2.6)
    for i, label in enumerate(labels):
        text(mid, y - 18 - 25 * (len(labels) - 1 - i), label, 20, "bold", label_colour, "middle")
    for i, label in enumerate(below):
        text(mid, y + 36 + 25 * i, label, 20, "bold", label_colour, "middle")
    return ""


def layout(n: int, gap: float) -> tuple[list[float], float]:
    w = (W - 2 * MARGIN - (n - 1) * gap) / n
    return [MARGIN + i * (w + gap) for i in range(n)], w


def stripes(total: int, highlight: int) -> Graphic:
    """One hand-drawn stroke per column; the new ones in orange."""

    def draw(x, y, w):
        step = w / total
        for i in range(total):
            colour = ACCENT if i >= total - highlight else "#adb5bd"
            cx = x + i * step + step / 2
            sketch.line(
                cx, y, cx, y + 56, colour, width=2.4 if i >= total - highlight else 1.8, passes=1
            )

    return draw


def squares(count: int, size: float, per_row: int, lit: int | None = None) -> Graphic:
    """One hatched box per data file; with `lit`, green means read by the filter."""

    def draw(x, y, w):
        gap = size * 0.3
        row_w = per_row * size + (per_row - 1) * gap
        x0 = x + (w - row_w) / 2
        for i in range(count):
            r, c = divmod(i, per_row)
            bx, by = x0 + c * (size + gap), y + r * (size + gap)
            if size < 30:  # many tiny files: one light pen pass each, or the grid turns black
                d = (
                    sketch.line_d(bx, by, bx + size, by, 0.6)
                    + " "
                    + " ".join(
                        sketch.line_d(*seg, 0.6).replace("M", "L", 1)
                        for seg in (
                            (bx + size, by, bx + size, by + size),
                            (bx + size, by + size, bx, by + size),
                            (bx, by + size, bx, by),
                        )
                    )
                )
                sketch.parts.append(
                    f'<path d="{d}" fill="#dee2e6" stroke="{INK}" '
                    f'stroke-width="1" stroke-linejoin="round"/>'
                )
                continue
            colour = "#adb5bd" if lit is None else (sketch.GREEN if i < lit else None)
            if colour:
                shape = f'<rect x="{bx}" y="{by}" width="{size}" height="{size}"/>'
                sketch.hachure(shape, bx, by, size, size, colour, gap=max(size / 5, 3), width=1.4)
            sketch.rect(bx, by, size, size, width=1.4 if size < 30 else 2.2)

    return draw


def frame(title: str, question: str, body: str, footer: str) -> str:
    # The README section already carries the demo's title, so the picture starts at the question.
    text(MARGIN, 50, question, 26, fill=sketch.RED)
    sketch.rect(MARGIN, H - 74, W - 2 * MARGIN, 50, dash="9 8")
    text(W / 2, H - 41, footer, 23, "bold", INK, "middle")
    font = base64.b64encode((HERE / "fonts" / "Virgil.woff2").read_bytes()).decode()
    style = (
        "<style>@font-face{font-family:'Virgil';"
        f"src:url(data:font/woff2;base64,{font}) format('woff2');}}</style>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * SCALE:.0f}" '
        f'height="{H * SCALE:.0f}" viewBox="0 0 {W} {H}">{style}'
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>{"".join(sketch.parts)}</svg>'
    )


# --------------------------------------------------------------------------- the six demos


def demo1() -> str:
    d = "demo1_schema_evolution"
    before, after = read(d, "before.txt"), read(d, "after.txt")
    c0, c1 = int(field(before, r"^columns\s+:\s+(\d+)")), int(field(after, r"^columns\s+:\s+(\d+)"))
    added = int(field(after, r"^added\s+:\s+(\d+)"))
    rows, nulls, zeros = re.search(
        r"^\s+2025-12-12\s+(\d+)\s+\d+\s+(\d+)\s+(\d+)", after, re.MULTILINE
    ).groups()
    fit(56, 2)
    (xa, xb), w = layout(2, 270)
    body = (
        panel(
            xa,
            w,
            t("AVANT · version 0", "BEFORE · version 0"),
            BEFORE,
            t(f"{c0} colonnes", f"{c0} columns"),
            [
                t(
                    "lot 2025-12-12, toutes les colonnes en texte",
                    "batch 2025-12-12, every column as text",
                )
            ],
            stripes(c0, 0),
            56,
        )
        + arrow(
            xa + w, xb, [t("ajout du lot", "append batch"), "2026-03-19"], ['schema_mode="merge"']
        )
        + panel(
            xb,
            w,
            t("APRÈS · version 3", "AFTER · version 3"),
            AFTER,
            t(f"{c1} colonnes", f"{c1} columns"),
            [
                (
                    t(f"+ {added} colonnes price_quote_*", f"+ {added} price_quote_* columns"),
                    {"fill": ACCENT, "weight": "bold"},
                ),
                t(
                    f"lot 2025-12-12 : {num(nulls)} NULL sur {num(rows)}, {zeros} zéro",
                    f"batch 2025-12-12: {num(nulls)} NULL of {num(rows)}, {zeros} zeros",
                ),
            ],
            stripes(c1, added),
            56,
        )
    )
    return frame(
        t("Démo 1 — Évolution de schéma", "Demo 1 — Schema evolution"),
        t(
            "Que se passe-t-il quand la source ajoute des colonnes ?",
            "What happens when the source adds columns?",
        ),
        body,
        t(
            "Les anciens lots ne sont pas réécrits : une mesure absente vaut NULL, jamais 0.",
            "Older batches are not rewritten: a missing measurement is NULL, never 0.",
        ),
    )


def demo2() -> str:
    d = "demo2_merge_audit"
    before, bronze, merge, after = (
        read(d, f) for f in ("before.txt", "bronze.txt", "merge.txt", "after.txt")
    )
    n0, n1 = field(before, r"^listings\s+(\d+)"), field(after, r"^listings\s+(\d+)")
    t0, t1 = field(before, r"^total asking\s+([\d.]+)"), field(after, r"^total asking\s+([\d.]+)")
    delta, expected = re.search(
        r"^delta total\s+\+([\d.]+) EUR \(expected \+([\d.]+)\)", after, re.MULTILINE
    ).groups()
    tt = field(after, r"time travel to v0: total asking ([\d.]+)")
    rows = field(bronze, r"^rows\s+(\d+)")
    batch = field(bronze, r"^_batch_id\s+(\S+)")
    upd, ins = field(merge, r"^updated\s+(\d+)"), field(merge, r"^inserted\s+(\d+)")
    fit(0, 3)
    (xa, xb, xc), w = layout(3, 120)
    body = (
        panel(
            xa,
            w,
            t("AVANT · silver v0", "BEFORE · silver v0"),
            BEFORE,
            eur(t0),
            [
                t("total des prix demandés", "total asking price"),
                t(f"{num(n0)} annonces", f"{num(n0)} listings"),
            ],
        )
        + arrow(xa + w, xb, [t("correction", "correction")])
        + panel(
            xb,
            w,
            "BRONZE · v0 → v1",
            STEP,
            t(f"{rows} lignes", f"{rows} rows"),
            [
                t("5 prix corrigés, 1 annonce oubliée", "5 fixed prices, 1 missed listing"),
                t("arrivées en texte, comme la source", "arrive as text, like the source"),
                (batch, {"font": MONO, "size": 14}),
            ],
        )
        + arrow(
            xb + w,
            xc,
            ["MERGE"],
            [t(f"{upd} maj", f"{upd} upd"), t(f"{ins} insert.", f"{ins} ins")],
        )
        + panel(
            xc,
            w,
            t("APRÈS · silver v1", "AFTER · silver v1"),
            AFTER,
            eur(t1),
            [
                (
                    t(
                        f"+{num(delta, 2)} € (attendu +{num(expected, 2)} €)",
                        f"+{num(delta, 2)} EUR (expected +{num(expected, 2)})",
                    ),
                    {"fill": AFTER, "weight": "bold"},
                ),
                t(f"{num(n1)} annonces", f"{num(n1)} listings"),
            ],
        )
    )
    return frame(
        t("Démo 2 — MERGE et audit", "Demo 2 — MERGE and audit"),
        t(
            "Comment corriger des données publiées sans perdre la trace ?",
            "How do you correct published data without losing the trace?",
        ),
        body,
        t(
            f"Voyage dans le temps vers v0 : {eur(tt)}. L'ancienne version reste lisible.",
            f"Time travel to v0: {eur(tt)}. The old version stays readable.",
        ),
    )


def demo3() -> str:
    d = "demo3_erasure"
    before, deleted, tt, purged, reg, guard = (
        read(d, f)
        for f in (
            "before.txt",
            "deleted.txt",
            "time_travel.txt",
            "purged.txt",
            "register.txt",
            "reingest_guard.txt",
        )
    )
    b_rows = [int(x) for x in re.findall(r"^subject rows\s+(\d+)", before, re.MULTILINE)]
    v0 = field(before, r"^version\s+(\d+)")
    v1 = field(deleted, r"^version\s+\d+ -> (\d+)")
    now = sum(int(x) for x in re.findall(r"^subject rows now\s+(\d+)", deleted, re.MULTILINE))
    old = sum(int(x) for x in re.findall(r"^subject rows\s+(\d+)", tt, re.MULTILINE))
    files = [int(x) for x in re.findall(r"^files removed\s+(\d+)", purged, re.MULTILINE)]
    entries = field(reg, r"^entries for this subject\s+(\d+)")
    src, kept = (
        field(guard, r"^rows still in the source\s+(\d+)"),
        field(guard, r"^rows surviving the guard\s+(\d+)"),
    )
    fit(0, 2, 1680)
    (xa, xb, xc, xd), w = layout(4, 120)
    body = (
        panel(
            xa,
            w,
            t(f"AVANT · v{v0}", f"BEFORE · v{v0}"),
            BEFORE,
            t(f"{sum(b_rows)} lignes", f"{sum(b_rows)} rows"),
            [
                f"bronze : {b_rows[0]}" if LANG == "fr" else f"bronze: {b_rows[0]}",
                f"silver : {b_rows[1]}" if LANG == "fr" else f"silver: {b_rows[1]}",
            ],
        )
        + arrow(xa + w, xb, ["DELETE"])
        + panel(
            xb,
            w,
            f"DELETE · v{v1}",
            STEP,
            t(f"{now} ligne", f"{now} rows"),
            [
                t("dans la version courante", "in the current version"),
                (
                    t(f"mais v{v0} montre encore {old}", f"but v{v0} still shows {old}"),
                    {"fill": BAD, "weight": "bold"},
                ),
            ],
        )
        + arrow(xb + w, xc, ["VACUUM"])
        + panel(
            xc,
            w,
            "VACUUM",
            AFTER,
            t(f"v{v0} illisible", f"v{v0} unreadable"),
            [
                t(
                    f"{files[0]} + {files[1]} fichiers supprimés",
                    f"{files[0]} + {files[1]} files removed",
                ),
                ("FileNotFoundError", {"font": MONO, "size": 14}),
            ],
        )
        + arrow(xc + w, xd, [""])
        + panel(
            xd,
            w,
            t("REGISTRE", "REGISTER"),
            INK,
            t(f"{entries} entrée", f"{entries} entry"),
            [
                t("un hash salé, aucun nom", "a salted hash, no name"),
                t(f"réingestion : {src} → {kept} ligne", f"re-ingest: {src} → {kept} rows"),
            ],
        )
    )
    return frame(
        t("Démo 3 — Effacement RGPD", "Demo 3 — GDPR erasure"),
        t(
            "Peut-on vraiment effacer une personne d'une table qui garde l'historique ?",
            "Can a person really be erased from a table that keeps history?",
        ),
        body,
        t(
            "DELETE cache la personne, VACUUM l'efface de l'historique, le registre "
            "l'empêche de revenir.",
            "DELETE hides the person, VACUUM erases the history, the register keeps them out.",
        ),
    )


def demo4() -> str:
    d = "demo4_constraint_atomicity"
    before, after, error = (read(d, f) for f in ("before.txt", "after.txt", "error.txt"))
    v0, r0 = re.search(r"version=(\d+) rows=(\d+)", before).groups()
    v1, r1 = re.search(r"version=(\d+) rows=(\d+)", after).groups()
    rule = field(before, r"'(price_eur >= 0)'")
    bad = field(error, r"^\|\s*\d+\s*\|\s*(-?\d+)\s*\|")
    fit(0, 2)
    (xa, xb), w = layout(2, 220)
    body = (
        panel(
            xa,
            w,
            t(f"AVANT · version {v0}", f"BEFORE · version {v0}"),
            BEFORE,
            t(f"{r0} lignes", f"{r0} rows"),
            [
                t("contrainte de la table :", "table constraint:"),
                (rule, {"font": MONO, "fill": INK, "weight": "bold"}),
            ],
        )
        + arrow(
            xa + w,
            xb,
            [t("écriture", "write"), f"price_eur = {bad}"],
            [t("✗ rejetée", "✗ rejected")],
            color=BAD,
        )
        + panel(
            xb,
            w,
            t(f"APRÈS · version {v1}", f"AFTER · version {v1}"),
            AFTER,
            t(f"{r1} lignes", f"{r1} rows"),
            [
                (
                    t("version et lignes inchangées", "version and rows unchanged"),
                    {"fill": AFTER, "weight": "bold"},
                ),
                t("aucun fichier écrit", "no file written"),
            ],
        )
    )
    return frame(
        t("Démo 4 — Contraintes et atomicité", "Demo 4 — Constraints and atomicity"),
        t(
            "Une écriture invalide peut-elle laisser la table à moitié modifiée ?",
            "Can an invalid write leave the table half-modified?",
        ),
        body,
        t(
            "L'écriture est atomique : tout ou rien. La table n'a jamais été à moitié modifiée.",
            "The write is atomic: all or nothing. The table was never half-modified.",
        ),
    )


def demo5() -> str:
    hist = read("demo5_transaction_history", "history.txt")
    versions = re.findall(
        r"^version (\d+)\n\s+operation\s+:\s+(\S+)\n\s+timestamp\s+:\s+(.+?)\n"
        r"\s+mode\s+:\s+(\S+)",
        hist,
        re.MULTILINE,
    )
    batches = re.findall(r"^\s+(\d{4}-\d{2}-\d{2})\s+(\d+)$", hist, re.MULTILINE)
    if len(versions) != len(batches):
        raise SystemExit("history.txt: versions and batches do not line up")
    fit(0, 3)
    xs, w = layout(len(versions), 60)
    body = ""
    for i, ((v, op, ts, mode), (batch, rows)) in enumerate(zip(versions, batches, strict=True)):
        color = AFTER if i == len(versions) - 1 else BEFORE
        big = t(f"{num(rows)} lignes", f"{num(rows)} rows")
        body += panel(
            xs[i],
            w,
            f"version {v}",
            color,
            big,
            [
                t(f"lot {batch}", f"batch {batch}"),
                (f"{op} · {mode}", {"font": MONO, "size": 14, "fill": INK}),
                (ts, {"size": 14}),
            ],
        )
        if i:
            body += arrow(xs[i - 1] + w, xs[i], [""])
    return frame(
        t("Démo 5 — Historique des transactions", "Demo 5 — Transaction history"),
        t(
            "Peut-on savoir ce qui a été écrit, quand et comment ?",
            "Can we tell what was written, when and how?",
        ),
        body,
        t(
            "Chaque écriture est une version horodatée qui se décrit elle-même : le journal "
            "est le lignage.",
            "Every write is a timestamped, self-describing version: the log is the lineage.",
        ),
    )


def demo6() -> str:
    d = "demo6_optimize_zorder"
    base, comp, zo = (read(d, f) for f in ("baseline.txt", "compacted.txt", "zorder.txt"))
    f0, b0 = int(field(base, r"^files\s+(\d+)")), field(base, r"^bytes\s+([\d,]+)")
    f1, b1 = int(field(comp, r"^files\s+(\d+)")), field(comp, r"^bytes\s+([\d,]+)")
    cover = re.findall(r"files covering\s+(\d+) of (\d+)", zo)
    scans = re.findall(r"scan\s+([\d.]+) ms", zo)
    speed = field(zo, r"^speed-up\s+([\d.]+)x")
    fit(165, 2)
    (xa, xb, xc), w = layout(3, 130)
    lit2, tot2 = int(cover[1][0]), int(cover[1][1])
    body = (
        panel(
            xa,
            w,
            t("AVANT", "BEFORE"),
            BEFORE,
            t(f"{f0} fichiers", f"{f0} files"),
            [mb(b0)],
            squares(f0, 14, 15),
            165,
        )
        + arrow(xa + w, xb, ["compact()"])
        + panel(
            xb,
            w,
            "COMPACTION",
            STEP,
            t(f"{f1} fichiers", f"{f1} files"),
            [
                mb(b1),
                t(
                    f"filtre : {cover[0][0]} fichiers lus sur {cover[0][1]}",
                    f"filter: reads {cover[0][0]} files of {cover[0][1]}",
                ),
            ],
            squares(f1, 60, f1, lit=int(cover[0][0])),
            165,
        )
        + arrow(xb + w, xc, ["z_order", "(listing_id)"])
        + panel(
            xc,
            w,
            "Z-ORDER",
            AFTER,
            t(f"{lit2} fichier lu sur {tot2}", f"{lit2} file read of {tot2}"),
            [
                t(
                    f"scan : {num(scans[0], 1)} → {num(scans[1], 1)} ms ({num(speed, 2)}×)",
                    f"scan: {scans[0]} → {scans[1]} ms ({speed}×)",
                ),
                t("vert = fichier lu par le filtre", "green = file read by the filter"),
            ],
            squares(tot2, 80, tot2, lit=lit2),
            165,
        )
    )
    return frame(
        t("Démo 6 — OPTIMIZE et Z-order", "Demo 6 — OPTIMIZE and Z-order"),
        t(
            "Comment garder des lectures rapides quand les petits fichiers s'accumulent ?",
            "How do you keep reads fast as small files pile up?",
        ),
        body,
        t(
            "Moins de fichiers, puis des fichiers triés : le filtre ne lit plus que le "
            "fichier utile.",
            "Fewer files, then sorted files: the filter reads only the file it needs.",
        ),
    )


DEMOS = {
    "demo1_schema_evolution": demo1,
    "demo2_merge_audit": demo2,
    "demo3_erasure": demo3,
    "demo4_constraint_atomicity": demo4,
    "demo5_transaction_history": demo5,
    "demo6_optimize_zorder": demo6,
}


def render_png(svgs: list[Path]) -> None:
    firefox = shutil.which("firefox")
    if not firefox:
        raise SystemExit("firefox not found; the SVGs were written, render them another way")
    # Firefox from a snap cannot read /tmp or hidden folders: work under the home directory.
    work = Path(tempfile.mkdtemp(prefix="demo-render-", dir=Path.home()))
    try:
        for svg in svgs:
            shutil.copy(svg, work / svg.name)
            png = work / (svg.stem + ".png")
            width, height = re.search(r'width="(\d+)" height="(\d+)"', svg.read_text()).groups()
            subprocess.run(
                [
                    firefox,
                    "--headless",
                    "--screenshot",
                    str(png),
                    f"--window-size={width},{height}",
                    f"file://{work / svg.name}",
                ],
                check=True,
                capture_output=True,
                timeout=120,
            )
            shutil.copy(png, svg.with_suffix(".png"))
            print(f"wrote {svg.with_suffix('.png').relative_to(ROOT)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    global LANG
    OUT.mkdir(parents=True, exist_ok=True)
    written = []
    for LANG in ("fr", "en"):
        for name, build in DEMOS.items():
            path = OUT / f"{name}.{LANG}.svg"
            path.write_text(build().rstrip("\n") + "\n", encoding="utf-8")
            written.append(path)
            print(f"wrote {path.relative_to(ROOT)}")
    if "--png" in sys.argv[1:]:
        render_png(written)
        for svg in written:
            svg.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
