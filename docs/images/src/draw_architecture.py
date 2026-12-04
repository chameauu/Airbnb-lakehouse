"""Draw the architecture diagram in a hand-drawn style, with tool logos.

Writes `docs/images/architecture.svg` (font and logos embedded). With `--png`, also renders
`docs/images/architecture.png` with headless Firefox. Uses only the standard library; the
random strokes use a fixed seed, so the output is always the same.

The three small charts on the right use values from the `dash_snapshot_kpis` view, copied
into `KPIS` below.

Run from the repository root:
    uv run python docs/images/src/draw_architecture.py --png
"""

from __future__ import annotations

import base64
import math
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
OUT_SVG = HERE.parent / "architecture.svg"
OUT_PNG = HERE.parent / "architecture.png"
W, H = 1800, 1010
TOP = 66  # the picture has no title: crop the band above the first box
SCALE = 1.6  # PNG resolution multiplier

INK = "#1e1e1e"
RED = "#e03131"
GREY = "#868e96"
BRONZE, SILVER, GOLD = "#d9822b", "#adb5bd", "#f2b705"
BLUE, GREEN, PINK, VIOLET = "#4dabf7", "#69db7c", "#f783ac", "#b197fc"

# dash_snapshot_kpis, per snapshot (2025-12-12, 2026-03-19, 2026-06-15, 2026-09-16)
SNAPSHOTS = ["déc.", "mars", "juin", "sept."]
KPIS = {
    "pro": [3.40, 3.59, 2.60, 2.71],  # pro_host_share_pct
    "listings": [10835, 6498, 10366, 10344],  # listings
    "priced": [0.0, 85.92, 61.49, 55.87],  # priced_share_pct
}

LOGO_COLOURS = {
    "airbnb": "#FF5A5F",
    "apachesuperset": "#20A6C9",
    "docker": "#2496ED",
    "duckdb": "#1e1e1e",
    "githubactions": "#2088FF",
    "pytest": "#0A9EDC",
    "python": "#3776AB",
    "ruff": "#1e1e1e",
    "uv": "#DE5FE9",
}

rng = random.Random(7)
parts: list[str] = []
clip_id = 0


# --------------------------------------------------------------------------- primitives
def j(amount: float = 1.6) -> float:
    return rng.uniform(-amount, amount)


def stroke_attrs(color: str = INK, width: float = 2.2, dash: str | None = None) -> str:
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'fill="none" stroke="{color}" stroke-width="{width}" '
        f'stroke-linecap="round" stroke-linejoin="round"{extra}'
    )


def line_d(x1: float, y1: float, x2: float, y2: float, rough: float = 1.6) -> str:
    """One hand-drawn pass: a cubic with jittered ends and a slight bow."""
    length = math.hypot(x2 - x1, y2 - y1) or 1
    bow = min(length * 0.012, 2.4)
    nx, ny = -(y2 - y1) / length, (x2 - x1) / length
    sx, sy = x1 + j(rough), y1 + j(rough)
    ex, ey = x2 + j(rough), y2 + j(rough)
    b1, b2 = rng.uniform(-bow, bow), rng.uniform(-bow, bow)
    c1 = (sx + (ex - sx) / 3 + nx * b1, sy + (ey - sy) / 3 + ny * b1)
    c2 = (sx + 2 * (ex - sx) / 3 + nx * b2, sy + 2 * (ey - sy) / 3 + ny * b2)
    return f"M{sx:.1f},{sy:.1f} C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {ex:.1f},{ey:.1f}"


def line(x1, y1, x2, y2, color=INK, width=2.2, passes=2, dash=None) -> None:
    d = " ".join(line_d(x1, y1, x2, y2) for _ in range(passes))
    parts.append(f'<path d="{d}" {stroke_attrs(color, width, dash)}/>')


def hachure(
    clip_shape: str,
    x: float,
    y: float,
    w: float,
    h: float,
    color: str,
    gap: float = 9,
    width: float = 1.6,
) -> None:
    """Diagonal hand-drawn fill lines, clipped to an exact shape."""
    global clip_id
    clip_id += 1
    cid = f"c{clip_id}"
    parts.append(f'<clipPath id="{cid}">{clip_shape}</clipPath>')
    d = []
    t = -h
    while t < w + h:
        d.append(line_d(x + t, y + h + 4, x + t + h * 0.85, y - 4, rough=1.2))
        t += gap
    parts.append(
        f'<g clip-path="url(#{cid})"><path d="{" ".join(d)}" '
        f'{stroke_attrs(color, width)} opacity="0.85"/></g>'
    )


def rect(
    x, y, w, h, color=INK, width=2.2, fill: str | None = None, dash=None, radius: float = 0
) -> None:
    if fill:
        shape = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}"/>'
        hachure(shape, x, y, w, h, fill)
    o = 3  # overshoot, as a quick pen stroke does
    for ax, ay, bx, by in (
        (x - o, y, x + w + o, y),
        (x + w, y - o, x + w, y + h + o),
        (x + w + o, y + h, x - o, y + h),
        (x, y + h + o, x, y - o),
    ):
        line(ax, ay, bx, by, color, width, dash=dash)


def ellipse_d(cx, cy, rx, ry, start=0.0, end=2 * math.pi, steps=28) -> str:
    pts = []
    for i in range(steps + 1):
        a = start + (end - start) * i / steps
        pts.append((cx + (rx + j(1.0)) * math.cos(a), cy + (ry + j(0.6)) * math.sin(a)))
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(1, len(pts)):  # Catmull-Rom to cubic
        p0, p1 = pts[max(i - 2, 0)], pts[i - 1]
        p2, p3 = pts[i], pts[min(i + 1, len(pts) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def ellipse(cx, cy, rx, ry, color=INK, width=2.2, start=0.0, end=2 * math.pi) -> None:
    overshoot = 0.25 if end - start >= 2 * math.pi else 0
    d = " ".join(ellipse_d(cx, cy, rx, ry, start + j(0.15), end + overshoot) for _ in range(2))
    parts.append(f'<path d="{d}" {stroke_attrs(color, width)}/>')


def cylinder(cx, top, w, h, fill: str, label: str) -> None:
    rx, ry = w / 2, w * 0.14
    body = (
        f'<path d="M{cx - rx},{top} A{rx},{ry} 0 0 0 {cx + rx},{top} L{cx + rx},{top + h} '
        f'A{rx},{ry} 0 0 1 {cx - rx},{top + h} Z"/>'
        f'<ellipse cx="{cx}" cy="{top}" rx="{rx}" ry="{ry}"/>'
    )
    hachure(body, cx - rx, top - ry, w, h + 2 * ry, fill, gap=7, width=2)
    ellipse(cx, top, rx, ry)
    ellipse(cx, top + h * 0.33, rx, ry, start=0, end=math.pi, width=1.6)
    ellipse(cx, top + h * 0.66, rx, ry, start=0, end=math.pi, width=1.6)
    ellipse(cx, top + h, rx, ry, start=0, end=math.pi)
    line(cx - rx, top, cx - rx, top + h)
    line(cx + rx, top, cx + rx, top + h)
    text(cx, top - ry - 14, label, size=27, anchor="middle", weight="bold")


def arrow(
    x1,
    y1,
    x2,
    y2,
    color=INK,
    width=2.4,
    dash=None,
    label=None,
    label_dy=-10,
    label_color=RED,
    curve: float = 0,
) -> None:
    if curve:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        length = math.hypot(x2 - x1, y2 - y1)
        nx, ny = -(y2 - y1) / length, (x2 - x1) / length
        cx, cy = mx + nx * curve, my + ny * curve
        for _ in range(2):
            parts.append(
                f'<path d="M{x1 + j():.1f},{y1 + j():.1f} Q{cx + j(3):.1f},{cy + j(3):.1f} '
                f'{x2 + j():.1f},{y2 + j():.1f}" {stroke_attrs(color, width, dash)}/>'
            )
        angle = math.atan2(y2 - cy, x2 - cx)
    else:
        line(x1, y1, x2, y2, color, width, dash=dash)
        angle = math.atan2(y2 - y1, x2 - x1)
    for side in (-1, 1):
        a = angle + math.pi - side * math.radians(26)
        line(x2, y2, x2 + 17 * math.cos(a), y2 + 17 * math.sin(a), color, width, passes=1)
    if label:
        lx, ly = (x1 + x2) / 2, (y1 + y2) / 2 + label_dy
        if curve:
            ly -= curve * 0.5
        text(lx, ly, label, size=20, anchor="middle", color=label_color)


def text(x, y, content: str, size=22, anchor="start", color=INK, weight="normal") -> None:
    lines = content.split("\n")
    spans = "".join(
        f'<tspan x="{x}" dy="{0 if i == 0 else size * 1.15:.1f}">{escape(t)}</tspan>'
        for i, t in enumerate(lines)
    )
    parts.append(
        f'<text x="{x}" y="{y}" font-family="Virgil" font-size="{size}" fill="{color}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{spans}</text>'
    )


def logo(name: str, x: float, y: float, size: float) -> None:
    path = HERE / "logos" / name
    if path.suffix == ".svg":
        svg = path.read_text(encoding="utf-8")
        colour = LOGO_COLOURS.get(path.stem)
        if colour:
            svg = svg.replace("<svg ", f'<svg fill="{colour}" ', 1)
        data, mime = svg.encode(), "image/svg+xml"
    else:
        data, mime = path.read_bytes(), "image/png"
    href = f"data:{mime};base64,{base64.b64encode(data).decode()}"
    parts.append(
        f'<image href="{href}" x="{x}" y="{y}" width="{size}" height="{size}" '
        f'preserveAspectRatio="xMidYMid meet"/>'
    )


def document(x, y, w, h, title: str, sub: str) -> None:
    fold = 16
    line(x, y, x + w - fold, y)
    line(x + w - fold, y, x + w, y + fold)
    line(x + w, y + fold, x + w, y + h)
    line(x + w, y + h, x, y + h)
    line(x, y + h, x, y)
    line(x + w - fold, y, x + w - fold, y + fold, width=1.6, passes=1)
    line(x + w - fold, y + fold, x + w, y + fold, width=1.6, passes=1)
    for k in range(3):
        line(x + 10, y + 16 + k * 9, x + w - 24, y + 16 + k * 9, GREY, 1.4, passes=1)
    text(x + w + 12, y + 22, title, size=21, weight="bold")
    text(x + w + 12, y + 45, sub, size=17, color=RED)


def mini_chart(x, y, values, color, title: str, fmt) -> None:
    w, h = 250, 120
    text(x + w / 2, y - 12, title, size=18, anchor="middle")
    line(x, y + h, x + w, y + h, width=1.8)
    line(x, y + h, x, y, width=1.8)
    top = max(values) or 1
    bw = 34
    for i, (value, label) in enumerate(zip(values, SNAPSHOTS, strict=True)):
        bx = x + 22 + i * 58
        bh = max(value / top * (h - 26), 2)
        if value:
            rect(bx, y + h - bh, bw, bh, width=1.8, fill=color)
        text(bx + bw / 2, y + h - bh - 6, fmt(value), size=15, anchor="middle")
        text(bx + bw / 2, y + h + 20, label, size=15, anchor="middle", color=GREY)


# --------------------------------------------------------------------------- the diagram
def draw() -> None:
    # ------------------------------------------------------------------ 1. Sources
    rect(28, 92, 290, 690, radius=14)
    text(173, 818, "Sources", size=26, anchor="middle")
    logo("airbnb.svg", 50, 112, 54)
    text(116, 138, "Inside Airbnb", size=24, weight="bold")
    text(116, 164, "Amsterdam · CC BY 4.0", size=15, color=RED)
    document(52, 222, 58, 72, "listings.csv.gz", "4 instantanés\n85 → 90 colonnes")
    document(52, 372, 58, 72, "reviews.csv.gz", "4 instantanés\n2,08 M lignes")
    document(52, 522, 58, 72, "manifest.csv", "URL, taille,\nsha256")
    text(173, 690, "figés une fois,\nhachés en sha256", size=19, anchor="middle", color=GREY)

    arrow(326, 330, 400, 330)
    text(363, 314, "sha256", size=16, anchor="middle", color=RED)
    text(363, 360, "vérifié ✓", size=16, anchor="middle", color=RED)

    # ------------------------------------------------------------------ 2. Lakehouse
    rect(408, 92, 830, 690, radius=14)
    text(823, 818, "Lakehouse Delta Lake (local)", size=26, anchor="middle")

    # engines on top
    rect(436, 116, 776, 132, width=1.8, dash="9 7")
    text(452, 144, "Traitement", size=20, color=GREY)
    logo("deltars.svg", 470, 156, 66)
    text(546, 186, "deltalake 1.6.6", size=22, weight="bold")
    text(546, 212, "ACID · MERGE · VACUUM\nOPTIMIZE · time travel", size=16, color=RED)
    logo("duckdb.svg", 790, 160, 56)
    text(856, 186, "DuckDB 2.0", size=22, weight="bold")
    text(856, 212, "SQL : silver, gold,\nscénarios", size=16, color=RED)
    logo("arrow.png", 1036, 150, 82)
    text(1078, 226, "pyarrow 26 (pont)", size=16, anchor="middle", color=RED)

    # ingestion
    rect(436, 282, 196, 400, width=2, fill=BLUE, radius=8)
    logo("python.svg", 462, 330, 56)
    logo("duckdb.svg", 540, 330, 56)
    text(534, 450, "Ingestion", size=25, anchor="middle", weight="bold")
    text(534, 482, "read_csv\ntout en texte\n+ filtre RGPD", size=18, anchor="middle")

    # storage bucket, holding the three layers
    rect(664, 282, 548, 400, width=2, radius=10)
    logo("seaweedfs.png", 680, 296, 48)
    text(738, 318, "SeaweedFS 4.48", size=21, weight="bold")
    text(738, 340, "stockage S3 local", size=16, color=RED)
    arrow(1100, 252, 1100, 300, dash="7 6", width=1.8)
    text(1110, 296, "lit / écrit", size=15, color=RED)
    arrow(632, 470, 708, 470, label="écrit", label_dy=-12)
    cylinder(776, 420, 116, 120, BRONZE, "Bronze")
    cylinder(938, 420, 116, 120, SILVER, "Silver")
    cylinder(1100, 420, 116, 120, GOLD, "Gold")
    arrow(838, 480, 876, 480)
    arrow(1000, 480, 1038, 480)
    text(776, 588, "brut, texte\npar _batch_id", size=17, anchor="middle")
    text(938, 588, "typé, dédoublonné\nquarantaine", size=17, anchor="middle")
    text(1100, 588, "5 agrégats\npartition par lot", size=17, anchor="middle")
    text(
        938,
        662,
        "une table Delta par dossier : bronze/ silver/ gold/ meta/",
        size=15,
        anchor="middle",
        color=GREY,
    )

    # governance strip
    rect(436, 702, 776, 58, width=1.8, dash="8 6", radius=8)
    text(
        824,
        739,
        "Gouvernance : quality_log · lineage · catalogue · registre RGPD (hash)",
        size=18,
        anchor="middle",
    )

    # ------------------------------------------------------------------ 3. Analytics
    rect(1290, 92, 482, 690, radius=14)
    text(1531, 818, "Analyse & restitution", size=26, anchor="middle")
    arrow(1162, 470, 1300, 190, curve=-30)
    arrow(1162, 480, 1300, 400)
    arrow(1162, 492, 1300, 640, curve=30)

    logo("duckdb.svg", 1310, 128, 46)
    text(1366, 150, "8 scénarios", size=22, weight="bold")
    text(1366, 174, "Q7 time travel\nQ8 audit", size=16, color=RED)
    mini_chart(1500, 130, KPIS["pro"], PINK, "multi-hôtes (%)", lambda v: f"{v:.1f}")

    logo("apachesuperset.svg", 1306, 348, 52)
    text(1366, 368, "Superset", size=22, weight="bold")
    text(1366, 392, "via lake.duckdb", size=16, color=RED)
    mini_chart(1500, 350, KPIS["listings"], BLUE, "annonces", lambda v: f"{v / 1000:.1f}k")

    text(1310, 574, "6 démos", size=22, weight="bold")
    text(1310, 598, "schéma · MERGE\nRGPD · contrainte\nhistorique\nOPTIMIZE", size=16, color=RED)
    mini_chart(1500, 572, KPIS["priced"], GREEN, "annonces avec prix (%)", lambda v: f"{v:.0f}")

    # ------------------------------------------------------------------ 4. Operations
    rect(28, 862, 1744, 118, width=1.8, dash="10 8", radius=12)
    text(56, 932, "Opérations", size=24, weight="bold")
    items = [
        ("uv.svg", "uv + uv.lock", "env. reproductible"),
        ("docker.svg", "Docker Compose", "SeaweedFS"),
        ("pytest.svg", "pytest", "27 tests"),
        ("ruff.svg", "ruff", "lint · format"),
        ("githubactions.svg", "GitHub Actions", "CI"),
    ]
    for i, (name, title, sub) in enumerate(items):
        x = 250 + i * 262
        logo(name, x, 890, 48)
        text(x + 60, 912, title, size=20, weight="bold")
        text(x + 60, 938, sub, size=16, color=RED)


def build_svg() -> str:
    draw()
    font = base64.b64encode((HERE / "fonts" / "Virgil.woff2").read_bytes()).decode()
    style = (
        "<style>@font-face{font-family:'Virgil';"
        f"src:url(data:font/woff2;base64,{font}) format('woff2');}}</style>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * SCALE:.0f}" '
        f'height="{(H - TOP) * SCALE:.0f}" viewBox="0 {TOP} {W} {H - TOP}">{style}'
        f'<rect y="{TOP}" width="{W}" height="{H - TOP}" fill="#ffffff"/>{"".join(parts)}</svg>'
    )


def render_png(svg_path: Path) -> None:
    firefox = shutil.which("firefox")
    if not firefox:
        raise SystemExit("firefox not found; the SVG was written, render it another way")
    # Firefox from a snap cannot read /tmp or hidden folders: work under the home directory.
    work = Path(tempfile.mkdtemp(prefix="arch-render-", dir=Path.home()))
    try:
        shutil.copy(svg_path, work / "architecture.svg")
        subprocess.run(
            [
                firefox,
                "--headless",
                "--screenshot",
                str(work / "architecture.png"),
                f"--window-size={W * SCALE:.0f},{(H - TOP) * SCALE:.0f}",
                f"file://{work / 'architecture.svg'}",
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
        shutil.copy(work / "architecture.png", OUT_PNG)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    OUT_SVG.write_text(build_svg().rstrip("\n") + "\n", encoding="utf-8")
    print(f"wrote {OUT_SVG}")
    if "--png" in sys.argv[1:]:
        render_png(OUT_SVG)
        print(f"wrote {OUT_PNG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
