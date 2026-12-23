"""read_office.py — an Office file as text you can read.

    python read_office.py FILE.docx            Word -> Markdown (headings, lists, tables,
                                               citations, comments, tracked changes)
    python read_office.py FILE.xlsx [--formulas] [--sheet NAME] [--max-rows N]
                                               every sheet, cells with their A1 addresses
    python read_office.py FILE.pptx            every slide: its text, tables and notes
    python read_office.py FILE --out OUT.md    write it to a file instead of printing

Word goes through Multilo's own converter when it is available (citations stay
citations), else pandoc. Excel and PowerPoint are read with openpyxl and
python-pptx. Each library comes with Multilo's Python; a missing one installs
itself.
"""

import json
import os
import re
import subprocess
import sys
import zipfile

CHECK = json.dumps(os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_office.py"))


def need(module, package=None):
    """Import a library, installing it into this Python if it is missing."""
    try:
        return __import__(module)
    except ImportError:
        # uv first, then pip — bootstrapping
        # pip itself if this environment was made without it.
        # By full path: Windows would run a project's own uv.exe first.
        uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
                   for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
        for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, package or module],
                    [sys.executable, "-I", "-m", "pip", "install", package or module],
                    [sys.executable, "-I", "-m", "ensurepip"],
                    [sys.executable, "-I", "-m", "pip", "install", package or module]):
            try:
                if subprocess.run(cmd, capture_output=True).returncode == 0:
                    break
            except FileNotFoundError:
                continue
        return __import__(module)


def fail(msg):
    print(f"CANNOT READ: {msg}")
    sys.exit(1)


# ── Word ────────────────────────────────────────────────────────────────────

def read_docx(path):
    here = os.path.dirname(os.path.abspath(__file__))
    convert = os.path.join(here, "word_convert.py")
    if os.path.exists(convert):
        # word_convert.py (docx skill) prefers Multilo's converter and
        # falls back to pandoc itself; it prints the Markdown.
        r = subprocess.run([sys.executable, convert, "to-md", path, "-"], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
        print(f"NOTE: {r.stdout.strip() or r.stderr.strip()} — reading with pandoc instead.", file=sys.stderr)
    return docx_with_pandoc(path)


def docx_with_pandoc(path):
    pypandoc = need("pypandoc", "pypandoc_binary")
    try:
        # --track-changes=all shows insertions and deletions instead of
        # silently accepting them.
        # One kind of line end: pandoc's text has CRLF on Windows.
        return pypandoc.convert_file(path, "gfm", extra_args=["--track-changes=all", "--wrap=none"]).replace("\r\n", "\n")
    except Exception as e:
        docx = need("docx", "python-docx")
        print(f"NOTE: pandoc could not read it ({str(e)[:200]}); plain paragraphs only.", file=sys.stderr)
        doc = docx.Document(path)
        out = []
        for p in doc.paragraphs:
            style = (p.style.name or "") if p.style is not None else ""
            m = re.match(r"Heading (\d)", style)
            out.append(("#" * int(m.group(1)) + " " if m else "") + p.text)
        return "\n\n".join(t for t in out if t.strip())


# ── Excel ───────────────────────────────────────────────────────────────────

def cell_text(v):
    if v is None:
        return ""
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return str(v).replace("|", "\\|").replace("\n", " ")


def read_xlsx(path, formulas=False, only_sheet=None, max_rows=200):
    openpyxl = need("openpyxl")
    from openpyxl.utils import get_column_letter
    # Two loads: one gives cached VALUES, the other the FORMULAS. A formula
    # Excel has never calculated (a workbook a script just wrote) has no
    # cached value; it shows as "(not calculated)".
    values = openpyxl.load_workbook(path, data_only=True, read_only=False)
    forms = openpyxl.load_workbook(path, data_only=False, read_only=False)
    out = []
    for ws in values.worksheets:
        if only_sheet and ws.title != only_sheet:
            continue
        fws = forms[ws.title]
        rows, cols = ws.max_row or 0, ws.max_column or 0
        out.append(f"## {ws.title}  ({rows} row(s) × {cols} column(s), used range {ws.dimensions})")
        if ws.merged_cells.ranges:
            out.append("Merged: " + ", ".join(str(r) for r in list(ws.merged_cells.ranges)[:30]))
        if not rows or not cols:
            out.append("(empty)\n")
            continue
        shown_rows = min(rows, max_rows)
        header = "| row | " + " | ".join(get_column_letter(c) for c in range(1, cols + 1)) + " |"
        out += [header, "|" + "---|" * (cols + 1)]
        uncalculated = 0
        for r in range(1, shown_rows + 1):
            cells = []
            for c in range(1, cols + 1):
                v = ws.cell(r, c).value
                f = fws.cell(r, c).value
                is_formula = isinstance(f, str) and f.startswith("=")
                if is_formula and v is None:
                    uncalculated += 1
                    cells.append(f"`{cell_text(f)}` (not calculated)")
                elif is_formula and formulas:
                    cells.append(f"{cell_text(v)} `{cell_text(f)}`")
                else:
                    cells.append(cell_text(v))
            out.append(f"| {r} | " + " | ".join(cells) + " |")
        if rows > shown_rows:
            out.append(f"… {rows - shown_rows} more row(s): pass --max-rows to see them, or read with pandas.")
        if uncalculated:
            out.append(f"NOTE: {uncalculated} formula(s) have no calculated value yet. "
                       f"Run `python {CHECK} FILE --recalc` to calculate them.")
        out.append("")
    if only_sheet and not out:
        fail(f"no sheet named {only_sheet!r}; sheets: {', '.join(values.sheetnames)}")
    return "\n".join(out)


# ── PowerPoint ──────────────────────────────────────────────────────────────

def read_pptx(path):
    pptx = need("pptx", "python-pptx")
    prs = pptx.Presentation(path)
    out = []
    for i, slide in enumerate(prs.slides, 1):
        layout = slide.slide_layout.name if slide.slide_layout is not None else ""
        out.append(f"<!-- Slide number: {i} -->  (file {slide.part.partname.lstrip('/')}, layout \"{layout}\")")
        title = slide.shapes.title
        if title is not None and title.has_text_frame and title.text_frame.text.strip():
            out.append(f"# {title.text_frame.text.strip()}")
        for shape in slide.shapes:
            if title is not None and shape.shape_id == title.shape_id:
                continue
            out += shape_text(shape)
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip() if slide.notes_slide.notes_text_frame else ""
            if notes:
                out.append("### Notes:")
                out.append(notes)
        out.append("")
    return "\n".join(out)


def shape_text(shape, depth=0):
    lines = []
    if shape.shape_type is not None and shape.shape_type == 6:  # group
        for s in shape.shapes:
            lines += shape_text(s, depth + 1)
        return lines
    if getattr(shape, "has_table", False) and shape.has_table:
        rows = [[c.text.replace("|", "\\|").replace("\n", " ") for c in r.cells] for r in shape.table.rows]
        if rows:
            lines.append("| " + " | ".join(rows[0]) + " |")
            lines.append("|" + "---|" * len(rows[0]))
            lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
        return lines
    if getattr(shape, "has_chart", False) and shape.has_chart:
        chart = shape.chart
        name = chart.chart_title.text_frame.text if chart.has_title and chart.chart_title.has_text_frame else ""
        lines.append(f"[chart: {chart.chart_type}{' — ' + name if name else ''}]")
        return lines
    if shape.shape_type == 13:  # picture
        lines.append(f"![{shape.name}]({getattr(shape, 'image', None) and shape.image.filename or 'image'})")
        return lines
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        for p in shape.text_frame.paragraphs:
            text = "".join(r.text for r in p.runs).strip()
            if text:
                lines.append(("  " * p.level) + ("- " if p.level or len(shape.text_frame.paragraphs) > 1 else "") + text)
    return lines


# ── main ────────────────────────────────────────────────────────────────────

def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    path = argv[0]
    if not os.path.exists(path):
        fail(f"{path} does not exist.")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".doc", ".xls", ".ppt"):
        here = os.path.dirname(os.path.abspath(__file__))
        fail(f"{ext} is the old binary format. Convert it first: "
             f"python \"{os.path.join(here, 'office_convert.py')}\" \"{path}\" — then read the new {ext}x file.")
    if not zipfile.is_zipfile(path):
        fail(f"{path} is not an Office file (not a zip). If it is text, use Read.")
    if ext in (".docx", ".docm", ".dotx"):
        text = read_docx(path)
    elif ext in (".xlsx", ".xlsm", ".xltx"):
        sheet = argv[argv.index("--sheet") + 1] if "--sheet" in argv else None
        max_rows = int(argv[argv.index("--max-rows") + 1]) if "--max-rows" in argv else 200
        text = read_xlsx(path, formulas="--formulas" in argv, only_sheet=sheet, max_rows=max_rows)
    elif ext in (".pptx", ".pptm", ".potx"):
        text = read_pptx(path)
    else:
        fail(f"{ext} is not a Word, Excel or PowerPoint file.")
    if "--out" in argv:
        out = argv[argv.index("--out") + 1]
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"Wrote {os.path.abspath(out)} ({len(text)} characters). Read it with Read.")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
