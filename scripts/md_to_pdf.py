"""Render a Markdown document to PDF using only what is installed.

There is no pandoc, wkhtmltopdf or weasyprint on this machine, but LibreOffice is present and can
convert HTML to PDF. So the work is: Markdown -> HTML (this file), then `soffice --convert-to pdf`.

The subset handled is exactly what `docs/` uses: ATX headings, fenced code, pipe tables, bullet and
numbered lists, block quotes, horizontal rules, inline code, bold, italics and links. Anything else
is passed through as a paragraph, which is deliberately dumb rather than cleverly wrong.

Usage:
    uv run python scripts/md_to_pdf.py docs/installation.md docs/installation.pdf
"""

from __future__ import annotations

import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

INLINE_CODE = re.compile(r"`([^`]+)`")
BOLD = re.compile(r"\*\*([^*]+)\*\*")
ITALIC = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")
LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")

CSS = """
body { font-family: "Liberation Sans", Arial, sans-serif; font-size: 9.5pt; line-height: 1.35;
       color: #1a1a1a; margin: 1.7cm 1.9cm; }
h1 { font-size: 17pt; margin: 0 0 8pt 0; }
h2 { font-size: 12.5pt; margin: 13pt 0 5pt 0; padding-bottom: 2pt;
     border-bottom: 1px solid #d8dde3; }
h3 { font-size: 11pt; margin: 12pt 0 4pt 0; }
p { margin: 4pt 0; }
code { font-family: "Liberation Mono", monospace; font-size: 9pt; background: #f2f4f6; }
pre { font-family: "Liberation Mono", monospace; font-size: 8.5pt; background: #f6f8fa;
      border: 1px solid #e2e6ea; padding: 6pt 8pt; margin: 6pt 0; white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; margin: 8pt 0; font-size: 9pt; }
th, td { border: 1px solid #d8dde3; padding: 3pt 5pt; text-align: left; vertical-align: top; }
th { background: #f2f4f6; }
blockquote { margin: 6pt 0 6pt 8pt; padding-left: 8pt; color: #444;
             border-left: 3px solid #d8dde3; }
hr { border: 0; border-top: 1px solid #d8dde3; margin: 10pt 0; }
ul, ol { margin: 5pt 0 5pt 16pt; }
li { margin: 2pt 0; }
"""


def inline(text: str) -> str:
    """Escape HTML, then apply inline Markdown. Code spans are protected first."""
    stash: list[str] = []

    def keep(match: re.Match[str]) -> str:
        stash.append(f"<code>{html.escape(match.group(1))}</code>")
        return f"\x00{len(stash) - 1}\x00"

    text = INLINE_CODE.sub(keep, text)
    text = html.escape(text)
    text = LINK.sub(lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', text)
    text = BOLD.sub(r"<strong>\1</strong>", text)
    text = ITALIC.sub(r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: stash[int(m.group(1))], text)


def render(markdown: str) -> str:
    out: list[str] = []
    lines = markdown.split("\n")
    i = 0
    in_code = False
    list_tag: str | None = None

    def close_list() -> None:
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    while i < len(lines):
        line = lines[i]

        if line.startswith("```"):
            if in_code:
                out.append("</pre>")
                in_code = False
            else:
                close_list()
                out.append("<pre>")
                in_code = True
            i += 1
            continue

        if in_code:
            out.append(html.escape(line))
            i += 1
            continue

        stripped = line.strip()

        if not stripped:
            close_list()
            i += 1
            continue

        if stripped.startswith("#"):
            close_list()
            level = len(stripped) - len(stripped.lstrip("#"))
            out.append(f"<h{level}>{inline(stripped[level:].strip())}</h{level}>")
            i += 1
            continue

        if re.fullmatch(r"-{3,}", stripped):
            close_list()
            out.append("<hr>")
            i += 1
            continue

        # pipe table: header row, then a separator row made of |, - and :
        is_table = (
            stripped.startswith("|")
            and i + 1 < len(lines)
            and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip())
        )
        if is_table:
            close_list()

            def cells(row: str) -> list[str]:
                return [c.strip() for c in row.strip().strip("|").split("|")]

            header = "".join(f"<th>{inline(c)}</th>" for c in cells(stripped))
            out.append(f"<table><tr>{header}</tr>")
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                row = "".join(f"<td>{inline(c)}</td>" for c in cells(lines[i]))
                out.append(f"<tr>{row}</tr>")
                i += 1
            out.append("</table>")
            continue

        quoted = re.match(r"^>\s?(.*)$", stripped)
        if quoted:
            close_list()
            out.append(f"<blockquote>{inline(quoted.group(1))}</blockquote>")
            i += 1
            continue

        bullet = re.match(r"^[-*]\s+(.*)$", stripped)
        numbered = re.match(r"^\d+\.\s+(.*)$", stripped)
        if bullet or numbered:
            want = "ul" if bullet else "ol"
            if list_tag != want:
                close_list()
                out.append(f"<{want}>")
                list_tag = want
            body = (bullet or numbered).group(1)
            out.append(f"<li>{inline(body)}</li>")
            i += 1
            continue

        close_list()
        out.append(f"<p>{inline(stripped)}</p>")
        i += 1

    if in_code:
        out.append("</pre>")
    close_list()
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: md_to_pdf.py <input.md> <output.pdf>", file=sys.stderr)
        return 2

    source, target = Path(argv[0]), Path(argv[1])
    body = render(source.read_text(encoding="utf-8"))
    page = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<style>{CSS}</style></head><body>{body}</body></html>"
    )

    soffice = shutil.which("libreoffice") or shutil.which("soffice")
    if not soffice:
        print("libreoffice not found; cannot produce a PDF", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        tmp_html = Path(tmp) / (source.stem + ".html")
        tmp_html.write_text(page, encoding="utf-8")
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(tmp_html)],
            check=True,
            capture_output=True,
        )
        produced = Path(tmp) / (source.stem + ".pdf")
        if not produced.exists():
            print("conversion produced no file", file=sys.stderr)
            return 1
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(produced, target)

    print(f"{target}  {target.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
