# check_office.py — check a .docx / .xlsx / .pptx before saying it is done.
#
#   python check_office.py report.docx                 structure, schema, content summary
#   python check_office.py report.docx --repair        …fixing what is safe to fix, in place
#   python check_office.py report.docx --render        …and page images to LOOK at
#   python check_office.py edited.docx --original report.docx
#                                                      …counting only problems the edit added
#   python check_office.py book.xlsx --recalc           …after LibreOffice calculates the formulas
#   python check_office.py new.docx --compare previous.docx
#                                                      …what changed (IDENTICAL TEXT when nothing did)
#   python check_office.py redlined.docx --original report.docx --author NAME
#                                                      …and every text change is a tracked change by NAME
#
# Checks, run after making a file:
#   1. STRUCTURE — it is really an Office file: a zip with [Content_Types].xml,
#      its main part, and well-formed XML in every part. A text file renamed to
#      .docx fails here. Excel cells holding an error (#DIV/0!, #REF!, …) are
#      listed. Standard library only.
#   2. SCHEMA — every part whose vocabulary the standard defines is validated
#      against the official ECMA-376 (ISO/IEC 29500) schemas bundled in
#      ./schemas — Transitional or Strict, whichever the file uses — plus the
#      Open Packaging Conventions and the Dublin Core schemas document metadata
#      (docProps/core.xml) uses. Imports that name a web address resolve to
#      the bundled copies; nothing is fetched. Markup Compatibility (Part 3) is
#      applied first: the chosen `mc:AlternateContent` branch is kept and
#      namespaces a file marks `mc:Ignorable` (Word's w14/w15 extensions…) are
#      set aside. Problems are reported as part:line: message. lxml installs
#      itself; `--no-schema` skips this step.
#      `--repair` first fixes, IN PLACE, what is safe to fix without changing
#      content (the usual auto-repair categories, plus one from python-docx),
#      then checks the result: text with leading or trailing spaces missing
#      xml:space="preserve"; paraId / textId / durableId values outside the
#      range Word allows; <w:zoom> missing its required percent; chart axis ids
#      (c:axId / c:crossAx) outside 0 to 2147483647 — python-pptx writes
#      negative ones — each renumbered the same way throughout its chart, so
#      the axis pairs still match.
#   3. LOOK — with `--render`, LibreOffice converts it to PDF and each page
#      becomes a PNG in a new temp folder (or in DIR, `--render DIR`); the
#      paths are printed. Nothing is written beside the document. `Read` those images: a table off the page, an empty
#      slide or a missing figure only shows up when you look. Needs LibreOffice
#      (soffice) installed; PyMuPDF installs itself to turn pages into images.
#   4. REDLINE — with `--original` and `--author NAME` (a .docx; repeat
#      --author for several), the edit's text is compared with the original
#      after NAME's tracked changes are undone: any difference left is a change
#      made WITHOUT Track Changes, which the user would never see marked. Text
#      only (formatting is not compared). Standard library only.
#   FORMULAS (.xlsx) — functions Excel files written by a script break on
#      (XLOOKUP/FILTER/SORT… → #NAME? or one filled cell; TEXTJOIN/IFS… without
#      their _xlfn. prefix), a typed number inside a row or column of matching
#      formulas, a formula unlike the matching ones on both sides of it, and a
#      sheet name with a space left unquoted. Standard library only.
#   ACCESSIBILITY — what Microsoft's Accessibility Checker flags and the file
#      itself shows: pictures/charts without alt text (unless marked
#      decorative), slides without a title or with the same title, text whose
#      own colours fail WCAG contrast, tables with no header row; Word
#      documents without real headings or skipping a level; sheets still named
#      "Sheet1", merged cells. Advice, never a failure. Standard library only.
#   TALK CHECKS (.pptx) — what research on slides says a talk's slides need
#      (assertion–evidence: Alley; Mayer's multimedia principles): a takeaway
#      SENTENCE as each content slide's headline, not a topic label
#      ("Results"); at most ~40 words on a slide; no lists over 3 items; no
#      text under 18 pt (captions, citations, footers and numbers excepted);
#      a result figure with nothing pointing at its finding (signaling); slide
#      numbers. Advice, never a failure.
#   SOURCE (`--source paper.md|.docx|.pdf`, .pptx/.docx) — every number on the
#      slides or in the document that the source does not have. Each one is
#      named.
#   5. FIT — a deck's text that will not fit its box (sizes inherited from the
#      layout, master and theme the way PowerPoint resolves them, the text's
#      lines estimated from average glyph widths), shapes and tables running
#      off the slide; a Word table or picture wider than its page's text
#      area. Estimates: they name what to LOOK at, they never fail the check.
#      Standard library only.
#
# Exit code 0 = passed, 1 = broken (the reason is printed), 2 = bad usage.

import difflib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from xml.etree import ElementTree as ET

MAIN_PART = {
    ".docx": "word/document.xml",
    ".xlsx": "xl/workbook.xml",
    ".pptx": "ppt/presentation.xml",
}
# Macro-enabled files and templates are the same packages under another name.
FAMILY = {".docx": ".docx", ".docm": ".docx", ".dotx": ".docx", ".dotm": ".docx",
          ".xlsx": ".xlsx", ".xlsm": ".xlsx", ".xltx": ".xlsx", ".xltm": ".xlsx",
          ".pptx": ".pptx", ".pptm": ".pptx", ".potx": ".pptx", ".potm": ".pptx"}


# True once this run has already applied --repair (so BROKEN is not a hint to repair).
REPAIRED_FIRST = False


def fail(msg):
    print(f"BROKEN: {msg}")
    sys.exit(1)


def local(el):
    return el.tag.rsplit("}", 1)[-1]


def slide_text(xml_bytes):
    """A slide's text, one line per paragraph, joined with " / "."""
    root = ET.fromstring(xml_bytes)
    lines = []
    for p in root.iter():
        if local(p) == "p":
            t = "".join(el.text or "" for el in p.iter() if local(el) == "t").strip()
            if t:
                lines.append(t)
    return " / ".join(lines)


def check_structure(path, ext):
    if not zipfile.is_zipfile(path):
        fail(f"{path} is not an Office file at all (not a zip). It is usually text saved or copied "
             f"under a {ext} name. Delete it and make it with the skill's route.")
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if "[Content_Types].xml" not in names:
            fail("[Content_Types].xml is missing — Office will refuse the file.")
        if MAIN_PART[ext] not in names:
            fail(f"{MAIN_PART[ext]} is missing — this is not a valid {ext}.")
        for name in sorted(names):
            if name.endswith((".xml", ".rels")):
                try:
                    ET.fromstring(z.read(name))
                except ET.ParseError as e:
                    fail(f"{name} is not well-formed XML ({e}).")
        return summarize(z, names, ext)


def summarize(z, names, ext):
    if ext == ".docx":
        root = ET.fromstring(z.read("word/document.xml"))
        body = next((el for el in root.iter() if local(el) == "body"), None)
        if body is None:
            fail("word/document.xml has no body.")
        # Body-level paragraphs only: a table's cells are counted as the table.
        paras = [el for el in body if local(el) == "p"]
        tables = [el for el in body.iter() if local(el) == "tbl"]
        heads = 0
        texts = []
        styled = []
        for p in paras:
            style = ""
            for el in p.iter():
                if local(el) == "pStyle":
                    style = next(iter(el.attrib.values()), "") or ""
                    break
            if re.match(r"(?i)^(heading|title)", style):
                heads += 1
            t = "".join(el.text or "" for el in p.iter() if local(el) == "t").strip()
            if t:
                texts.append(t)
                styled.append((style, t))
        if not texts and not tables:
            fail("the document has no text in it.")
        print(f"OK: Word document — {len(texts)} non-empty paragraph(s), {heads} heading(s), {len(tables)} table(s).")
        preview(texts)
        check_leftovers(texts)
        check_citation_placement(styled)
        report_fit(docx_fit(z))
        report_access(access_docx(z))
    elif ext == ".xlsx":
        sheets = sorted(n for n in names if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        if not sheets:
            fail("the workbook has no worksheets.")
        errors = []
        rows = 0
        formulas = 0
        for s in sheets:
            root = ET.fromstring(z.read(s))
            for c in root.iter():
                tag = c.tag.rsplit("}", 1)[-1]
                if tag == "row":
                    rows += 1
                elif tag == "c":
                    if any(ch.tag.endswith("}f") for ch in c):
                        formulas += 1
                    if c.get("t") == "e":
                        v = next((ch.text for ch in c if ch.tag.endswith("}v")), "")
                        errors.append(f"{s.rsplit('/', 1)[-1]}!{c.get('r')} = {v}")
        if errors:
            fail("cells hold errors: " + "; ".join(errors[:20]))
        print(f"OK: workbook — {len(sheets)} sheet(s), {rows} row(s), {formulas} formula cell(s).")
        if formulas:
            lint_formulas(z, sheets)
        report_access(access_xlsx(z, names))
        if formulas:
            print("NOTE: formulas are not computed until a spreadsheet program opens the file. "
                  "Run with --recalc to have LibreOffice calculate them and save the values.")
    elif ext == ".pptx":
        slides = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                        key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[-1]).group(1)))
        if not slides:
            fail("the presentation has no slides.")
        empty = []
        texts = []
        for s in slides:
            t = slide_text(z.read(s))
            if not t:
                empty.append(s.rsplit("/", 1)[-1])
            texts.append(t[:160])
        print(f"OK: presentation — {len(slides)} slide(s)" + (f"; slides with no text: {', '.join(empty)}" if empty else "") + ".")
        preview(texts)
        check_leftovers(texts)
        report_fit(pptx_fit(z, names))
        report_access(access_pptx(z, names))
        report_talk(talk_checks(z, names))


# Text a template or a draft leaves for a person to replace. Shipping it is the
# commonest content slip in a generated deck or document.
LEFTOVER = re.compile(
    r"(?i)lorem ipsum|\bx{3,}\b|\[(?:insert|add|your|todo|tbd)\b[^\]]*\]|\{\{[^{}]*\}\}"
    r"|\bTODO\b|\bTBD\b|click to (?:add|edit) (?:title|text|subtitle)|replace (?:these|this) with")


def check_leftovers(texts):
    hits = [t for t in texts if LEFTOVER.search(t)]
    if hits:
        print(f"LEFTOVER PLACEHOLDER TEXT in {len(hits)} place(s) — replace it with real content "
              "or remove it (never say the file is done while these remain):")
        for t in hits[:10]:
            m = LEFTOVER.search(t)
            a = max(0, m.start() - 40)
            print(f"  ...{t[a:m.end() + 40]}")


# ── FORMULAS ──────────────────────────────────────────────────────────────────
# Spilling array functions: LibreOffice cannot check them and a file written
# without Excel's spill metadata fills only the first cell.
BREAKS = ("XLOOKUP", "XMATCH", "FILTER", "SORT", "SORTBY", "UNIQUE", "SEQUENCE", "RANDARRAY",
          "LET", "LAMBDA", "VSTACK", "HSTACK", "TAKE", "DROP", "CHOOSECOLS", "CHOOSEROWS", "TEXTSPLIT")
# Post-2007 functions Excel stores as _xlfn.NAME — written bare they are #NAME?.
NEEDS_PREFIX = ("TEXTJOIN", "CONCAT", "IFS", "SWITCH", "MAXIFS", "MINIFS", "STDEV.S", "STDEV.P",
                "VAR.S", "VAR.P", "PERCENTILE.INC", "PERCENTILE.EXC", "QUARTILE.INC", "RANK.EQ",
                "NORM.DIST", "NORM.INV", "T.TEST", "T.DIST", "CHISQ.TEST", "IFNA", "DAYS", "ISOWEEKNUM")
REF = re.compile(r"(?<![A-Za-z_.\d$])(\$?)([A-Z]{1,3})(\$?)(\d+)(?![\d(A-Za-z_])")


def col_number(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def split_ref(a1):
    m = re.match(r"([A-Z]+)(\d+)$", a1 or "")
    return (col_number(m.group(1)), int(m.group(2))) if m else (None, None)


def relative_form(formula, c, r):
    """The formula with each reference relative to its own cell (R1C1-like),
    so =SUM(B2:B9) in B10 and =SUM(C2:C9) in C10 read the same."""
    body = re.sub(r'"[^"]*"', '""', formula)
    def sub(m):
        cc = m.group(2) if m.group(1) else f"C[{col_number(m.group(2)) - c}]"
        rr = m.group(4) if m.group(3) else f"R[{int(m.group(4)) - r}]"
        return f"{rr}{cc}"
    return REF.sub(sub, body)


def lint_formulas(z, sheets):
    problems = []
    names = {}
    try:
        names = {v: k for k, v in sheet_parts(z).items()}
    except Exception:  # noqa: BLE001
        pass
    for part in sheets:
        sheet = names.get(part, part.rsplit("/", 1)[-1])
        cells = {}   # (col, row) -> ("f", relative form, text) | ("n", value)
        shared = {}
        for c in ET.fromstring(z.read(part)).iter(f"{{{NS_SML}}}c"):
            col, row = split_ref(c.get("r"))
            if col is None:
                continue
            f = c.find(f"{{{NS_SML}}}f")
            if f is not None:
                text = f.text or ""
                if f.get("t") == "shared":
                    if text:
                        shared[f.get("si")] = (relative_form(text, col, row), text)
                    else:
                        cells[(col, row)] = ("f", ("shared", f.get("si")), "")
                        continue
                cells[(col, row)] = ("f", relative_form(text, col, row), text)
                upper = re.sub(r'"[^"]*"', '""', text).upper()
                bad = [fn for fn in BREAKS if re.search(rf"(?<![A-Z._]){re.escape(fn)}\(", upper)]
                if bad:
                    problems.append(f"{sheet}!{c.get('r')}: {', '.join(bad)} — breaks in a file a script writes "
                                    "(#NAME? or one filled cell); use INDEX/MATCH, or sort/filter in Python first")
                bare = [fn for fn in NEEDS_PREFIX if re.search(rf"(?<![A-Z._]){re.escape(fn)}\(", upper)]
                if bare:
                    problems.append(f"{sheet}!{c.get('r')}: write {', '.join('_xlfn.' + b for b in bare)} — "
                                    "without the prefix Excel shows #NAME?")
                if re.search(r"(?<!['A-Za-z0-9_])[A-Za-z][\w.]* [\w. ]+!\$?[A-Z]+\$?\d", text):
                    problems.append(f"{sheet}!{c.get('r')}: a sheet name with a space must be quoted: ='Raw data'!B5")
            else:
                v = c.find(f"{{{NS_SML}}}v")
                if v is not None and c.get("t", "n") == "n":
                    cells[(col, row)] = ("n", v.text)
        def form(cell):
            if cell is None or cell[0] != "f":
                return None
            return shared.get(cell[1][1], (None,))[0] if isinstance(cell[1], tuple) else cell[1]
        for (col, row), cell in sorted(cells.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            for (dc, dr), along in (((1, 0), "row"), ((0, 1), "column")):
                before = form(cells.get((col - dc, row - dr)))
                after = form(cells.get((col + dc, row + dr)))
                if not before or before != after:
                    continue
                ref = f"{sheet}!{c_letters(col)}{row}"
                if cell[0] == "n":
                    problems.append(f"{ref}: a typed number ({cell[1]}) between matching formulas in its {along} "
                                    "— should it be the same formula?")
                elif form(cell) != before:
                    problems.append(f"{ref}: its formula differs from the matching ones on both sides in its "
                                    f"{along} — check it is meant to")
    if problems:
        print(f"FORMULA WARNINGS — {len(problems)} (check each; fix the real ones):")
        for p in list(dict.fromkeys(problems))[:20]:
            print(f"  {p}")


def c_letters(n):
    out = ""
    while n:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


# ── ACCESSIBILITY ─────────────────────────────────────────────────────────────
NS_DEC = "http://schemas.microsoft.com/office/drawing/2017/decorative"
NS_XDR = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"


def report_access(problems):
    if problems:
        print(f"ACCESSIBILITY — {len(problems)} issue(s) (what Office's Accessibility Checker flags; "
              "fix them unless the user said not to):")
        for msg in problems[:15]:
            print(f"  {msg}")
        if len(problems) > 15:
            print(f"  … {len(problems) - 15} more")


def needs_alt(cnvpr):
    """A picture, chart or graphic with no alt text and not marked decorative."""
    if cnvpr is None:
        return False
    alt = (cnvpr.get("descr") or "").strip() or (cnvpr.get("title") or "").strip()
    # python-pptx and python-docx fill in the file name, which tells a screen
    # reader user nothing: that is no alt text.
    if alt and not re.fullmatch(r"(?i)[\w .-]+\.(png|jpe?g|gif|bmp|tiff?|emf|wmf|svg|webp)", alt):
        return False
    return not any(el.get("val") in ("1", "true") for el in cnvpr.iter(f"{{{NS_DEC}}}decorative"))


def luminance(hex_):
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _srgb(el):
    """An explicit solid colour directly under el (spPr / rPr / tcPr / bg)."""
    if el is None:
        return None
    fill = el.find(f"{{{NS_A}}}solidFill/{{{NS_A}}}srgbClr")
    return fill.get("val").upper() if fill is not None and fill.get("val") else None


def shown_number(root):
    """The text of the builder's slide-number box (step pages share it)."""
    for sp in root.iter(f"{{{NS_P}}}sp"):
        nv = sp.find(f".//{{{NS_P}}}cNvPr")
        if nv is not None and nv.get("name") == "Slide number":
            return "".join(t.text or "" for t in sp.iter(f"{{{NS_A}}}t")).strip() or None
    return None


def access_pptx(z, names):
    problems, titles, prev_title, prev_num = [], {}, None, None
    for show, part in slide_show_order(z):
        if part not in names:
            continue
        root = ET.fromstring(z.read(part))
        tag = f"slide {show}"
        bg = root.find(f".//{{{NS_P}}}bg/{{{NS_P}}}bgPr")
        slide_bg = _srgb(bg)
        title = None
        for sp in root.iter():
            kind = local(sp)
            if kind in ("pic", "graphicFrame"):
                cnv = sp.find(f".//{{{NS_P}}}cNvPr")
                if sp.find(f".//{{{NS_A}}}tbl") is not None:
                    tblpr = sp.find(f".//{{{NS_A}}}tblPr")
                    if tblpr is None or tblpr.get("firstRow") not in ("1", "true"):
                        problems.append(f"{tag}: a table with no header row marked (Table Design → Header Row)")
                elif needs_alt(cnv):
                    what = "a chart" if sp.find(f".//{{{NS_A}}}graphicData[@uri='http://schemas.openxmlformats.org/drawingml/2006/chart']") is not None else (
                        "a picture" if kind == "pic" else "a graphic")
                    problems.append(f"{tag}: {what} has no alt text (or mark it decorative)")
            if kind != "sp":
                continue
            ph = _ph(sp)
            words = " ".join(" ".join(t.text or "" for t in sp.iter(f"{{{NS_A}}}t")).split())
            if ph and ph[0] in ("title", "ctrTitle") and words:
                title = words
            fill = _srgb(sp.find(f"{{{NS_P}}}spPr")) or (slide_bg if sp.find(f"{{{NS_P}}}spPr/{{{NS_A}}}noFill") is None else slide_bg)
            if not fill:
                continue
            for r in sp.iter(f"{{{NS_A}}}r"):
                rpr = r.find(f"{{{NS_A}}}rPr")
                colour = _srgb(rpr)
                text_ = (r.find(f"{{{NS_A}}}t").text or "").strip() if r.find(f"{{{NS_A}}}t") is not None else ""
                if not colour or not text_:
                    continue
                size = int(rpr.get("sz", 1800)) / 100
                large = size >= 18 or (size >= 14 and rpr.get("b") == "1")
                ratio = contrast(colour, fill)
                if ratio < (3.0 if large else 4.5):
                    problems.append(f"{tag}: {text_[:30]!r} is #{colour} on #{fill} — contrast {ratio:.1f}:1, "
                                    f"needs {3.0 if large else 4.5}:1")
                    break
        num = shown_number(root)
        if title and title == prev_title and num and num == prev_num:
            continue  # a build step (Beamer-style overlay): same title, same slide number
        prev_title, prev_num = title, num
        if not title:
            problems.append(f"{tag}: no slide title (screen readers and the outline navigate by it; "
                            "a visual-only slide can keep a title placeholder off-slide)")
        else:
            titles.setdefault(title, []).append(show)
    for title, shows in titles.items():
        if len(shows) > 1:
            problems.append(f"slides {', '.join(map(str, shows))}: the same title {title[:40]!r} — "
                            "add (1), (2) or say what differs")
    return problems


def access_docx(z):
    problems = []
    root = ET.fromstring(z.read("word/document.xml"))
    for n, doc_pr in enumerate((el for el in root.iter() if local(el) == "docPr"), start=1):
        if needs_alt(doc_pr):
            problems.append(f"picture {n} ({doc_pr.get('name', '')}) has no alt text (or mark it decorative)")
    levels, words = [], 0
    for p in root.iter(f"{{{NS_W}}}p"):
        style = p.find(f"{{{NS_W}}}pPr/{{{NS_W}}}pStyle")
        m = re.match(r"(?i)heading\s*(\d)", style.get(f"{{{NS_W}}}val", "")) if style is not None else None
        text_ = "".join(t.text or "" for t in p.iter(f"{{{NS_W}}}t"))
        if m and text_.strip():
            levels.append((int(m.group(1)), text_.strip()))
        else:
            words += len(text_.split())
    if words > 800 and not levels:
        problems.append(f"{words} words and no headings: use Word's Heading styles (# in Markdown) so "
                        "readers and the Navigation pane can move through it")
    for (a, _), (b, t) in zip(levels, levels[1:]):
        if b > a + 1:
            problems.append(f"heading {t[:40]!r} is level {b} straight after level {a} — a level is skipped")
            break
    for n, tbl in enumerate(root.iter(f"{{{NS_W}}}tbl"), start=1):
        first = tbl.find(f"{{{NS_W}}}tr")
        header = first is not None and first.find(f"{{{NS_W}}}trPr/{{{NS_W}}}tblHeader") is not None
        look = tbl.find(f"{{{NS_W}}}tblPr/{{{NS_W}}}tblLook")
        if look is not None and (look.get(f"{{{NS_W}}}firstRow") in ("1", "true") or
                                 int(look.get(f"{{{NS_W}}}val", "0") or "0", 16) & 0x20):
            header = True
        rows = len(tbl.findall(f"{{{NS_W}}}tr"))
        if not header and rows > 2:
            problems.append(f"table {n} has no header row marked (Table Properties → Row → "
                            "Repeat as header row)")
    return problems


def access_xlsx(z, names):
    problems = []
    try:
        sheets = sheet_parts(z)
    except Exception:  # noqa: BLE001
        sheets = {}
    for name, part in sheets.items():
        if re.match(r"(?i)^sheet\d*$", name):
            problems.append(f"sheet {name!r}: give it a name that says what it holds")
        if part in names:
            merged = ET.fromstring(z.read(part)).find(f"{{{NS_SML}}}mergeCells")
            if merged is not None and len(merged):
                problems.append(f"sheet {name!r}: {len(merged)} merged range(s) — screen readers and "
                                "sorting trip on them; centre across the selection instead")
    for part in sorted(n for n in names if re.match(r"xl/drawings/drawing\d+\.xml$", n)):
        for cnv in ET.fromstring(z.read(part)).iter(f"{{{NS_XDR}}}cNvPr"):
            if needs_alt(cnv):
                problems.append(f"{cnv.get('name') or 'a chart or picture'} ({part.rsplit('/', 1)[-1]}) has no alt text")
    return problems


# ── TALK CHECKS ───────────────────────────────────────────────────────────────
TOPIC_TITLES = re.compile(r"(?i)^(results?|methods?|methodology|introduction|background|motivation|"
                          r"discussion|conclusions?|summary|overview|outline|agenda|data|analysis|aims?|"
                          r"objectives?|approach|findings|future work|limitations|study (area|site|design)|"
                          r"experimental (setup|design)|materials and methods|key (results|findings))\s*[:.]?$")
EXEMPT_TITLES = re.compile(r"(?i)^(acknowledge?ments?|thanks?|thank you.*|questions\??|references|bibliography|"
                           r"backup( slides)?|appendix.*|contact|funding|disclosures?|outline|agenda|contents)\b")
SMALL_OK = ("Citation", "Footer", "Slide number", "Caption", "References")


def report_talk(problems):
    if problems:
        print(f"TALK CHECKS — {len(problems)} (what makes slides work in a talk; fix them unless the user "
              "asked for this form):")
        for msg in problems[:15]:
            print(f"  {msg}")
        if len(problems) > 15:
            print(f"  … {len(problems) - 15} more")


def slide_title(z, part):
    root = ET.fromstring(z.read(part))
    for sp in root.iter(f"{{{NS_P}}}sp"):
        ph = _ph(sp)
        if ph and ph[0] in ("title", "ctrTitle"):
            return " ".join(" ".join(t.text or "" for t in sp.iter(f"{{{NS_A}}}t")).split())
    return ""


def talk_checks(z, names):
    problems, numbered = [], 0
    order = slide_show_order(z)
    titles = [slide_title(z, part) if part in names else "" for _, part in order]
    for show, part in order:
        if part not in names:
            continue
        root = ET.fromstring(z.read(part))
        dark = root.find(f".//{{{NS_P}}}bg//{{{NS_A}}}solidFill") is not None
        title, words, small = "", 0, []
        # A result figure: a picture that is not a logo, an icon, a QR code or an equation.
        figures = [p for p in root.iter(f"{{{NS_P}}}pic")
                   if not re.match(r"(?i)(equation|qr code)|.*\blogo$", (p.find(f".//{{{NS_P}}}cNvPr").get("descr") or ""))
                   and not any(e.get("val") == "1" for e in p.iter(f"{{{NS_DEC}}}decorative"))]
        # Two rows a listener cannot tell apart ("LoRA", "LoRA"). A paper's table can
        # leave the difference to another column; a slide is read in seconds, so the
        # label carries it (its size or setting — only what the source states).
        for tbl in root.iter(f"{{{NS_A}}}tbl"):
            labels = []
            for tr in list(tbl.iter(f"{{{NS_A}}}tr"))[1:]:
                tc = tr.find(f"{{{NS_A}}}tc")
                label = " ".join(" ".join(t.text or "" for t in tc.iter(f"{{{NS_A}}}t")).split()) if tc is not None else ""
                if label:
                    labels.append(label)
            dup = sorted({l for l in labels if labels.count(l) > 1})
            if dup:
                problems.append(f"slide {show}: table rows with the same label {', '.join(repr(d) for d in dup[:3])} — "
                                "put what differs into each label, from the source's own columns (\"LoRA (4.7M)\", \"LoRA (37.7M)\")")
        names_on = [(c.get("name") or "") for c in root.iter(f"{{{NS_P}}}cNvPr")]
        marked = any(n.startswith(("Callout", "Reading")) for n in names_on) or root.find(f".//{{{NS_A}}}tailEnd") is not None
        for sp in root.iter(f"{{{NS_P}}}sp"):
            name = (sp.find(f".//{{{NS_P}}}cNvPr").get("name") if sp.find(f".//{{{NS_P}}}cNvPr") is not None else "") or ""
            text = " ".join(" ".join(t.text or "" for t in sp.iter(f"{{{NS_A}}}t")).split())
            ph = _ph(sp)
            if any(f.get("type") == "slidenum" for f in sp.iter(f"{{{NS_A}}}fld")) or name == "Slide number":
                numbered += 1
                continue
            if ph and ph[0] in ("title", "ctrTitle"):
                title = text
                continue
            if name.startswith(SMALL_OK):
                continue
            words += len(text.split())
            body = sp.find(f"{{{NS_P}}}txBody")
            if body is not None:
                paras = [p for p in body.findall(f"{{{NS_A}}}p") if "".join(t.text or "" for t in p.iter(f"{{{NS_A}}}t")).strip()]
                if ph and ph[0] in ("body", "obj") and len(paras) > 3:
                    problems.append(f"slide {show}: a list of {len(paras)} items — at most 3; turn the rest into evidence or another slide")
                for r in sp.iter(f"{{{NS_A}}}rPr"):
                    sz = r.get("sz")
                    if sz and int(sz) < 1800 and text:
                        small.append(f"{int(sz) / 100:g} pt")
                        break
        if show == 1 or dark:
            continue  # the title slide and section dividers
        if not title or EXEMPT_TITLES.match(title):
            continue
        if TOPIC_TITLES.match(title) or len(title.split()) <= 2:
            problems.append(f"slide {show}: headline {title!r} is a topic — make it the takeaway as a sentence "
                            "(\"Oscillation doubled iron release\")")
        elif len(title.split()) > 22:
            problems.append(f"slide {show}: headline is {len(title.split())} words — keep it to two lines (≤ ~15 words)")
        if words > 40:
            problems.append(f"slide {show}: {words} words besides the headline — at most ~40, or the audience reads instead of listening")
        if small:
            problems.append(f"slide {show}: text at {small[0]} — under 18 pt is unreadable in a room")
        overlay_next = show < len(titles) and titles[show] == title  # a build step: the callout comes on a later page
        backup = (shown_number(root) or "").startswith("B") or re.match(r"(?i)^(backup|appendix)", title)
        if figures and not marked and not overlay_next and not backup:
            problems.append(f"slide {show}: a result figure with nothing pointing at the finding — add a callout "
                            "(band, arrow, box) or the key readings beside it")
    if len(order) > 3 and numbered < (len(order) - 1) // 2:
        problems.append("no slide numbers — the audience asks \"can you go back to slide 7?\"")
    return problems


NUM = re.compile(r"(?<![\w.])[-−]?\d[\d,]*(?:\.\d+)?")


def numbers_in(text):
    out = set()
    for m in NUM.finditer(text.replace("\u2212", "-").replace("\u00a0", " ")):
        raw = m.group(0).replace(",", "")
        try:
            out.add(abs(float(raw)))
        except ValueError:
            pass
    return out


UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}


def spelled_numbers(text):
    """Numbers a paper writes in words ("Twenty-four cores", "three treatments")."""
    out = set()
    words = re.findall(r"[a-z]+(?:-[a-z]+)?", text.lower())
    for w in words:
        parts = w.split("-")
        if parts[0] in TENS:
            out.add(float(TENS[parts[0]] + (UNITS.index(parts[1]) if len(parts) == 2 and parts[1] in UNITS[1:10] else 0)))
        elif w in UNITS:
            out.add(float(UNITS.index(w)))
        elif w in ("hundred", "thousand"):
            out.add(100.0 if w == "hundred" else 1000.0)
    return out


def source_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        with zipfile.ZipFile(path) as z:
            return " ".join(t.text or "" for t in ET.fromstring(z.read("word/document.xml")).iter() if local(t) == "t")
    if ext == ".pdf":
        pymupdf = load_pymupdf()
        if pymupdf is None:
            return None
        return " ".join(p.get_text() for p in pymupdf.open(path))
    if ext == ".pptx":
        with zipfile.ZipFile(path) as z:
            return " ".join(t.text or "" for n in z.namelist() if n.startswith("ppt/slides/slide")
                            for t in ET.fromstring(z.read(n)).iter() if local(t) == "t")
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def check_source(path, ext, source):
    """Every number in the deck/document that the source does not contain."""
    text = source_text(source)
    if text is None:
        print("SOURCE CHECK SKIPPED: could not read the source's text.")
        return
    have = numbers_in(text) | spelled_numbers(text)
    def known(v):
        if v in have or v < 1 and v * 100 in have or v * 100 in have or v / 100 in have:
            return True
        # a rounded form of a source number: 1.3 for 1.32, 2.4 for 2.43 …
        return any(abs(v - h) <= 0.5 * 10 ** -max(len(f"{v:g}".partition(".")[2]), 0) and v != round(v) for h in have)
    missing = []
    with zipfile.ZipFile(path) as z:
        if ext == ".pptx":
            for show, part in slide_show_order(z):
                root = ET.fromstring(z.read(part))
                skip = {id(t) for sp in root.iter(f"{{{NS_P}}}sp")
                        if (sp.find(f".//{{{NS_P}}}cNvPr") is not None and
                            (sp.find(f".//{{{NS_P}}}cNvPr").get("name") or "").startswith(("Slide number", "Footer")))
                        for t in sp.iter(f"{{{NS_A}}}t")}
                text_ = " ".join(t.text or "" for t in root.iter(f"{{{NS_A}}}t") if id(t) not in skip)
                rels = part_rels(z, part)
                for kind, target in rels.values():
                    if kind == "chart" and target in z.namelist():
                        text_ += " " + " ".join(v.text or "" for v in ET.fromstring(z.read(target)).iter()
                                                if local(v) == "v" and v.text and re.match(r"^-?[\d.]+(E-?\d+)?$", v.text))
                for v in sorted(numbers_in(text_)):
                    if show == 1 and v == round(v) and 1900 <= v <= 2100:
                        continue  # the talk's date on the title slide
                    if not known(v) and not (v == round(v) and v <= 10):
                        entry = f"{v:g}"
                        # a build's step pages repeat a number: name it once
                        if not any(m.endswith(f": {entry}") for m in missing[-3:]):
                            missing.append(f"slide {show}: {entry}")
        else:
            body = " ".join(t.text or "" for t in ET.fromstring(z.read("word/document.xml")).iter() if local(t) == "t")
            missing = [f"{v:g}" for v in sorted(numbers_in(body)) if not known(v) and not (v == round(v) and v <= 10)]
    if missing:
        print(f"NOT IN THE SOURCE — {len(missing)} number(s) {os.path.basename(source)} does not have "
              "(check each against the source; never show a number it does not support):")
        for m in missing[:20]:
            print(f"  {m}")
    else:
        print(f"SOURCE OK: every number on it is in {os.path.basename(source)}.")


# ── FIT ───────────────────────────────────────────────────────────────────────
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS_WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
EMU_PT, EMU_IN = 12700, 914400
FIT_SLACK = 1.15  # an estimate: only clearly-too-much text is named


def report_fit(problems):
    if problems:
        print(f"MAY NOT FIT — {len(problems)} place(s) (an estimate from glyph widths; LOOK at "
              "these in the render, then shorten, split, or enlarge the box):")
        for msg in problems[:15]:
            print(f"  {msg}")
        if len(problems) > 15:
            print(f"  … {len(problems) - 15} more")


def part_rels(z, part):
    """{rId: (type, resolved part name)} for a part."""
    folder, name = part.rsplit("/", 1)
    rels = f"{folder}/_rels/{name}.rels"
    out = {}
    if rels not in z.namelist():
        return out
    for r in ET.fromstring(z.read(rels)):
        target = r.get("Target", "")
        if r.get("TargetMode") == "External":
            continue
        parts = (folder.split("/") if not target.startswith("/") else []) + target.lstrip("/").split("/")
        stack = []
        for seg in parts:
            if seg == "..":
                stack and stack.pop()
            elif seg and seg != ".":
                stack.append(seg)
        out[r.get("Id")] = (r.get("Type", "").rsplit("/", 1)[-1], "/".join(stack))
    return out


def slide_show_order(z):
    """[(show number, slide part)] in the order the deck shows them."""
    pres = ET.fromstring(z.read("ppt/presentation.xml"))
    rels = part_rels(z, "ppt/presentation.xml")
    out = []
    for sid in pres.iter(f"{{{NS_P}}}sldId"):
        rel = rels.get(sid.get(f"{{{NS_R}}}id"))
        if rel:
            out.append((len(out) + 1, rel[1]))
    return out


def _ph(sp):
    ph = sp.find(f".//{{{NS_P}}}nvPr/{{{NS_P}}}ph")
    if ph is None:
        return None
    return (ph.get("type", "body"), ph.get("idx"))


def _xfrm(sp):
    x = sp.find(f"{{{NS_P}}}spPr/{{{NS_A}}}xfrm")
    if x is None:
        x = sp.find(f"{{{NS_P}}}xfrm")  # a graphicFrame keeps its own
    if x is None:
        return None
    off, ext = x.find(f"{{{NS_A}}}off"), x.find(f"{{{NS_A}}}ext")
    if off is None or ext is None:
        return None
    return [int(off.get("x", 0)), int(off.get("y", 0)), int(ext.get("cx", 0)), int(ext.get("cy", 0))]


def _placeholders(root):
    return [(k, sp) for sp in root.iter(f"{{{NS_P}}}sp") if (k := _ph(sp))]


def _match_ph(key, candidates):
    kind, idx = key
    family = {"ctrTitle": "title", "subTitle": "body", "obj": "body"}
    for k, sp in candidates:
        if idx is not None and k[1] == idx:
            return sp
    for k, sp in candidates:
        if k[0] == kind or family.get(k[0], k[0]) == family.get(kind, kind):
            return sp
    return None


def _lvl_size(container, lvl):
    """defRPr sz (points) at a list level in an lstStyle / txStyles block."""
    if container is None:
        return None
    el = container.find(f"{{{NS_A}}}lvl{lvl + 1}pPr/{{{NS_A}}}defRPr")
    if el is None:
        el = container.find(f"{{{NS_P}}}lvl{lvl + 1}pPr/{{{NS_A}}}defRPr")
    if el is not None and el.get("sz"):
        return int(el.get("sz")) / 100
    return None


def _char_em(ch):
    o = ord(ch)
    if o >= 0x2E80:                       # CJK, full width
        return 1.0
    if ch in "il.,:;'|!·ijtf ":
        return 0.3
    if ch.isupper() or ch in "mwMW@%":
        return 0.68
    return 0.5


def _text_height(paras, width_pt, default_size, scale=1.0, wrap=True):
    """Points a list of (text, size, bold, marL_pt, before, after, line%) needs."""
    total = 0.0
    widest = 0.0
    for text, size, bold, mar, before, after, line in paras:
        size = (size or default_size) * scale
        w = sum(_char_em(c) for c in text) * size * (1.06 if bold else 1.0)
        avail = max(width_pt - mar, size)
        lines = 1 if not wrap else max(1, -(-w * 1.04 // avail))
        widest = max(widest, w + mar)
        total += lines * size * 1.2 * line + (before + after) * scale
    return total, widest


def _paragraphs(tx_body, size_for):
    out = []
    for p in tx_body.findall(f"{{{NS_A}}}p"):
        ppr = p.find(f"{{{NS_A}}}pPr")
        lvl = int(ppr.get("lvl", 0)) if ppr is not None else 0
        mar = int(ppr.get("marL", 0)) / EMU_PT if ppr is not None else 0
        def spc(tag):
            el = ppr.find(f"{{{NS_A}}}{tag}/{{{NS_A}}}spcPts") if ppr is not None else None
            return int(el.get("val")) / 100 if el is not None else 0.0
        ln = ppr.find(f"{{{NS_A}}}lnSpc/{{{NS_A}}}spcPct") if ppr is not None else None
        line = int(ln.get("val")) / 100000 if ln is not None else 1.0
        text, size, bold = "", None, False
        for r in p:
            if local(r) in ("r", "fld"):
                t = r.find(f"{{{NS_A}}}t")
                text += (t.text or "") if t is not None else ""
                rpr = r.find(f"{{{NS_A}}}rPr")
                if rpr is not None and rpr.get("sz"):
                    size = max(size or 0, int(rpr.get("sz")) / 100)
                bold = bold or (rpr is not None and rpr.get("b") == "1")
            elif local(r) == "br":
                text += "\n"
        for chunk in (text.split("\n") or [""]):
            out.append((chunk, size or size_for(lvl), bold, mar, spc("spcBef"), spc("spcAft"), line))
    return out


def pptx_fit(z, names):
    try:
        pres = ET.fromstring(z.read("ppt/presentation.xml"))
        sz = pres.find(f"{{{NS_P}}}sldSz")
        slide_w, slide_h = int(sz.get("cx")), int(sz.get("cy"))
    except Exception:  # noqa: BLE001 — no size, nothing to measure against
        return []
    default_style = pres.find(f"{{{NS_P}}}defaultTextStyle")
    problems = []
    for show, part in slide_show_order(z):
        if part not in names:
            continue
        root = ET.fromstring(z.read(part))
        rels = part_rels(z, part)
        layout_part = next((t for k, t in rels.values() if k == "slideLayout"), None)
        layout = ET.fromstring(z.read(layout_part)) if layout_part in names else None
        master_part = next((t for k, t in part_rels(z, layout_part).values() if k == "slideMaster"), None) if layout_part else None
        master = ET.fromstring(z.read(master_part)) if master_part in names else None
        styles = master.find(f"{{{NS_P}}}txStyles") if master is not None else None
        tag = f"slide {show}"
        for sp in root.iter():
            kind = local(sp)
            if kind not in ("sp", "graphicFrame", "pic", "cxnSp"):
                continue
            key = _ph(sp)
            inherited = [m for m in ((_match_ph(key, _placeholders(layout)) if key and layout is not None else None),
                                     (_match_ph(key, _placeholders(master)) if key and master is not None else None)) if m is not None]
            box = _xfrm(sp) or next((b for b in map(_xfrm, inherited) if b), None)
            if not box or kind == "cxnSp":
                continue
            x, y, cx, cy = box
            label = (" ".join(" ".join(t.text or "" for t in sp.iter(f"{{{NS_A}}}t")).split())[:40]
                     or {"pic": "a picture", "graphicFrame": "a table/chart"}.get(kind, "a shape"))
            if x + cx > slide_w * 1.01 or y + cy > slide_h * 1.01 or x < -slide_w * 0.01 or y < -slide_h * 0.01:
                problems.append(f"{tag}: {label!r} runs off the slide")
                continue
            if kind == "graphicFrame":
                tbl = sp.find(f".//{{{NS_A}}}tbl")
                if tbl is None:
                    continue
                cols = [int(g.get("w", 0)) / EMU_PT for g in tbl.iter(f"{{{NS_A}}}gridCol")]
                height = 0.0
                for tr in tbl.findall(f"{{{NS_A}}}tr"):
                    row = int(tr.get("h", 0)) / EMU_PT
                    for col_w, tc in zip(cols, tr.findall(f"{{{NS_A}}}tc")):
                        body = tc.find(f"{{{NS_A}}}txBody")
                        if body is not None:
                            need, _ = _text_height(_paragraphs(body, lambda lvl: 18.0), col_w - 14.4, 18.0)
                            row = max(row, need + 7.2)
                    height += row
                if (y / EMU_PT + height) > slide_h / EMU_PT * 1.02:
                    problems.append(f"{tag}: a table {height / 72:.1f} in tall from {y / EMU_IN:.1f} in "
                                    f"runs past the slide's bottom ({slide_h / EMU_IN:.1f} in)")
                continue
            body = sp.find(f"{{{NS_P}}}txBody")
            if body is None or not "".join(t.text or "" for t in body.iter(f"{{{NS_A}}}t")).strip():
                continue
            bpr = body.find(f"{{{NS_A}}}bodyPr")
            ins = lambda a, d: int(bpr.get(a, d)) / EMU_PT if bpr is not None else d / EMU_PT  # noqa: E731
            width = cx / EMU_PT - ins("lIns", 91440) - ins("rIns", 91440)
            height = cy / EMU_PT - ins("tIns", 45720) - ins("bIns", 45720)
            wrap = bpr is None or bpr.get("wrap") != "none"
            norm = bpr.find(f"{{{NS_A}}}normAutofit") if bpr is not None else None
            grows = bpr is not None and bpr.find(f"{{{NS_A}}}spAutoFit") is not None
            scale = int(norm.get("fontScale", 100000)) / 100000 if norm is not None else 1.0
            ph_type = key[0] if key else None
            block = None
            if styles is not None:
                block = styles.find(f"{{{NS_P}}}titleStyle" if ph_type in ("title", "ctrTitle")
                                    else f"{{{NS_P}}}bodyStyle" if key else f"{{{NS_P}}}otherStyle")
            def size_for(lvl, sp=sp):
                for src in [sp, *inherited]:
                    v = _lvl_size(src.find(f"{{{NS_P}}}txBody/{{{NS_A}}}lstStyle"), lvl)
                    if v:
                        return v
                return _lvl_size(block, lvl) or _lvl_size(default_style, lvl) or 18.0
            need, widest = _text_height(_paragraphs(body, size_for), width, 18.0, scale, wrap)
            if not wrap and widest > width * FIT_SLACK:
                problems.append(f"{tag}: {label!r} is about {widest / 72:.1f} in wide on one line; "
                                f"its box is {width / 72:.1f} in")
            elif grows:
                if y / EMU_PT + need > slide_h / EMU_PT * 1.02:
                    problems.append(f"{tag}: {label!r} grows to about {need / 72:.1f} in and runs past "
                                    "the slide's bottom")
            elif need > height * (FIT_SLACK if norm is None else 1.6):
                problems.append(f"{tag}: {label!r} needs about {need / 72:.1f} in; its box is "
                                f"{height / 72:.1f} in tall")
    return problems


def docx_fit(z):
    root = ET.fromstring(z.read("word/document.xml"))
    body = root.find(f"{{{NS_W}}}body")
    if body is None:
        return []
    def text_width(sect):
        if sect is None:
            return None
        pg, mar = sect.find(f"{{{NS_W}}}pgSz"), sect.find(f"{{{NS_W}}}pgMar")
        if pg is None or mar is None:
            return None
        return (int(pg.get(f"{{{NS_W}}}w", 12240)) - int(mar.get(f"{{{NS_W}}}left", 1440))
                - int(mar.get(f"{{{NS_W}}}right", 1440))) / 20  # twips → pt
    # Each block belongs to the section whose sectPr comes after it.
    blocks, sections, pending = [], [], []
    for el in body:
        pending.append(el)
        sect = el.find(f"{{{NS_W}}}pPr/{{{NS_W}}}sectPr") if local(el) == "p" else (el if local(el) == "sectPr" else None)
        if sect is not None:
            sections.append((list(pending), text_width(sect)))
            pending = []
    if pending and sections:
        sections[-1] = (sections[-1][0] + pending, sections[-1][1])
    problems, n_table, n_pic = [], 0, 0
    for els, width in sections:
        if not width:
            continue
        for el in els:
            for tbl in ([el] if local(el) == "tbl" else []) + [t for t in el.iter(f"{{{NS_W}}}tbl") if t is not el]:
                n_table += 1
                cols = [int(g.get(f"{{{NS_W}}}w", 0)) / 20 for g in tbl.iter(f"{{{NS_W}}}gridCol")]
                tw = tbl.find(f"{{{NS_W}}}tblPr/{{{NS_W}}}tblW")
                stated = int(tw.get(f"{{{NS_W}}}w", 0)) / 20 if tw is not None and tw.get(f"{{{NS_W}}}type") == "dxa" else 0
                rows = [sum(int(w.get(f"{{{NS_W}}}w", 0)) / 20 for w in tr.iter(f"{{{NS_W}}}tcW")
                            if w.get(f"{{{NS_W}}}type") == "dxa") for tr in tbl.findall(f"{{{NS_W}}}tr")]
                wide = max([sum(cols), stated, *rows])
                if wide > width * 1.03:
                    problems.append(f"table {n_table} is {wide / 72:.1f} in wide; the page's text area is "
                                    f"{width / 72:.1f} in — narrow its columns or make that section landscape")
            for ext in el.iter(f"{{{NS_WP}}}extent"):
                n_pic += 1
                if int(ext.get("cx", 0)) / EMU_PT > width * 1.03:
                    problems.append(f"picture {n_pic} is {int(ext.get('cx')) / EMU_IN:.1f} in wide; the text "
                                    f"area is {width / 72:.1f} in")
    return problems


# An author-date citation: "(Deng et al., 2026)", "(Tanil & Yong, 2020; King
# et al., 2024)", "(Smith, 2019, p. 4)" — a name, a comma, then a year.
CITE = r"\((?=[^()]*[A-Z])[^()]*?,\s*(?:\d{4}[a-z]?|n\.d\.)[^()]*\)"
CITE_AFTER_STOP = re.compile(r"[.!?][\'\"\u201d\u2019]?\s+" + CITE)
CITES_STUCK = re.compile(CITE + r"\s*" + CITE)
REFERENCES = re.compile(r"(?i)^\s*(references?|bibliography|works cited|reference list|literature cited)\s*$")


def check_citation_placement(paras):
    """APA, like every author-date style, puts a parenthetical citation INSIDE
    its sentence, before the full stop — "...were distracted (Deng et al.,
    2026)." — and gives one sentence one group: "(A, 2020; B, 2021)". A
    citation after the stop belongs to no sentence, so a draft with every
    citation outside must not pass an "APA check". Block quotes
    are the exception, and the reference list holds no in-text citations."""
    after, stuck, count, in_refs = [], [], 0, False
    for style, text in paras:
        if re.match(r"(?i)^(heading|title)", style) or REFERENCES.match(text):
            in_refs = bool(REFERENCES.match(text))
            continue
        if in_refs or re.search(r"(?i)quote|block", style):
            continue
        count += len(re.findall(CITE, text))
        after += [text[max(0, m.start() - 50):m.end()].strip() for m in CITE_AFTER_STOP.finditer(text)]
        stuck += [m.group(0) for m in CITES_STUCK.finditer(text)]
    if not count:
        return
    if not after and not stuck:
        print(f"OK: citations — {count} in-text citation(s), each inside its sentence.")
        return
    if after:
        print(f"CITATIONS OUTSIDE THE SENTENCE: {len(after)} in-text citation(s) come after the full stop. "
              "APA (and every author-date style) puts them inside it: \"...text (Author, Year).\" Move each before its sentence's stop:")
        for a in after[:10]:
            print(f"  ...{a}")
    if stuck:
        print(f"CITATION GROUPS SIDE BY SIDE: {len(stuck)} place(s). One sentence gets one group, "
              "\"(A, 2020; B, 2021)\" — merge them, or move each to the sentence it supports:")
        for g in stuck[:10]:
            print(f"  {g}")


def preview(texts, n=8):
    for t in texts[:n]:
        print(f"  | {t[:160]}")
    if len(texts) > n:
        print(f"  | … {len(texts) - n} more")


# ── 2. SCHEMA ────────────────────────────────────────────────────────────────

SCHEMA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schemas")
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
XML_NS = "http://www.w3.org/XML/1998/namespace"
# Root element namespace → the schema that defines it. Transitional and
# Strict use different namespaces, so the file's own namespace picks the set.
_T = "ecma-376/transitional/"
_S = "ecma-376/strict/"
ROOT_SCHEMA = {
    "http://schemas.openxmlformats.org/wordprocessingml/2006/main": _T + "wml.xsd",
    "http://schemas.openxmlformats.org/spreadsheetml/2006/main": _T + "sml.xsd",
    "http://schemas.openxmlformats.org/presentationml/2006/main": _T + "pml.xsd",
    "http://schemas.openxmlformats.org/drawingml/2006/main": _T + "dml-main.xsd",
    "http://schemas.openxmlformats.org/drawingml/2006/chart": _T + "dml-chart.xsd",
    "http://schemas.openxmlformats.org/drawingml/2006/diagram": _T + "dml-diagram.xsd",
    "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties": _T + "shared-documentPropertiesExtended.xsd",
    "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties": _T + "shared-documentPropertiesCustom.xsd",
    "http://purl.oclc.org/ooxml/wordprocessingml/main": _S + "wml.xsd",
    "http://purl.oclc.org/ooxml/spreadsheetml/main": _S + "sml.xsd",
    "http://purl.oclc.org/ooxml/presentationml/main": _S + "pml.xsd",
    "http://purl.oclc.org/ooxml/drawingml/main": _S + "dml-main.xsd",
    "http://purl.oclc.org/ooxml/drawingml/chart": _S + "dml-chart.xsd",
    "http://purl.oclc.org/ooxml/drawingml/diagram": _S + "dml-diagram.xsd",
    "http://purl.oclc.org/ooxml/officeDocument/extendedProperties": _S + "shared-documentPropertiesExtended.xsd",
    "http://purl.oclc.org/ooxml/officeDocument/customProperties": _S + "shared-documentPropertiesCustom.xsd",
    # Custom XML data properties (itemProps) and the schema library. Not the
    # custom XML items themselves: they hold any XML by design — including
    # Word's bibliography, which Word writes with attributes ECMA lacks.
    "http://schemas.openxmlformats.org/officeDocument/2006/customXml": _T + "shared-customXmlDataProperties.xsd",
    "http://schemas.openxmlformats.org/schemaLibrary/2006/main": _T + "shared-customXmlSchemaProperties.xsd",
    "http://purl.oclc.org/ooxml/officeDocument/customXml": _S + "shared-customXmlDataProperties.xsd",
    "http://purl.oclc.org/ooxml/schemaLibrary/main": _S + "shared-customXmlSchemaProperties.xsd",
    "http://schemas.openxmlformats.org/package/2006/content-types": "ecma-376/opc/opc-contentTypes.xsd",
    "http://schemas.openxmlformats.org/package/2006/relationships": "ecma-376/opc/opc-relationships.xsd",
    "http://schemas.openxmlformats.org/package/2006/metadata/core-properties": "ecma-376/opc/opc-coreProperties.xsd",
}
# Imports in the bundled schemas that name a web address → the bundled copy.
# Nothing is fetched: the check works offline and cannot be steered remotely.
REMOTE_SCHEMAS = {
    "http://dublincore.org/schemas/xmls/qdc/2003/04/02/dc.xsd": "dublin-core/dc.xsd",
    "http://dublincore.org/schemas/xmls/qdc/2003/04/02/dcterms.xsd": "dublin-core/dcterms.xsd",
    "http://dublincore.org/schemas/xmls/qdc/2003/04/02/dcmitype.xsd": "dublin-core/dcmitype.xsd",
    "http://www.w3.org/2001/03/xml.xsd": "w3c/xml.xsd",
    "http://www.w3.org/2001/xml.xsd": "w3c/xml.xsd",
}
# Office's extension vocabularies (w14…, x14…, p14…, a14…, c14…) — the
# schemas Microsoft publishes in Appendix A of [MS-DOCX], [MS-XLSX], [MS-PPTX]
# and [MS-ODRAWXML], bundled under microsoft/<spec>/. Their content is validated,
# not stripped:
# extension PARTS whole, extension ELEMENTS inside standard parts as their own
# subtree, extension ATTRIBUTES against their declared types.
MS_DIR = os.path.join(SCHEMA_DIR, "microsoft")
MS_SPECS = {"ms-docx": "[MS-DOCX]", "ms-xlsx": "[MS-XLSX]", "ms-pptx": "[MS-PPTX]", "ms-odrawxml": "[MS-ODRAWXML]"}
SHARED_TYPES = "http://schemas.openxmlformats.org/officeDocument/2006/sharedTypes"
XSD_NS = "http://www.w3.org/2001/XMLSchema"
_ns_files = None  # namespace -> [schema path relative to SCHEMA_DIR]


def ns_files():
    """Every bundled schema by its target namespace: ECMA-376 Transitional
    (what Microsoft's schemas build on), W3C xml, and Microsoft's own."""
    global _ns_files
    if _ns_files is None:
        _ns_files = {XML_NS: ["w3c/xml.xsd"]}
        for folder in [_T.rstrip("/")] + [f"microsoft/{spec}" for spec in MS_SPECS]:
            full = os.path.join(SCHEMA_DIR, folder)
            for fn in sorted(os.listdir(full)) if os.path.isdir(full) else []:
                if fn.endswith(".xsd"):
                    with open(os.path.join(full, fn), encoding="utf-8") as f:
                        m = re.search(r'targetNamespace="([^"]+)"', f.read(4000))
                    if m:
                        _ns_files.setdefault(m.group(1), []).append(f"{folder}/{fn}")
    return _ns_files


def is_ms_namespace(ns):
    files = ns_files().get(ns, [])
    return bool(files) and files[0].startswith("microsoft/")


def ms_specs(ns):
    """The Microsoft documents that publish a namespace's schema."""
    return {MS_SPECS[f.split("/")[1]] for f in ns_files().get(ns, []) if f.startswith("microsoft/")}


def ns_slug(ns):
    return re.sub(r"[^A-Za-z0-9]+", "-", re.sub(r"^\w+://", "", ns)).strip("-") + ".xsd"


def ns_location(ns):
    """Where a namespace's schema is, relative to SCHEMA_DIR. One published
    file is used as is. A namespace Microsoft publishes in pieces (w14 is
    split between [MS-DOCX] and [MS-ODRAWXML]) gets a schema that includes
    them all; one Microsoft references but never published gets a
    placeholder. Both are made in memory (see schema_parser)."""
    files = ns_files().get(ns)
    if files and len(files) == 1:
        return files[0]
    return f"microsoft/{'_ns' if files else '_stub'}/{ns_slug(ns)}"


# Namespaces this checker understands when choosing an mc:Choice: everything
# the Transitional and Strict schemas define, plus VML (Transitional only).
UNDERSTOOD_PREFIXES = ("http://schemas.openxmlformats.org/", "http://purl.oclc.org/ooxml/",
                       "urn:schemas-microsoft-com:", "http://purl.org/dc/", XML_NS)


def load_lxml():
    try:
        from lxml import etree
        return etree
    except ImportError:
        # By full path: Windows would run a project's own uv.exe first.
        uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
                   for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
        for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, "lxml"],
                    [sys.executable, "-I", "-m", "pip", "install", "lxml"]):
            try:
                if subprocess.run(cmd, capture_output=True).returncode == 0:
                    break
            except FileNotFoundError:
                continue
        try:
            from lxml import etree
            return etree
        except ImportError:
            return None


def understood(ns):
    return bool(ns) and ns.startswith(UNDERSTOOD_PREFIXES)


def mce_process(etree, root):
    """Markup Compatibility (ECMA-376 Part 3), as a consumer that understands
    only the standard vocabularies: keep the first mc:Choice whose Requires it
    understands (else mc:Fallback), and set aside every element and attribute
    in a namespace the file declares mc:Ignorable."""
    ignorable = set()
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for prefix in (el.get(f"{{{MC}}}Ignorable") or "").split():
            ns = el.nsmap.get(prefix)
            if ns and not understood(ns):
                ignorable.add(ns)
    for alt in list(root.iter(f"{{{MC}}}AlternateContent")):
        chosen = None
        for branch in alt:
            if not isinstance(branch.tag, str):
                continue
            if branch.tag == f"{{{MC}}}Choice":
                needs = [alt.nsmap.get(p) or branch.nsmap.get(p) for p in (branch.get("Requires") or "").split()]
                if needs and all(understood(n) for n in needs):
                    chosen = branch
                    break
            elif branch.tag == f"{{{MC}}}Fallback":
                chosen = branch
        parent = alt.getparent()
        if parent is None:
            continue
        i = parent.index(alt)
        for child in (list(chosen) if chosen is not None else []):
            parent.insert(i, child)
            i += 1
        parent.remove(alt)
    for el in list(root.iter()):
        if not isinstance(el.tag, str):
            continue
        ns = etree.QName(el).namespace
        if ns in ignorable and el.getparent() is not None:
            el.getparent().remove(el)
            continue
        for attr in list(el.attrib):
            ans = etree.QName(attr).namespace
            if ans == MC or ans in ignorable:
                del el.attrib[attr]
    return root


_schemas = {}


# A defect in the published Strict schema, corrected IN MEMORY while loading
# (the bundled file stays exactly as Ecma published it — its licence forbids
# modifying it). Strict redefined ST_OnOff as xsd:boolean (Part 4 §D.7.4:
# "removing the values on and off"), but three attributes in Strict wml.xsd
# still declare default="off", so no conforming schema processor will load
# it. "false" is the same value in the type Strict actually defines.
STRICT_ERRATA = {
    "ecma-376/strict/wml.xsd": [
        ('name="beforeAutospacing" type="s:ST_OnOff" use="optional" default="off"',
         'name="beforeAutospacing" type="s:ST_OnOff" use="optional" default="false"'),
        ('name="afterAutospacing" type="s:ST_OnOff" use="optional" default="off"',
         'name="afterAutospacing" type="s:ST_OnOff" use="optional" default="false"'),
        ('name="nlCheck" type="s:ST_OnOff" use="optional" default="off"',
         'name="nlCheck" type="s:ST_OnOff" use="optional" default="false"'),
    ],
}


def schema_parser(etree):
    """A parser that never touches the network, serves REMOTE_SCHEMAS from the
    bundled copies, and applies STRICT_ERRATA as a schema loads."""
    class Local(etree.Resolver):
        def resolve(self, url, pubid, context):
            rel = REMOTE_SCHEMAS.get(url)
            if rel:
                return self.resolve_filename(os.path.join(SCHEMA_DIR, rel), context)
            norm = url.replace("\\", "/")
            if "/microsoft/" in norm and norm.endswith(".xsd"):
                text = ms_schema_text(etree, norm.split("/microsoft/", 1)[1])
                if text is not None:
                    return self.resolve_string(text, context, base_url=url)
            for rel, fixes in STRICT_ERRATA.items():
                if norm.endswith("/" + rel):
                    with open(os.path.join(SCHEMA_DIR, rel), encoding="utf-8") as f:
                        text = f.read()
                    for old, new in fixes:
                        text = text.replace(old, new)
                    return self.resolve_string(text, context, base_url=url)
            return None
    parser = etree.XMLParser(no_network=True)
    parser.resolvers.add(Local())
    return parser


def schema_for(etree, ns):
    if ns not in _schemas:
        rel = ROOT_SCHEMA[ns]
        # A wrapper that imports the W3C xml namespace first: the Office
        # schemas use xml:space without saying where its schema is.
        wrapper = (
            '<xsd:schema xmlns:xsd="http://www.w3.org/2001/XMLSchema" targetNamespace="urn:multilo:check-office">'
            f'<xsd:import namespace="{XML_NS}" schemaLocation="w3c/xml.xsd"/>'
            f'<xsd:import namespace="{ns}" schemaLocation="{rel}"/>'
            "</xsd:schema>"
        )
        base = SCHEMA_DIR.replace(os.sep, "/") + "/"
        doc = etree.fromstring(wrapper.encode(), schema_parser(etree), base_url=base)
        _schemas[ns] = etree.XMLSchema(doc)
    return _schemas[ns]


# ── Microsoft's schemas, loaded against ISO/IEC 29500 ───────────────────────
# Done in memory as each loads; the files on disk are as Microsoft publishes
# them. Four adaptations:
#   1. Imports name Microsoft's internal file names (word12.xsd, xlbasictypes
#      .xsd, oartbasetypes.xsd… 70 of them). Each import is pointed at the
#      bundled schema for its NAMESPACE instead.
#   2. They were written against Office 2007's schemas, where some simple
#      types (ST_Xstring, ST_OnOff, ST_String…) sat in the SpreadsheetML or
#      WordprocessingML namespace; ISO/IEC 29500 moved them to sharedTypes.
#      A reference to a name its namespace no longer defines is pointed at
#      sharedTypes when sharedTypes defines it.
#      Two names ISO changed rather than moved are in ISO_RENAMED.
#   3. Some reference a namespace without importing it (Microsoft's tooling
#      evidently merged them); the missing import is added.
#   4. Two vocabularies are referenced but never published as Microsoft uses
#      them (Word 2006's wne:txbxContent; InkML under names the W3C schema
#      does not have). Those names get placeholders: they exist, their
#      content is not checked.

_ecma_names = {}
_ms_texts = {}
_stub_refs = None


def ecma_names(etree, ns):
    """Top-level names a bundled ECMA namespace defines."""
    if ns not in _ecma_names:
        names = set()
        for rel in ns_files().get(ns, []):
            for d in etree.parse(os.path.join(SCHEMA_DIR, rel)).getroot():
                if isinstance(d.tag, str) and d.get("name"):
                    names.add(d.get("name"))
        _ecma_names[ns] = names
    return _ecma_names[ns]


QNAME_ATTRS = ("type", "base", "ref", "itemType", "substitutionGroup")
# Where a published schema contradicts what Office writes AND Microsoft's own
# Open XML SDK accepts, the schema is corrected in memory (file unchanged).
MS_ERRATA = {
    # Office writes cx:autoUpdate, and the SDK declares it so
    # (ExternalData.AutoUpdate: "cx:autoUpdate"); the schema leaves it
    # unqualified, so Office's chartex parts with external data would fail.
    "ms-odrawxml/drawing-2014-chartex.xsd": [
        ('<xsd:attribute name="autoUpdate" type="xsd:boolean" use="optional"/>',
         '<xsd:attribute name="autoUpdate" type="xsd:boolean" use="optional" form="qualified"/>'),
    ],
}
_DML = "http://schemas.openxmlformats.org/drawingml/2006/main"
# (attribute, namespace, Office 2007 name) -> (namespace, ISO/IEC 29500 name)
ISO_RENAMED = {
    # Office 2007's a:ST_Percentage was an int; ISO's is a union (int or
    # "n%"), which a facet cannot restrict. Its int member is the old type.
    ("base", _DML, "ST_Percentage"): (_DML, "ST_PercentageDecimal"),
    ("type", _DML, "ST_TextLanguageID"): (SHARED_TYPES, "ST_Lang"),
}


def ms_schema_text(etree, rel):
    """The text of microsoft/<rel> with the adaptations applied, or None."""
    if rel in _ms_texts:
        return _ms_texts[rel]
    folder, _, fn = rel.partition("/")
    if folder in ("_ns", "_stub"):
        ns = next((n for n in list(ns_files()) + list(stub_refs(etree)) if ns_slug(n) == fn), None)
        if ns is None:
            return None
        if folder == "_ns":
            includes = "".join(f'<xsd:include schemaLocation="../../{f}"/>' for f in ns_files()[ns])
            text = f'<xsd:schema xmlns:xsd="{XSD_NS}" targetNamespace="{ns}">{includes}</xsd:schema>'
        else:
            text = stub_text(ns, stub_refs(etree)[ns])
        _ms_texts[rel] = text
        return text
    path = os.path.join(MS_DIR, folder, fn)
    if folder not in MS_SPECS or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    for old, new in MS_ERRATA.get(rel, []):
        raw = raw.replace(old, new)
    root = etree.fromstring(raw.encode("utf-8"))
    target = root.get("targetNamespace")
    # 1. imports, by namespace
    for imp in root.findall(f"{{{XSD_NS}}}import"):
        imp.set("schemaLocation", "../../" + ns_location(imp.get("namespace")))
    imported = {imp.get("namespace") for imp in root.findall(f"{{{XSD_NS}}}import")}
    # 2. moved and renamed types; and every namespace referenced, for 3.
    referenced, extra_prefixes = set(), {}
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for attr in QNAME_ATTRS + ("memberTypes",):
            value = el.get(attr)
            if not value:
                continue
            out = []
            for q in value.split():
                p, _, name = q.rpartition(":")
                ns = XML_NS if p == "xml" else el.nsmap.get(p or None)
                renamed = ISO_RENAMED.get((attr, ns, name))
                if renamed is None and ns and not is_ms_namespace(ns) and ns in ns_files() \
                        and ns not in (XML_NS, SHARED_TYPES) and name not in ecma_names(etree, ns) \
                        and name in ecma_names(etree, SHARED_TYPES):
                    renamed = (SHARED_TYPES, name)
                if renamed:
                    ns, name = renamed
                    prefix = "mssh" if ns == SHARED_TYPES else "msdml"
                    extra_prefixes[prefix] = ns
                    q = f"{prefix}:{name}"
                out.append(q)
                if ns and ns not in (target, XSD_NS):
                    referenced.add(ns)
            el.set(attr, " ".join(out))
    text = etree.tostring(root, encoding="unicode")
    head = "".join(f' xmlns:{p}="{n}"' for p, n in extra_prefixes.items())
    imports = "".join(f'<xsd:import namespace="{n}" schemaLocation="../../{ns_location(n)}"/>'
                      for n in sorted(referenced - imported))
    if head or imports:
        text = re.sub(r"(<xsd:schema\b)([^>]*>)", lambda m: m.group(1) + head + m.group(2) + imports, text, count=1)
    _ms_texts[rel] = text
    return text


def stub_refs(etree):
    """For each namespace Microsoft's schemas use without a published schema:
    {kind: names} for what they use from it."""
    global _stub_refs
    if _stub_refs is None:
        _stub_refs = {}
        for files in list(ns_files().values()):
            for rel in files:
                if not rel.startswith("microsoft/"):
                    continue
                root = etree.parse(os.path.join(SCHEMA_DIR, rel)).getroot()
                for el in root.iter():
                    if not isinstance(el.tag, str):
                        continue
                    local_tag = etree.QName(el).localname
                    for attr in QNAME_ATTRS + ("memberTypes",):
                        for q in (el.get(attr) or "").split():
                            p, _, name = q.rpartition(":")
                            ns = el.nsmap.get(p or None)
                            if not ns or ns in ns_files() or ns == XSD_NS:
                                continue
                            if attr == "ref":
                                kind = {"element": "element", "attribute": "attribute",
                                        "group": "group", "attributeGroup": "attributeGroup"}[local_tag]
                            elif attr == "type" and local_tag == "attribute" or attr in ("itemType", "memberTypes"):
                                kind = "simple"
                            else:
                                kind = "complex"
                            _stub_refs.setdefault(ns, {}).setdefault(kind, set()).add(name)
    return _stub_refs


def stub_text(ns, refs):
    any_content = ('<xsd:sequence><xsd:any namespace="##any" processContents="skip" minOccurs="0" '
                   'maxOccurs="unbounded"/></xsd:sequence><xsd:anyAttribute namespace="##any" processContents="skip"/>')
    parts = []
    for n in sorted(refs.get("simple", ())):
        parts.append(f'<xsd:simpleType name="{n}"><xsd:restriction base="xsd:string"/></xsd:simpleType>')
    for n in sorted(refs.get("complex", set()) - refs.get("simple", set())):
        parts.append(f'<xsd:complexType name="{n}" mixed="true">{any_content}</xsd:complexType>')
    for n in sorted(refs.get("element", ())):
        parts.append(f'<xsd:element name="{n}"><xsd:complexType mixed="true">{any_content}</xsd:complexType></xsd:element>')
    for n in sorted(refs.get("attribute", ())):
        parts.append(f'<xsd:attribute name="{n}" type="xsd:string"/>')
    for n in sorted(refs.get("group", ())):
        parts.append(f'<xsd:group name="{n}"><xsd:sequence/></xsd:group>')
    for n in sorted(refs.get("attributeGroup", ())):
        parts.append(f'<xsd:attributeGroup name="{n}"><xsd:anyAttribute namespace="##any" processContents="skip"/></xsd:attributeGroup>')
    return (f'<xsd:schema xmlns:xsd="{XSD_NS}" targetNamespace="{ns}" elementFormDefault="qualified" '
            f'attributeFormDefault="qualified">{"".join(parts)}</xsd:schema>')


# ── --repair ────────────────────────────────────────────────────────────────

W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
W16CID = "http://schemas.microsoft.com/office/word/2016/wordml/cid"
W15 = "http://schemas.microsoft.com/office/word/2012/wordml"
# Word's paragraph/comment/list ids and their [MS-DOCX] ranges (a rule in
# the prose, not the schema, whose type allows any 8 hex digits): paraId and
# textId above 0 and below 0x80000000, durableId above 0 and below 0x7FFFFFFF.
WORD_IDS = {(W14, "paraId"): 0x80000000, (W14, "textId"): 0x80000000,
            (W16CID, "durableId"): 0x7FFFFFFF, (W15, "durableId"): 0x7FFFFFFF}


def word_id_readings(attr, value):
    """The numbers an id can be read as. durableId may be written in decimal —
    Word writes it that way on w:num/w:abstractNum, and the cid schema declares
    that form too — so it has a decimal reading as well as the hex one."""
    readings = []
    if len(value) <= 8:
        try:
            readings.append(int(value, 16))
        except ValueError:
            pass
    if attr[1] == "durableId" and value.isdigit():
        readings.append(int(value))
    return readings


def word_id_ok(attr, value):
    """True when an id is in its [MS-DOCX] range in any of its readings."""
    return any(0 < n < WORD_IDS[attr] for n in word_id_readings(attr, value))
# Chart axis ids. The schema types c:axId / c:crossAx as xsd:unsignedInt, and
# [MS-OI29500] 2.1.1432 adds that Office takes at most 2147483647 and that each
# reference must match an axis declared in the same chart. python-pptx writes
# negative ids (e.g. -2068027336); PowerPoint opens them, the schema refuses
# them, and mapping them to their unsigned 32-bit value would exceed Office's
# limit — so each bad id gets one new in-range id, used everywhere it appears.
CHART_NAMESPACES = ("http://schemas.openxmlformats.org/drawingml/2006/chart",
                    "http://purl.oclc.org/ooxml/drawingml/chart")
AXIS_ID_ELEMENTS = ("axId", "crossAx")
AXIS_ID_MAX = 2147483647


def axis_id_ok(value):
    return bool(re.fullmatch(r"\d+", value or "")) and int(value) <= AXIS_ID_MAX


def repair_axis_ids(name, root, etree):
    """Renumber one chart part's out-of-range axis ids, consistently."""
    import random
    els = [el for el in root.iter() if isinstance(el.tag, str)
           and etree.QName(el).namespace in CHART_NAMESPACES
           and etree.QName(el).localname in AXIS_ID_ELEMENTS and el.get("val") is not None]
    used = {int(el.get("val")) for el in els if axis_id_ok(el.get("val"))}
    mapping = {}
    for el in els:
        old = el.get("val")
        if axis_id_ok(old):
            continue
        if old not in mapping:
            try:
                new = abs(int(old))  # -2068027336 -> 2068027336 keeps it recognisable
            except ValueError:
                new = 0
            while not 0 < new <= AXIS_ID_MAX or new in used:
                new = random.randint(1, AXIS_ID_MAX)
            used.add(new)
            mapping[old] = str(new)
        el.set("val", mapping[old])
    return [f"{name}: chart axis id {old} → {new} (outside 0 to {AXIS_ID_MAX}), everywhere it appears"
            for old, new in mapping.items()]
TEXT_ELEMENTS = ("t", "delText", "instrText")
WORD_NAMESPACES = ("http://schemas.openxmlformats.org/wordprocessingml/2006/main",
                   "http://purl.oclc.org/ooxml/wordprocessingml/main")


def repair(etree, path):
    """Fix, in place, what is safe to fix without changing content. Returns a
    list of what was fixed. The package is rewritten atomically (temp file,
    then replace) and only when something changed."""
    import random
    fixed = []
    changed = {}
    used_ids = set()
    bad_ids = []
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        data = {i.filename: z.read(i.filename) for i in infos}
    for name, raw in data.items():
        if not name.endswith(".xml"):
            continue
        try:
            root = etree.fromstring(raw, etree.XMLParser(resolve_entities=False))
        except etree.XMLSyntaxError:
            continue
        dirty = False
        if etree.QName(root).namespace in CHART_NAMESPACES:
            axis_fixes = repair_axis_ids(name, root, etree)
            if axis_fixes:
                fixed.extend(axis_fixes)
                dirty = True
        for el in root.iter():
            if not isinstance(el.tag, str):
                continue
            q = etree.QName(el)
            if q.namespace in WORD_NAMESPACES:
                # Text keeps its leading/trailing spaces only with xml:space.
                if q.localname in TEXT_ELEMENTS and el.text and el.text != el.text.strip() \
                        and el.get(f"{{{XML_NS}}}space") != "preserve":
                    el.set(f"{{{XML_NS}}}space", "preserve")
                    fixed.append(f"{name}: xml:space=\"preserve\" on <w:{q.localname}> with edge spaces")
                    dirty = True
                if q.localname == "zoom" and el.get(f"{{{q.namespace}}}percent") is None:
                    el.set(f"{{{q.namespace}}}percent", "100")
                    fixed.append(f"{name}: <w:zoom> given its required percent (100)")
                    dirty = True
            for attr in WORD_IDS:
                key = f"{{{attr[0]}}}{attr[1]}"
                v = el.get(key)
                if v is None:
                    continue
                if word_id_ok(attr, v):
                    used_ids.add(v.upper())
                else:
                    bad_ids.append((name, root, el, key))
        if dirty:
            changed[name] = root
    for name, root, el, key in bad_ids:
        new = None
        while new is None or new in used_ids:
            new = f"{random.randint(1, 0x7FFFFFFE):08X}"
        used_ids.add(new)
        fixed.append(f"{name}: {key.rsplit('}', 1)[-1]} {el.get(key)!r} → {new} (outside the range [MS-DOCX] allows)")
        el.set(key, new)
        changed[name] = root
    if not changed:
        return fixed
    tmp = path + ".repairing"
    with zipfile.ZipFile(tmp, "w") as out:
        for info in infos:
            body = data[info.filename]
            if info.filename in changed:
                body = etree.tostring(changed[info.filename], xml_declaration=True, encoding="UTF-8", standalone=True)
            out.writestr(info, body, compress_type=info.compress_type)
    os.replace(tmp, path)
    return fixed


_ext_schemas = {}
PROBE_NS = "urn:multilo:check-probe"


def ext_schema_for(etree, namespaces):
    """One schema for every Microsoft extension namespace a file uses: their
    global declarations, plus PROBES. Microsoft declares much of each
    vocabulary inside named groups rather than at the top level (w14
    run effects and ligatures in an element group, w14:paraId/textId in an
    attribute group), which cannot be validated as found; a probe element per
    group and per attribute lets an element or attribute value found on a
    standard element be checked against its declared type on its own.

    Returns (schema, {(ns, attribute): [probe]}, {(ns, element): [probe]}).
    A value valid against any of its probes is valid (cid declares durableId
    twice: hex alone, decimal in a group)."""
    key = frozenset(namespaces)
    if key not in _ext_schemas:
        attrs, elems, probes, imports, decls = {}, {}, [], [], []
        xsd = f"{{{XSD_NS}}}"
        for i, ns in enumerate(sorted(key)):
            loc = ns_location(ns)
            imports.append(f'<xsd:import namespace="{ns}" schemaLocation="{loc}"/>')
            decls.append(f'xmlns:e{i}="{ns}"')
            for rel in ns_files()[ns]:
                for d in etree.parse(os.path.join(SCHEMA_DIR, rel)).getroot():
                    dname = d.get("name") if isinstance(d.tag, str) else None
                    if not dname:
                        continue
                    if d.tag == xsd + "attribute":
                        probes.append((f"p{i}.a.{dname}", f'<xsd:attribute ref="e{i}:{dname}"/>'))
                        attrs.setdefault((ns, dname), []).append(f"p{i}.a.{dname}")
                    elif d.tag == xsd + "attributeGroup":
                        probes.append((f"p{i}.ag.{dname}", f'<xsd:attributeGroup ref="e{i}:{dname}"/>'))
                        for a in d.iter(xsd + "attribute"):
                            if a.get("name"):
                                attrs.setdefault((ns, a.get("name")), []).append(f"p{i}.ag.{dname}")
                    elif d.tag == xsd + "group":
                        probes.append((f"p{i}.g.{dname}", f'<xsd:group ref="e{i}:{dname}"/>'))
                        for e in d.iter(xsd + "element"):
                            # Only the group's own members, not elements of a
                            # type declared inline inside one of them.
                            up = e.getparent()
                            while up is not d and up.tag != xsd + "complexType":
                                up = up.getparent()
                            if up is d and e.get("name"):
                                elems.setdefault((ns, e.get("name")), []).append(f"p{i}.g.{dname}")
        elements = "".join(f'<xsd:element name="{n}"><xsd:complexType>{c}</xsd:complexType></xsd:element>'
                           for n, c in probes)
        wrapper = (
            f'<xsd:schema xmlns:xsd="{XSD_NS}" {" ".join(decls)} '
            f'targetNamespace="{PROBE_NS}" elementFormDefault="qualified">'
            f'<xsd:import namespace="{XML_NS}" schemaLocation="w3c/xml.xsd"/>{"".join(imports)}{elements}</xsd:schema>'
        )
        base = SCHEMA_DIR.replace(os.sep, "/") + "/"
        doc = etree.fromstring(wrapper.encode(), schema_parser(etree), base_url=base)
        _ext_schemas[key] = (etree.XMLSchema(doc), attrs, elems)
    return _ext_schemas[key]


_strict_map = None


def strict_to_transitional():
    """Strict namespace -> its Transitional counterpart (same schema file name
    in both editions)."""
    global _strict_map
    if _strict_map is None:
        _strict_map = {}
        for fn in os.listdir(os.path.join(SCHEMA_DIR, _S)):
            t = os.path.join(SCHEMA_DIR, _T, fn)
            if fn.endswith(".xsd") and os.path.exists(t):
                with open(os.path.join(SCHEMA_DIR, _S, fn), encoding="utf-8") as f:
                    sns = re.search(r'targetNamespace="([^"]+)"', f.read(4000))
                with open(t, encoding="utf-8") as f:
                    tns = re.search(r'targetNamespace="([^"]+)"', f.read(4000))
                if sns and tns and sns.group(1) != tns.group(1):
                    _strict_map[sns.group(1)] = tns.group(1)
    return _strict_map


def known(ns):
    return understood(ns) or is_ms_namespace(ns)


def ext_view(etree, el):
    """An extension subtree (or part) as Markup Compatibility presents it to a
    consumer that knows Microsoft's vocabularies: mc:AlternateContent resolved,
    mc: attributes gone, and Office's other ignorable content — extension
    attributes and elements on standard elements inside it — set aside
    (check_extensions checks each of those on its own). In a Strict document
    the standard vocabulary inside is read in its Transitional namespace,
    which Microsoft's schemas are written against."""
    copy = etree.fromstring(etree.tostring(el))
    for alt in list(copy.iter(f"{{{MC}}}AlternateContent")):
        chosen = None
        for branch in alt:
            if not isinstance(branch.tag, str):
                continue
            if branch.tag == f"{{{MC}}}Choice":
                needs = [branch.nsmap.get(p) for p in (branch.get("Requires") or "").split()]
                if needs and all(known(n) for n in needs):
                    chosen = branch
                    break
            elif branch.tag == f"{{{MC}}}Fallback":
                chosen = branch
        parent = alt.getparent()
        if parent is None:
            continue
        i = parent.index(alt)
        for child in (list(chosen) if chosen is not None else []):
            parent.insert(i, child)
            i += 1
        parent.remove(alt)
    strict = strict_to_transitional()
    for e in list(copy.iter()):
        if not isinstance(e.tag, str):
            continue
        q = etree.QName(e)
        for attr in list(e.attrib):
            ans = etree.QName(attr).namespace
            if ans == MC or (e is not copy and not is_ms_namespace(q.namespace) and is_ms_namespace(ans)):
                del e.attrib[attr]
            elif ans in strict:
                value = e.attrib.pop(attr)
                e.set(f"{{{strict[ans]}}}{etree.QName(attr).localname}", value)
        if e is not copy and not is_ms_namespace(q.namespace):
            for child in list(e):
                # Extension elements inside a standard element: only an
                # extension list holds them as content; elsewhere they are
                # ignorable markup, checked on their own.
                if isinstance(child.tag, str) and is_ms_namespace(etree.QName(child).namespace) \
                        and q.localname != "ext":
                    e.remove(child)
        if q.namespace in strict:
            e.tag = f"{{{strict[q.namespace]}}}{q.localname}"
    return copy


def first_probe_error(etree, schema, probes, fill):
    """None if the item is valid in any of its probes, else the first error."""
    first = None
    for probe in probes:
        el = etree.Element(f"{{{PROBE_NS}}}{probe}")
        fill(el)
        if schema.validate(el):
            return None
        if first is None and len(schema.error_log):
            first = schema.error_log[0].message.split(": ", 1)[-1]
    return first or "not valid"


def check_extensions(etree, ext, name, root, problems, specs):
    """Office extension content inside a standard part, checked BEFORE Markup
    Compatibility sets it aside — whether it sits in an mc:Ignorable namespace
    (Word's habit) or in an <extLst> (Excel's and PowerPoint's). Adds the
    publishing documents of anything wrong to `specs`. Returns how many items
    were checked."""
    schema, attrs, elems = ext
    checked = 0
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        q = etree.QName(el)
        parent = el.getparent()
        while parent is not None and etree.QName(parent).namespace == MC:
            parent = parent.getparent()  # mc:AlternateContent is transparent
        # The top-most extension element only; its schema covers the rest.
        if is_ms_namespace(q.namespace) and not (
                parent is not None and is_ms_namespace(etree.QName(parent).namespace)):
            copy = ext_view(etree, el)
            if schema.validate(copy):
                checked += 1
            else:
                errs = [e.message for e in schema.error_log if "No matching global" not in e.message]
                if errs:
                    checked += 1
                elif (q.namespace, q.localname) in elems:
                    # Not a top-level element: declared inside a group.
                    err = first_probe_error(etree, schema, elems[(q.namespace, q.localname)], lambda p: p.append(copy))
                    errs = [f"<{el.prefix}:{q.localname}>: {err}"] if err else []
                    checked += 1
                for err in errs:
                    problems.append(f"{name}:{el.sourceline}: {err}")
                    specs.update(ms_specs(q.namespace))
        for attr, value in el.attrib.items():
            aq = etree.QName(attr)
            if not is_ms_namespace(aq.namespace):
                continue
            key = (aq.namespace, aq.localname)
            # (A value that is not a number at all is left to the schema.)
            if key in WORD_IDS and word_id_readings(key, value) and not word_id_ok(key, value):
                problems.append(f"{name}:{el.sourceline}: {aq.localname}={value!r}: outside the range [MS-DOCX] "
                                f"allows (above 0, below {WORD_IDS[key]:X}); --repair replaces it")
                specs.add("[MS-DOCX]")
                checked += 1
                continue  # one problem per value, not a second schema line
            if key not in attrs:
                continue
            err = first_probe_error(etree, schema, attrs[key], lambda p: p.set(attr, value))
            if err:
                problems.append(f"{name}:{el.sourceline}: {aq.localname}={value!r}: {err}")
                specs.update(ms_specs(aq.namespace))
            checked += 1
    return checked


def collect_schema(etree, path):
    """Validate every part; returns what was found, for check_schema to report."""
    problems, checked, skipped, flavour, ext_parts, ext_checked = [], 0, [], set(), 0, 0
    specs_wrong, specs_used = set(), set()
    parts = []
    with zipfile.ZipFile(path) as z:
        for name in sorted(z.namelist()):
            if name.endswith((".xml", ".rels")):
                parts.append((name, etree.fromstring(z.read(name), etree.XMLParser(remove_blank_text=False, resolve_entities=False))))
    # Every Microsoft extension namespace the file uses, for one schema.
    used = set()
    for _, root in parts:
        for el in root.iter():
            if isinstance(el.tag, str):
                for n in [etree.QName(el).namespace] + [etree.QName(a).namespace for a in el.attrib]:
                    if n and is_ms_namespace(n):
                        used.add(n)
    ext = ext_schema_for(etree, used) if used else None
    for name, root in parts:
        ns = etree.QName(root).namespace
        if is_ms_namespace(ns):
            # A whole part in an extension vocabulary (Word's comment
            # threading, Excel's threaded comments and rich data, chartex…).
            if not ext[0].validate(ext_view(etree, root)):
                for err in ext[0].error_log:
                    problems.append(f"{name}:{err.line}: {err.message}")
                specs_wrong.update(ms_specs(ns))
            specs_used.update(ms_specs(ns))
            ext_parts += 1
            continue
        if ns not in ROOT_SCHEMA:
            skipped.append(name)
            continue
        if ext:
            n = check_extensions(etree, ext, name, root, problems, specs_wrong)
            ext_checked += n
        root = mce_process(etree, root)
        if ns.endswith("/spreadsheetml/2006/main") or ns.endswith("/spreadsheetml/main"):
            # Excel (and LibreOffice re-saving after --recalc) writes
            # xml:space="preserve" on string <t> elements; the published schema
            # leaves it undeclared, [MS-OI29500] documents Excel's use of it.
            for t in root.iter(f"{{{ns}}}t"):
                t.attrib.pop("{http://www.w3.org/XML/1998/namespace}space", None)
        if ns.startswith("http://purl.oclc.org/ooxml/"):
            flavour.add("Strict")
        elif "openxmlformats.org/" in ns and "/package/" not in ns:
            flavour.add("Transitional")
        schema = schema_for(etree, ns)
        if not schema.validate(root):
            for err in schema.error_log:
                problems.append(f"{name}:{err.line}: {err.message}")
        checked += 1
    if ext_checked:
        specs_used.update(s for n in used for s in ms_specs(n))
    return dict(problems=problems, checked=checked, skipped=skipped, flavour=flavour, ext_parts=ext_parts,
                ext_checked=ext_checked, specs_wrong=specs_wrong, specs_used=specs_used)


def problem_key(p):
    """A problem without its line number: an edit shifts lines."""
    return re.sub(r"^([^:]+):\d+: ", r"\1: ", p)


def check_schema(path, original=None):
    if not os.path.isdir(SCHEMA_DIR):
        print("SCHEMA CHECK UNAVAILABLE: the bundled schemas are missing next to this script.")
        return
    etree = load_lxml()
    if etree is None:
        print("SCHEMA CHECK UNAVAILABLE: lxml could not be installed (offline?). Structure was checked; schema was not.")
        return
    found = collect_schema(etree, path)
    problems, checked, skipped, flavour = found["problems"], found["checked"], found["skipped"], found["flavour"]
    ext_parts, ext_checked, specs_wrong, specs_used = (found["ext_parts"], found["ext_checked"],
                                                       found["specs_wrong"], found["specs_used"])
    inherited = 0
    if original and problems:
        # An edited file is judged on what the edit did: problems the
        # original already had are not counted.
        base = {}
        for p in collect_schema(etree, original)["problems"]:
            base[problem_key(p)] = base.get(problem_key(p), 0) + 1
        new = []
        for p in problems:
            k = problem_key(p)
            if base.get(k):
                base[k] -= 1
                inherited += 1
            else:
                new.append(p)
        problems = new
    if inherited:
        print(f"NOTE: {inherited} schema problem(s) were already in the original ({os.path.basename(original)}); not counted.")
    if problems:
        shown = "\n  ".join(problems[:15])
        more = f"\n  … {len(problems) - 15} more" if len(problems) > 15 else ""
        against = " and ".join(["ECMA-376"] + sorted(specs_wrong))
        # A file built with python-docx fails on its template's <w:zoom>
        # until --repair adds the percent.
        hint = "" if REPAIRED_FIRST else "\nRun again with --repair: it fixes in place what is safe to fix; still BROKEN after that means rebuild it."
        fail(f"{len(problems)} schema problem(s) against {against} — Office may refuse or repair the file:\n  {shown}{more}{hint}")
    note = f" ({len(skipped)} part(s) outside the published schemas not checked)" if skipped else ""
    extra = [f"{ext_parts} extension part(s)"] if ext_parts else []
    extra += [f"{ext_checked} extension element(s)/attribute(s)"] if ext_checked else []
    extra = f"; {' and '.join(extra)} valid against {', '.join(sorted(specs_used))}" if extra else ""
    lead = "SCHEMA OK (no new problems)" if inherited else "SCHEMA OK"
    print(f"{lead}: {checked} part(s) checked against ECMA-376 {' + '.join(sorted(flavour)) or 'packaging'}{extra}{note}."
          if inherited else
          f"{lead}: {checked} part(s) valid against ECMA-376 {' + '.join(sorted(flavour)) or 'packaging'}{extra}{note}.")


# ── --author: every text change is tracked ──────────────────────────────────

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REDLINE_PARTS = re.compile(r"^word/(document|footnotes|endnotes|header\d*|footer\d*)\.xml$")


def redline_text(z, name, authors):
    """A part's text as it reads with these authors' tracked changes undone
    (their insertions out, their deletions back); everyone else's changes are
    left as they are, deleted text included, so both sides compare alike."""
    w = lambda tag: f"{{{W_NS}}}{tag}"
    out, counts = [], {"ins": 0, "del": 0}

    def walk(el, parent):
        tag = el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""
        by = el.get(w("author")) in authors
        if tag in ("ins", "moveTo") and by and parent not in ("rPr", "trPr"):
            counts["ins"] += 1
            return
        if tag == "tr" and any(m.get(w("author")) in authors for m in el.findall(f"{w('trPr')}/{w('ins')}")):
            counts["ins"] += 1
            return  # a row they inserted
        if tag in ("del", "moveFrom") and by and parent not in ("rPr", "trPr"):
            counts["del"] += 1
        if tag in ("t", "delText"):
            out.append(el.text or "")
        elif tag == "tab":
            out.append("\t")
        elif tag in ("br", "cr"):
            out.append("\n")
        for child in el:
            walk(child, tag)
        if tag == "p":
            mark = el.find(f"{w('pPr')}/{w('rPr')}")
            new_mark = mark is not None and any(m.tag in (w("ins"), w("moveTo")) and m.get(w("author")) in authors for m in mark)
            if new_mark:
                counts["ins"] += 1
            else:
                out.append("\n")

    walk(ET.fromstring(z.read(name)), "")
    return "".join(out), counts


def check_redline(path, original, authors):
    if not original:
        fail("--author needs --original (the file before the edit) to compare with.")
    try:
        za, zb = zipfile.ZipFile(original), zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        fail(f"cannot compare tracked changes: {e}")
    names = sorted({n for n in za.namelist() + zb.namelist() if REDLINE_PARTS.match(n)})
    untracked, total = [], {"ins": 0, "del": 0}
    for name in names:
        before = redline_text(za, name, authors)[0] if name in za.namelist() else ""
        after, counts = redline_text(zb, name, authors) if name in zb.namelist() else ("", {"ins": 0, "del": 0})
        for k in total:
            total[k] += counts[k]
        if before == after:
            continue
        a, b = before.split("\n"), after.split("\n")
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            was, now = " / ".join(a[i1:i2]).strip(), " / ".join(b[j1:j2]).strip()
            clip = lambda s: (s[:117] + "…") if len(s) > 120 else s
            untracked.append(f"{name.split('/')[-1]}: \"{clip(was)}\" → \"{clip(now)}\"")
    who = " / ".join(authors)
    if untracked:
        shown = "\n  ".join(untracked[:10])
        more = f"\n  … {len(untracked) - 10} more" if len(untracked) > 10 else ""
        fail(f"{len(untracked)} text change(s) are NOT tracked changes by {who} — in Word they would not show as "
             f"changes for the user to accept or reject:\n  {shown}{more}\n"
             "Undo them and make them with docx_redline.py.")
    if not total["ins"] and not total["del"]:
        print(f"REDLINE: no tracked changes by {who}, and no untracked ones.")
    else:
        print(f"REDLINE OK: every text change is tracked — {total['ins']} insertion(s), {total['del']} deletion(s) by {who}.")


def find_soffice():
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        "/usr/bin/soffice", "/usr/local/bin/soffice", "/snap/bin/libreoffice",
    ):
        if os.path.exists(candidate):
            return candidate
    return None


def load_pymupdf():
    """PyMuPDF's module (installed on first use), or None."""
    def attempt():
        try:
            import pymupdf
            return pymupdf
        except ImportError:
            try:
                import fitz  # older PyMuPDF releases only
                return fitz
            except ImportError:
                return None
    mod = attempt()
    if mod is None:
        # By full path: Windows would run a project's own uv.exe first.
        uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
                   for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
        for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, "pymupdf"],
                    [sys.executable, "-I", "-m", "pip", "install", "pymupdf"]):
            try:
                if subprocess.run(cmd, capture_output=True).returncode == 0:
                    break
            except FileNotFoundError:
                continue
        mod = attempt()
    return mod


def recalc(path):
    """Have LibreOffice calculate every formula and save the values into the
    workbook (openpyxl writes formulas with no values: until a spreadsheet
    program calculates them, anything reading values sees blanks)."""
    soffice = find_soffice()
    if not soffice:
        print("RECALC UNAVAILABLE: LibreOffice is not installed, so formulas were not calculated here. "
              "Excel calculates them when the file is opened; tell the user the values were not checked. "
              "Installing LibreOffice (about 1 GB) is the user's choice: do not install it yourself unless they ask.")
        return False
    with tempfile.TemporaryDirectory() as tmp:
        profile = "file://" + os.path.join(tmp, "profile").replace("\\", "/")
        out = os.path.join(tmp, "out")
        r = subprocess.run([soffice, f"-env:UserInstallation={profile}", "--headless", "--calc",
                            "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", out, path],
                           capture_output=True, text=True, timeout=300)
        made = os.path.join(out, os.path.splitext(os.path.basename(path))[0] + ".xlsx")
        if not os.path.exists(made):
            fail(f"LibreOffice could not recalculate it: {(r.stderr or r.stdout).strip()[-400:]}")
        merged = merge_values(path, made)
        if merged is None:
            shutil.copyfile(made, path)  # no lxml: take LibreOffice's whole re-save
            print(f"RECALCULATED with LibreOffice: values saved into {path} (LibreOffice's copy of it).")
        else:
            print(f"RECALCULATED with LibreOffice: {merged} formula value(s) written into {path}; "
                  "everything else in the file is as it was.")
    return True


NS_SML = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
CELL_ERRORS = {"#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A", "#GETTING_DATA"}


def sheet_parts(z):
    """{sheet name: worksheet part} from a workbook package."""
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = part_rels(z, "xl/workbook.xml")
    out = {}
    for sh in wb.iter(f"{{{NS_SML}}}sheet"):
        rel = rels.get(sh.get(f"{{{NS_R}}}id"))
        if rel:
            out[sh.get("name")] = rel[1]
    return out


def calculated_values(path):
    """{(sheet, A1): (t, text)} for every cell LibreOffice saved a value for."""
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(f"{{{NS_SML}}}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{NS_SML}}}t")))
        out = {}
        for name, part in sheet_parts(z).items():
            for c in ET.fromstring(z.read(part)).iter(f"{{{NS_SML}}}c"):
                v = c.find(f"{{{NS_SML}}}v")
                if v is None or v.text is None:
                    continue
                t = c.get("t", "n")
                text = shared[int(v.text)] if t == "s" else v.text
                out[(name, c.get("r"))] = ("str" if t in ("s", "inlineStr") else t, text)
        return out


def merge_values(path, calculated):
    """Write LibreOffice's calculated values into the formula cells of the
    ORIGINAL file, leaving every other part and byte as it was — its charts,
    drop-downs, styles and extensions are the user's, not LibreOffice's.
    Returns how many cells were written, or None without lxml."""
    etree = load_lxml()
    if etree is None:
        return None
    values = calculated_values(calculated)
    count = 0
    replaced = {}
    with zipfile.ZipFile(path) as z:
        for name, part in sheet_parts(z).items():
            root = etree.fromstring(z.read(part), etree.XMLParser(remove_blank_text=False, resolve_entities=False))
            changed = False
            for c in root.iter(f"{{{NS_SML}}}c"):
                f = c.find(f"{{{NS_SML}}}f")
                if f is None or re.search(r"\[\d+\]", f.text or ""):
                    continue  # a link to another workbook: LibreOffice cannot open it; keep the saved value
                for old in c.findall(f"{{{NS_SML}}}v") + c.findall(f"{{{NS_SML}}}is"):
                    c.remove(old)
                c.attrib.pop("t", None)
                got = values.get((name, c.get("r")))
                changed = True
                if got is None:
                    continue
                t, text = got
                if t == "str" and text in CELL_ERRORS:
                    t = "e"
                if t != "n":
                    c.set("t", t)
                v = etree.Element(f"{{{NS_SML}}}v")
                v.text = text
                f.addnext(v)
                count += 1
            if changed:
                replaced[part] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        tmp = path + ".recalc-tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
            for info in z.infolist():
                out.writestr(info, replaced.get(info.filename, z.read(info.filename)))
    os.replace(tmp, path)
    return count


def render(path, out_dir):
    soffice = find_soffice()
    if not soffice:
        print("VISUAL CHECK UNAVAILABLE: LibreOffice is not installed, so the file cannot be rendered here. "
              "The structure check above passed; tell the user the layout was not visually checked "
              "(they can install LibreOffice from libreoffice.org to enable it). "
              "Installing LibreOffice (about 1 GB) is the user's choice: do not install it yourself unless they ask.")
        return
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        # A private profile: a running LibreOffice (the user's own) would
        # otherwise swallow the headless conversion and produce nothing.
        profile = "file://" + os.path.join(tmp, "profile").replace("\\", "/")
        r = subprocess.run([soffice, f"-env:UserInstallation={profile}", "--headless",
                            "--convert-to", "pdf", "--outdir", tmp, path],
                           capture_output=True, text=True, timeout=300)
        pdfs = [f for f in os.listdir(tmp) if f.lower().endswith(".pdf")]
        if not pdfs:
            fail(f"LibreOffice could not open it to render: {(r.stderr or r.stdout).strip()[-400:]}")
        pdf = os.path.join(tmp, pdfs[0])
        pymupdf = load_pymupdf()
        if pymupdf is None:
            dest = os.path.join(out_dir, os.path.basename(pdf))
            shutil.copy(pdf, dest)
            print(f"RENDERED to PDF (page images unavailable): {dest} — `Read` it to look.")
            return
        doc = pymupdf.open(pdf)
        stem = os.path.splitext(os.path.basename(path))[0]
        shown = []
        for i, page in enumerate(doc):
            if i >= 20:
                break
            img = os.path.join(out_dir, f"{stem}-page{i + 1}.png")
            page.get_pixmap(dpi=80).save(img)
            shown.append(img)
        print(f"RENDERED {len(doc)} page(s). LOOK at them with `Read` before saying it is done:")
        for img in shown:
            print(f"  {img}")
        second_look(shown, os.path.basename(path))


def second_look(images, what):
    """The reviewer call, ready to send."""
    import json
    prompt = "Rendered pages of " + what + ":\n" + "\n".join(images)
    call = {"subagent_type": "visual-review", "description": "Look at the rendered pages", "prompt": prompt}
    print("NEXT — a second look, before you say it is done (a file you made or changed): call\n"
          f"  Agent {json.dumps(call, ensure_ascii=False)}\n"
          "and fix what it finds that you can see too. Your own look does not replace it.")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__ or "usage: python check_office.py FILE [--render DIR]")
        return 2
    path = argv[0]
    raw_ext = os.path.splitext(path)[1].lower()
    ext = FAMILY.get(raw_ext, raw_ext)
    if ext not in MAIN_PART:
        print(f"usage: python check_office.py FILE.docx|.xlsx|.pptx [--render DIR] (got {ext or 'no extension'})")
        return 2
    if not os.path.exists(path):
        fail(f"{path} does not exist.")
    # .xlsx only: LibreOffice re-saving a .xlsm or template would drop its
    # macros or turn it into a plain workbook.
    if "--recalc" in argv and raw_ext == ".xlsx" and zipfile.is_zipfile(path):
        recalc(path)
    elif "--recalc" in argv and ext == ".xlsx":
        print(f"RECALC SKIPPED: LibreOffice would save a {raw_ext} as a plain workbook (dropping its macros "
              "or template type). Excel calculates the formulas when the file is opened.")
    check_structure(path, ext)
    global REPAIRED_FIRST
    REPAIRED_FIRST = "--repair" in argv
    if "--repair" in argv:
        etree = load_lxml()
        if etree is None:
            print("REPAIR UNAVAILABLE: lxml could not be installed (offline?).")
        else:
            fixes = repair(etree, path)
            if fixes:
                print(f"REPAIRED {len(fixes)} issue(s) in place in {path}:")
                for f in fixes[:20]:
                    print(f"  {f}")
                if len(fixes) > 20:
                    print(f"  … {len(fixes) - 20} more")
            else:
                print("REPAIR: nothing needed fixing.")
    if "--no-schema" not in argv:
        original = argv[argv.index("--original") + 1] if "--original" in argv else None
        if original and not os.path.exists(original):
            fail(f"--original {original} does not exist.")
        check_schema(path, original)
    if "--source" in argv and ext in (".pptx", ".docx"):
        src = argv[argv.index("--source") + 1] if argv.index("--source") + 1 < len(argv) else None
        if not src or not os.path.exists(src):
            fail(f"--source {src} does not exist.")
        check_source(path, ext, src)
    if "--compare" in argv and ext == ".docx":
        # What changed since an earlier export; IDENTICAL TEXT when nothing did.
        i = argv.index("--compare")
        prev = argv[i + 1] if i + 1 < len(argv) else None
        if not prev or not os.path.exists(prev):
            fail(f"--compare {prev} does not exist.")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from docx_stats import compare_lines, stats as docx_stats
        identical, lines = compare_lines(docx_stats(prev), docx_stats(path))
        if identical:
            print(f"IDENTICAL TEXT: {os.path.basename(path)} has exactly the text of {os.path.basename(prev)}.")
        else:
            print(f"CHANGED from {os.path.basename(prev)}: " + "; ".join(lines) + ".")
    if "--author" in argv:
        authors = [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--author"]
        if ext != ".docx":
            print("REDLINE CHECK SKIPPED: --author is for Word documents.")
        else:
            original = argv[argv.index("--original") + 1] if "--original" in argv else None
            check_redline(path, original, authors)
    if "--render" in argv:
        i = argv.index("--render")
        # A temp folder by default: the page images are scratch, and one beside
        # the document leaves a folder in the user's project to delete.
        given = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else None
        out_dir = given or tempfile.mkdtemp(prefix="multilo-preview-")
        render(path, out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
