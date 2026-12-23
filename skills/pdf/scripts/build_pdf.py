# pdf — build a PDF document (write it with `Write`, run it with `Bash`).
#
# Use this for a PDF made from content or data (a report, a handout, a table).
# For a PDF of an existing Word file or slide deck, convert THAT instead (see
# the skill). The agent edits the `# === EDIT ===` block, then runs
# `python build_pdf.py`. reportlab comes with Multilo's Python (and installs
# itself if missing).

import os
import subprocess
import sys
from pathlib import Path

try:
    import reportlab  # noqa: F401
except ImportError:
    # By full path: Windows would run a project's own uv.exe first.
    uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
               for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
    for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, "reportlab"],
                [sys.executable, "-I", "-m", "pip", "install", "reportlab"]):
        try:
            if subprocess.run(cmd, capture_output=True).returncode == 0:
                break
        except FileNotFoundError:
            continue

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# Run in place, from the skill's own folder, this template writes nothing:
# its example output would be left in the user's project (a stray
# `report.pdf` for the user to delete). Write an adapted copy, set OUT,
# and run that.
if (Path(__file__).resolve().parent.name == "scripts"
        and (Path(__file__).resolve().parent.parent / "SKILL.md").exists()):
    print(f"{Path(__file__).name} is the skill's template, so it wrote nothing. "
          "Write an adapted copy (set OUT to the file you want) and run the copy.")
    sys.exit(0)

# === EDIT ====================================================================
OUT = "report.pdf"             # path to write, relative to the working directory
TITLE = "Results summary"
AUTHOR = ""                    # shown in the PDF's properties; leave empty if unknown
PAGE_NUMBERS = True            # "Page n of N" at the foot of every page
# The built-in font (Helvetica, with Symbol for Greek letters and maths signs)
# has no Chinese, Arabic, Cyrillic or Unicode subscripts such as ₂: those
# would print as black boxes, so the script refuses them. Set FONT_FILE to a
# .ttf that has those characters (on a Mac:
# "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"; on Windows:
# "C:/Windows/Fonts/arial.ttf"), and its bold to FONT_BOLD_FILE if there is one.
FONT_FILE = ""
FONT_BOLD_FILE = ""

# The document, in order. Each entry is one of:
#   ("heading", level, "text")        level 1–3
#   ("paragraph", "text")             <b>, <i>, <sub>, <super> markup: H<sub>2</sub>O, x<super>2</super>
#                                     (escape a literal & < > as &amp; &lt; &gt;)
#   ("bullets", ["item", "item"])
#   ("table", ["Header", ...], [[cell, ...], ...])   real values only
#   ("image", "figures/fig1.png", 15, "Figure 1. Caption")   width in cm
BLOCKS = [
    ("heading", 1, "Overview"),
    ("paragraph", "Replace this with the real content."),
    ("table", ["Sample", "Treatment", "Yield (g)"], [
        ["S-01", "control", 12.4],
        ["S-02", "treated", 15.2],
    ]),
]
# === END EDIT ================================================================

styles = getSampleStyleSheet()
body_font, bold_font = "Helvetica", "Helvetica-Bold"
if FONT_FILE:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.fonts import addMapping
    pdfmetrics.registerFont(TTFont("Body", FONT_FILE))
    pdfmetrics.registerFont(TTFont("Body-Bold", FONT_BOLD_FILE or FONT_FILE))
    addMapping("Body", 0, 0, "Body"); addMapping("Body", 1, 0, "Body-Bold")
    addMapping("Body", 0, 1, "Body"); addMapping("Body", 1, 1, "Body-Bold")
    body_font, bold_font = "Body", "Body-Bold"
    for st in styles.byName.values():
        st.fontName = bold_font if "Bold" in getattr(st, "fontName", "") else body_font
else:
    # Characters the built-in font cannot draw come out as black boxes: stop
    # before writing a PDF with holes in it.
    def _texts(b):
        for part in b[1:]:
            if isinstance(part, str):
                yield part
            elif isinstance(part, (list, tuple)):
                for x in part:
                    yield from (_texts((None, x)) if isinstance(x, (list, tuple)) else [str(x)])
    from reportlab.pdfbase import pdfmetrics
    _font = pdfmetrics.getFont("Helvetica")

    def _boxed(ch):
        # reportlab draws a character it has no glyph for as ZapfDingbats "n",
        # a black square (U+25A0 itself is the one honest use of it).
        if ch == "\u25a0" or ord(ch) < 0x80:
            return False
        return any(f.fontName == "ZapfDingbats" and b == b"n"
                   for f, b in pdfmetrics.unicode2T1(ch, [_font] + _font.substitutionFonts))

    bad = sorted({ch for b in BLOCKS for t in [TITLE, *_texts(b)] for ch in t if _boxed(ch)})
    if bad:
        print("STOPPED: the built-in font has no " + " ".join(bad) + " — they would print as black boxes. "
              "Use <sub>/<super> markup for sub- and superscripts, or set FONT_FILE to a .ttf that has them.")
        sys.exit(1)
story = [Paragraph(TITLE, styles["Title"]), Spacer(1, 0.4 * cm)]
for block in BLOCKS:
    kind = block[0]
    if kind == "heading":
        story.append(Paragraph(block[2], styles[f"Heading{max(1, min(3, int(block[1])))}"]))
    elif kind == "paragraph":
        story += [Paragraph(block[1], styles["BodyText"]), Spacer(1, 0.2 * cm)]
    elif kind == "bullets":
        story.append(ListFlowable([ListItem(Paragraph(str(i), styles["BodyText"])) for i in block[1]], bulletType="bullet"))
    elif kind == "table":
        # An unknown value is an empty cell — never "0" or "N/A".
        data = [block[1]] + [["" if v is None else str(v) for v in row] for row in block[2]]
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
            ("FONTNAME", (0, 0), (-1, -1), body_font),
            ("FONTNAME", (0, 0), (-1, 0), bold_font),
        ]))
        story += [t, Spacer(1, 0.3 * cm)]
    elif kind == "image":
        img = Image(block[1])
        ratio = img.imageHeight / float(img.imageWidth)
        img.drawWidth = float(block[2]) * cm
        img.drawHeight = img.drawWidth * ratio
        story.append(img)
        if len(block) > 3 and block[3]:
            story.append(Paragraph(block[3], styles["Italic"]))
    else:
        raise ValueError(f"Unknown block kind: {kind!r}")

class NumberedCanvas(canvas.Canvas):
    """Draws "Page n of N" once the page count is known."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pages = []

    def showPage(self):
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            self.setFont(body_font, 8)
            self.setFillColor(colors.grey)
            self.drawCentredString(self._pagesize[0] / 2, 1.2 * cm, f"Page {self._pageNumber} of {total}")
            super().showPage()
        super().save()


out = Path(OUT)
out.parent.mkdir(parents=True, exist_ok=True)
SimpleDocTemplate(str(out), pagesize=A4, title=TITLE, author=AUTHOR).build(
    story, canvasmaker=NumberedCanvas if PAGE_NUMBERS else canvas.Canvas)
print(f"Wrote {out.resolve()} — {len(BLOCKS)} blocks")
