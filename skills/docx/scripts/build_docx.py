# docx — build a .docx from data (write it with `Write`, run it with `Bash`).
#
# Use this when the document is built from DATA or a fixed layout — a results
# table from a CSV, a letter, a form. For content that is already Markdown, run
# `python word_convert.py to-docx draft.md out.docx` instead — no template needed.
# To fill in a template the user already has, use docx_fill.py.
#
# The agent edits the `# === EDIT ===` block, then runs `python build_docx.py`.
# python-docx comes with Multilo's Python; the import below installs it only if
# it is missing (another environment, say).
#
# What goes wrong with python-docx, and is handled below — keep it that way:
#   • Its default page is US Letter; most of the world uses A4 (PAGE).
#   • Landscape means swapping width and height AND setting the orientation.
#   • "List Number" restarts nowhere: every numbered list in the document
#     continues the last one's numbering unless it gets its own numbering
#     instance (numbered_list below does that).
#   • Table column widths must be set on every cell, not just the column, or
#     Word ignores them; a header row repeats on each page only when marked.
#   • Captions, page numbers and the contents list are FIELDS (SEQ, PAGE, TOC),
#     not typed numbers — typed ones go stale the moment anything moves.
#   • Its template writes <w:zoom> without the percent the schema requires
#     (fixed below), so check_office.py would otherwise call the file broken.
#   • Never "\n" inside one paragraph for a new paragraph; never a typed "•".

import csv
import os
import subprocess
import sys
from pathlib import Path

try:
    import docx  # python-docx
except ImportError:
    # Install into the interpreter running this script. Falls back to pip so
    # the template also works under a plain system Python.
    # By full path: Windows would run a project's own uv.exe first.
    uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
               for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
    for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, "python-docx"],
                [sys.executable, "-I", "-m", "pip", "install", "python-docx"]):
        try:
            if subprocess.run(cmd, capture_output=True).returncode == 0:
                break
        except FileNotFoundError:
            continue
    import docx

from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt

# Run in place, from the skill's own folder, this template writes nothing:
# its example output would be left in the user's project (a stray
# `report.docx` for the user to delete). Write an adapted copy, set OUT,
# and run that.
if (Path(__file__).resolve().parent.name == "scripts"
        and (Path(__file__).resolve().parent.parent / "SKILL.md").exists()):
    print(f"{Path(__file__).name} is the skill's template, so it wrote nothing. "
          "Write an adapted copy (set OUT to the file you want) and run the copy.")
    sys.exit(0)

# === EDIT ====================================================================
OUT = "report.docx"            # path to write, relative to the working directory
TITLE = "Results summary"      # "" for no title line

PAGE = {
    "paper": "a4",             # "a4" or "letter"
    "landscape": False,
    "margins_cm": 2.5,
    "font": "Calibri", "size_pt": 11,
    "header": "",              # text at the top of every page ("" for none)
    "page_numbers": True,      # "Page N of M" in the footer
}

# The document, in order. Each entry is one of:
#   ("heading", level, "text")                level 1–3
#   ("paragraph", "text")
#   ("bullets", ["item", "item"])
#   ("numbered", ["step", "step"])            numbering starts at 1 for each list
#   ("table", ["Header", ...], [[cell, ...], ...], {"widths_cm": [4, 3], "caption": "Yield by treatment."})
#   ("csv_table", "data/results.csv", {"caption": "…"})   a CSV file as a table
#   ("image", "figures/fig1.png", 6.0, "Mean accuracy per session.")   width in inches; caption optional
#   ("image", "figures/fig1.png", 6.0, "Caption.", "What the figure shows, for screen readers")
#       alt text: what a reader who cannot see it needs; the caption when left out
#   ("toc",)                                  a contents list (Word fills it when the file opens)
#   ("page_break",)
# Table captions go above the table, figure captions below the figure, each
# numbered by Word ("Table 1.", "Figure 2."). Real values only: an unknown
# value is None, which leaves the cell empty.
BLOCKS = [
    ("heading", 1, "Overview"),
    ("paragraph", "Replace this with the real content."),
    ("table", ["Sample", "Treatment", "Yield (g)"], [
        ["S-01", "control", 12.4],
        ["S-02", "treated", 15.2],
    ], {"caption": "Yield by sample."}),
]
# === END EDIT ================================================================

PAPER = {"a4": (Cm(21), Cm(29.7)), "letter": (Inches(8.5), Inches(11))}


def field(paragraph, instr, shown, bold=False):
    """A Word field (PAGE, NUMPAGES, SEQ, TOC) with the text it shows until Word updates it."""
    def run():
        r = paragraph.add_run()
        r.bold = bold
        return r
    for kind, text in (("begin", None), ("instr", instr), ("separate", None), ("text", shown), ("end", None)):
        r = run()
        if kind == "instr":
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = f" {text} "
            r._r.append(el)
        elif kind == "text":
            r.text = text
        else:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
            r._r.append(el)


def caption(document, label, n, text):
    p = document.add_paragraph(style="Caption")
    p.add_run(f"{label} ").bold = True
    field(p, f"SEQ {label} \\* ARABIC", str(n), bold=True)
    p.add_run(". ").bold = True
    p.add_run(text)
    return p


def numbered_list(document, items):
    """A "List Number" list whose numbering starts at 1 (its own w:num)."""
    numbering = document.part.numbering_part.element
    style_num = document.styles["List Number"].element.pPr.numPr.numId.val
    abstract = next(n for n in numbering.findall(qn("w:num")) if n.get(qn("w:numId")) == str(style_num)) \
        .find(qn("w:abstractNumId")).get(qn("w:val"))
    num_id = max(int(n.get(qn("w:numId"))) for n in numbering.findall(qn("w:num"))) + 1
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    a = OxmlElement("w:abstractNumId")
    a.set(qn("w:val"), abstract)
    num.append(a)
    override = OxmlElement("w:lvlOverride")
    override.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:startOverride")
    start.set(qn("w:val"), "1")
    override.append(start)
    num.append(override)
    numbering.append(num)
    for item in items:
        p = document.add_paragraph(str(item), style="List Number")
        pr = p._p.get_or_add_pPr()
        num_pr = OxmlElement("w:numPr")
        for tag, val in (("w:ilvl", "0"), ("w:numId", str(num_id))):
            el = OxmlElement(tag)
            el.set(qn("w:val"), val)
            num_pr.append(el)
        pr.append(num_pr)


def add_table(document, headers, rows, opts, counters):
    if opts.get("caption"):
        counters["Table"] += 1
        caption(document, "Table", counters["Table"], opts["caption"]).paragraph_format.keep_with_next = True
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for cell, text in zip(table.rows[0].cells, headers):
        cell.text = str(text)
        for run in cell.paragraphs[0].runs:
            run.bold = True
        shade = OxmlElement("w:shd")
        for k, v in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", "EDEDED")):
            shade.set(qn(k), v)
        cell._tc.get_or_add_tcPr().append(shade)
    # The header row repeats at the top of every page the table runs onto.
    header = OxmlElement("w:tblHeader")
    table.rows[0]._tr.get_or_add_trPr().append(header)
    for row in rows:
        cells = table.add_row().cells
        for cell, value in zip(cells, row):
            # An unknown value is an empty cell — never "0" or "N/A".
            cell.text = "" if value is None else str(value)
    widths = opts.get("widths_cm")
    if widths:
        for row in table.rows:
            for cell, w in zip(row.cells, widths):
                cell.width = Cm(w)


document = docx.Document()
# python-docx's built-in template writes <w:zoom> without the w:percent the
# ECMA-376 schema requires; Word tolerates it, the schema check does not.
# Write it the way Word does, so the file is schema-valid.
for zoom in document.settings.element.iter(qn("w:zoom")):
    if zoom.get(qn("w:percent")) is None:
        zoom.set(qn("w:percent"), "100")

section = document.sections[0]
width, height = PAPER.get(PAGE.get("paper", "a4"), PAPER["a4"])
if PAGE.get("landscape"):
    section.orientation = WD_ORIENT.LANDSCAPE
    width, height = height, width
section.page_width, section.page_height = width, height
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(section, side, Cm(PAGE.get("margins_cm", 2.5)))
normal = document.styles["Normal"]
normal.font.name = PAGE.get("font", "Calibri")
normal.font.size = Pt(PAGE.get("size_pt", 11))
if PAGE.get("header"):
    section.header.paragraphs[0].text = PAGE["header"]
if PAGE.get("page_numbers"):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run("Page ")
    field(p, "PAGE", "1")
    p.add_run(" of ")
    field(p, "NUMPAGES", "1")

if TITLE:
    document.add_heading(TITLE, level=0)
counters = {"Figure": 0, "Table": 0}
for block in BLOCKS:
    kind = block[0]
    if kind == "heading":
        document.add_heading(block[2], level=max(1, min(3, int(block[1]))))
    elif kind == "paragraph":
        document.add_paragraph(block[1])
    elif kind == "bullets":
        for item in block[1]:
            document.add_paragraph(str(item), style="List Bullet")
    elif kind == "numbered":
        numbered_list(document, block[1])
    elif kind == "table":
        add_table(document, block[1], block[2], block[3] if len(block) > 3 else {}, counters)
    elif kind == "csv_table":
        with open(block[1], newline="", encoding="utf-8-sig") as f:
            data = list(csv.reader(f))
        if data:
            add_table(document, data[0], data[1:], block[2] if len(block) > 2 else {}, counters)
    elif kind == "image":
        shape = document.add_picture(block[1], width=Inches(float(block[2])))
        # Alt text (python-docx writes the file name, which says nothing).
        alt = (block[4] if len(block) > 4 and block[4] else block[3] if len(block) > 3 else "") or ""
        shape._inline.docPr.set("descr", str(alt))
        pic = document.paragraphs[-1]
        pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if len(block) > 3 and block[3]:
            pic.paragraph_format.keep_with_next = True
            counters["Figure"] += 1
            caption(document, "Figure", counters["Figure"], block[3]).alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif kind == "toc":
        document.add_paragraph("Contents", style="TOC Heading" if "TOC Heading" in document.styles else None)
        field(document.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u', "Right-click and choose Update Field to show the contents.")
    elif kind == "page_break":
        document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    else:
        raise ValueError(f"Unknown block kind: {kind!r}")

# Ask Word to refresh the fields (contents, page count) when the file opens.
# (Its place among the settings is fixed by the schema: before these.)
update = OxmlElement("w:updateFields")
update.set(qn("w:val"), "true")
AFTER_UPDATE = {"hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "mathPr",
                "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
                "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown", "smartTagType",
                "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags", "decimalSymbol", "listSeparator"}
later = [el for el in document.settings.element if el.tag.rsplit("}", 1)[-1] in AFTER_UPDATE]
(later[0].addprevious(update) if later else document.settings.element.append(update))

out = Path(OUT)
out.parent.mkdir(parents=True, exist_ok=True)
document.save(out)
print(f"Wrote {out.resolve()} — {len(BLOCKS)} blocks")
