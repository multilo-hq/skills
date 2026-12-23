# slides — build a PowerPoint (.pptx) (write it with `Write`, run it with `Bash`).
#
# The agent edits the `# === EDIT ===` block, then runs `python build_pptx.py`.
# python-pptx comes with Multilo's Python; the import below installs it only if
# it is missing (another environment, say).
#
# Design, the way finished academic templates do it: white content slides with
# black body text; ONE main colour for the title and section slides, numbered
# circles, card headers and table header rows, always with WHITE text on it; the
# other palette colours only as accents. Every fill is a dark shade that keeps
# white text readable (>= 4.5:1, checked below), never a bright tint. No
# decorative bars or stripes (under titles, along edges): whitespace and the
# colour blocks do that job.

import difflib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

def ensure(module, package=None):
    """Import a module, installing it into this Python on first use (uv in
    Multilo's Python, which has no pip; pip elsewhere)."""
    try:
        return __import__(module)
    except ImportError:
        # By full path: Windows would run a project's own uv.exe first.
        uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
                   for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
        for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, package or module],
                    [sys.executable, "-I", "-m", "pip", "install", package or module]):
            try:
                if subprocess.run(cmd, capture_output=True).returncode == 0:
                    break
            except FileNotFoundError:
                continue
        return __import__(module)


try:
    import pptx  # python-pptx
except ImportError:
    # By full path: Windows would run a project's own uv.exe first.
    uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
               for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
    for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, "python-pptx"],
                [sys.executable, "-I", "-m", "pip", "install", "python-pptx"]):
        try:
            if subprocess.run(cmd, capture_output=True).returncode == 0:
                break
        except FileNotFoundError:
            continue
    import pptx

from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Run in place, from the skill's own folder, this template writes nothing:
# its example output would be left in the user's project (a stray
# `talk.pptx` for the user to delete). Write an adapted copy, set OUT,
# and run that.
if (Path(__file__).resolve().parent.name == "scripts"
        and (Path(__file__).resolve().parent.parent / "SKILL.md").exists()):
    print(f"{Path(__file__).name} is the skill's template, so it wrote nothing. "
          "Write an adapted copy (set OUT to the file you want) and run the copy.")
    sys.exit(0)

# === EDIT ====================================================================
OUT = "talk.pptx"              # path to write, relative to the working directory
TITLE = "Iron isotope fractionation during goethite dissolution"
SUBTITLE = "Lab meeting · 1 October 2026"   # used when AUTHORS etc. are not given
AUTHORS = ""                   # "Dana Okafor¹, Lukas Brenner²"  (¹ ² for affiliations)
AFFILIATIONS = []              # ["¹ Oregon State University", "² ETH Zürich"]
VENUE = ""                     # "AGU Fall Meeting 2026 · H23B-04"
DATE = ""                      # "15 December 2026"
LOGOS = []                     # institution/funder logo files for the title slide (the user's own)
FOOTER = ""                    # short line at the foot of every slide, e.g. "Okafor · AGU 2026"
MIN_PT = 24                    # body text never smaller (AGU asks 28; most venues 18–24)
REFERENCES = {}                # {"Raiswell & Canfield 2012": "Raiswell, R., & Canfield, D. E. (2012). …"}
VENUE_PROFILE = ""             # "agu", "acs", "ieee", "aps", "sfn", "asco", "egu", "chi" (venue_guide.py): its
                               # minimum text size, required slides, what it forbids, talk length
TALK_MINUTES = 0               # speaking minutes (0 = the venue's); checks the slide count
BUILD_MODE = "click"           # slides with "build": "click" = PowerPoint animations; "slides" = one
                               # slide per step (Beamer style; keeps the steps in a PDF)
PALETTE = "navy"               # "navy", "warm" (green / orange / gold) or "teal"
ICONS = ""                     # the full path that slide_icons.py search prints; "" = no icons
TEMPLATE = ""                  # the user's .pptx/.potx to build in: its layouts, fonts, colours, size;
                               # "" = the built-in look (PALETTE)

# One entry per slide, in order. RESEARCH TALKS use dicts — the assertion–
# evidence form: "title" is a full SENTENCE stating the slide's takeaway
# (≤ 2 lines), the body is the evidence, not bullets. Any dict takes "notes"
# (what you say) and "cite" ("Raiswell & Canfield 2012" — shown at the foot,
# listed on the references slide).
#   {"kind": "evidence", "title": "…", "image": "figures/fig1a.png",
#    "callouts": [{"text": "pulse at each anoxic start", "at": [0.55, 0.15], "point": [0.42, 0.08]},
#                 {"band": [0.30, 0.45], "text": "anoxic"}, {"box": [x0, y0, x1, y1], "text": "…"}],
#    "caption": "Figure 1a, adapted from Okafor et al. 2026",
#    "side": ["−1.32 ‰ oscillating", "−0.54 ‰ static anoxic"]}   ≤ 2 key readings, large, beside a narrow figure
#       ONE figure (one panel) as large as the slide allows; ≤ 2 callouts drawn on
#       it — positions are fractions of the IMAGE (0,0 top-left, 1,1 bottom-right):
#       a label at "at" with an arrow to "point", a shaded x-range "band", or a "box"
#   {"kind": "chart", "title": "…", "chart": "column", "categories": [...],
#    "series": [("Name", [values])], "highlight": "Name or category", "y_title": "δ56Fe (‰)"}
#       native chart; lines are labelled at their end instead of a legend; the
#       highlighted series/bar in colour, the rest grey
#   {"kind": "number", "title": "…", "value": "2.4×", "label": "more iron released",
#    "detail": "18.6 ± 2.1 vs 7.8 ± 1.3 mg L⁻¹ by day 42"}   the result as one big number
#   {"kind": "diagram", "title": "…", "nodes": [{"id": "R", "text": "Reactive Fe(III)", "at": [0, 0]}, …],
#    "edges": [{"from": "R", "to": "aq", "text": "k_R"}], "highlight": "R"}
#       a model, mechanism or pipeline: boxes on a grid ("at": [column, row]) and labelled arrows
#   {"kind": "equation", "title": "…", "tex": r"\\frac{dC}{dt} = -kC", "terms": [("k", "rate constant (h⁻¹)")]}
#   {"kind": "question", "title": "Research question", "text": "Does redox oscillation change …?"}
#   {"kind": "compare", "title": "…", "left": {"heading": "…", "text": "…", "image": "…"}, "right": {…}}
#   {"kind": "takehome", "title": "…", "points": ["assertion", "assertion", "assertion"]}  2–3
#   {"kind": "acknowledgements", "funding": "NSF EAR-2245561", "people": ["…"], "logos": []}
#   {"kind": "references"}      every cited source, in order of first use (from REFERENCES)
#   {"kind": "closing", "title": "Questions?", "contact": "email", "link": "https://doi.org/…"}  (QR code for the link)
#   {"kind": "disclosure", "items": ["Funding: NSF EAR-2245561", "No financial conflicts of interest"]}
#       conflicts of interest / funding — ONLY what the user or the paper states; some
#       venues require it first (SfN), others forbid your own (ASCO shows it)
#   {"kind": "backup"}          slides after it are backups, numbered B1, B2 …
# Any slide may take "build": True — its parts appear one click at a time:
# callouts after the figure, take-homes, steps, cards, bars, bullets. Use it
# where the talk tells a sequence; not on every slide.
# The tuple kinds below also work as dicts ({"kind": "steps", "title": …, "items": […]}).
#
#   ("bullets", "Slide title", ["point", "point"], "speaker notes or ''")
#   ("image", "Slide title", "figures/fig1.png", "speaker notes or ''")
#   ("figure", "Slide title", "figures/fig1.png", ["point", ...], "notes")
#       the figure on the left, 1–4 short points about it on the right
#   ("chart", "Slide title", "column", ["2022", "2023"], [("Series", [1.2, 3.4]), ...], "notes")
#       a NATIVE PowerPoint chart (editable, its data inside): "column", "bar",
#       "line" or "pie" (one series). Numbers only from the source; None = no value
#   ("table", "Slide title", ["Header", ...], [[cell, ...], ...], "notes or ''")
#   ("section", "Section title", "notes or ''")          a full-colour divider
#   ("steps", "Slide title", [("Step", "one line"), ...], "notes or ''")   2–5,
#       numbered circles in order: a method, a pipeline, an agenda; a third
#       item, ("Step", "one line", "icon-name"), puts that icon in the circle
#   ("icons", "Slide title", [("icon-name", "Heading", "one line"), ...], "notes")
#       2–4 rows, each an icon in a circle, a bold heading and a line: aims,
#       features, take-home points. Icon names: `slide_icons.py search WORD`
#   ("cards", "Slide title", [("Heading", "one or two lines"), ...], "notes")
#       2–4 side by side: aims, findings, options to compare
#   ("stats", "Slide title", [("87%", "what it measures"), ...], "notes")  2–4
#       key numbers in circles — only numbers from the source
# One idea per slide; at most ~6 short bullets. Real content only.
SLIDES = [
    ("bullets", "Why it matters", [
        "Replace these with the real points",
        "One sentence per bullet",
    ], ""),
]
# === END EDIT ================================================================
# Settings an adapted copy may leave out take their defaults.
AUTHORS = globals().get("AUTHORS", "")
AFFILIATIONS = globals().get("AFFILIATIONS", [])
VENUE = globals().get("VENUE", "")
DATE = globals().get("DATE", "")
LOGOS = globals().get("LOGOS", [])
FOOTER = globals().get("FOOTER", "")
MIN_PT = max(18, int(globals().get("MIN_PT", 24)))
REFERENCES = globals().get("REFERENCES", {})
BUILD_MODE = globals().get("BUILD_MODE", "click")
VENUE_PROFILE = str(globals().get("VENUE_PROFILE", "") or "").lower()
TALK_MINUTES = int(globals().get("TALK_MINUTES", 0) or 0)


def load_venue(key):
    """The venue's profile from venues.json, wherever this copy runs from."""
    import os
    for base in (Path(__file__).resolve().parent if "__file__" in globals() else None,
                 Path(ICONS).resolve().parent.parent if ICONS else None,
                 Path(os.environ.get("MULTILO_APP_DIR", "")) / "src" / "builtin-skills" / "pptx" / "scripts"):
        if base and (base / "venues.json").exists():
            venues = json.loads((base / "venues.json").read_text(encoding="utf-8"))["venues"]
            if key not in venues:
                raise ValueError(f"VENUE_PROFILE {key!r}: known venues are {', '.join(venues)}")
            return venues[key]
    print(f"NOTE: venues.json not found, so VENUE_PROFILE {key!r} is not applied — set MIN_PT and TALK_MINUTES yourself.")
    return None


VENUE_RULES = load_venue(VENUE_PROFILE) if VENUE_PROFILE else None
if VENUE_RULES:
    MIN_PT = max(MIN_PT, int(VENUE_RULES.get("min_pt", MIN_PT)))
    TALK_MINUTES = TALK_MINUTES or int(VENUE_RULES.get("minutes", 0))
ICONS = globals().get("ICONS", "")
TEMPLATE = globals().get("TEMPLATE", "")
SUBTITLE = globals().get("SUBTITLE", "")
PALETTE = globals().get("PALETTE", "navy")

# main = title/section backgrounds, circles, table headers; accents = card
# headers after the first, small highlights; tint = light fill behind black text.
PALETTES = {
    "navy": {"main": "1F3A68", "accents": ["0F766E", "B45309"], "tint": "EEF2F8"},
    "warm": {"main": "15803D", "accents": ["C2410C", "A16207"], "tint": "F0F7F1"},
    "teal": {"main": "0F5F5C", "accents": ["1F3A68", "9A3412"], "tint": "ECF5F4"},
}
# Charts use Okabe–Ito, readable with colour-blindness, not the slide palette.
CHART_COLOURS = ["0072B2", "E69F00", "009E73", "D55E00", "CC79A7", "56B4E9", "F0E442", "000000"]
INK = RGBColor(0x11, 0x14, 0x18)      # body text on white or tint
MUTED = RGBColor(0x4A, 0x55, 0x68)    # secondary text on white
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def contrast_with_white(hex_):
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_[i:i + 2], 16) for i in (0, 2, 4))
    lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
    return 1.05 / (lum + 0.05)


def darken_for_white(hex_):
    """The colour, darkened just enough for white text on it (>= 4.5:1)."""
    r, g, b = (int(hex_[i:i + 2], 16) for i in (0, 2, 4))
    while contrast_with_white(f"{r:02X}{g:02X}{b:02X}") < 4.5:
        r, g, b = int(r * 0.9), int(g * 0.9), int(b * 0.9)
    return f"{r:02X}{g:02X}{b:02X}"


def tint_of(hex_, keep=0.1):
    r, g, b = (int(hex_[i:i + 2], 16) for i in (0, 2, 4))
    return "".join(f"{int(255 - (255 - v) * keep):02X}" for v in (r, g, b))


def open_template(path):
    """The user's deck or template, its own slides removed. A .potx is a
    presentation under a template content type: opened as one, saved as one
    only when OUT is a .potx."""
    src = Path(path)
    if not src.exists():
        raise ValueError(f"TEMPLATE {path!r} does not exist")
    try:
        deck = pptx.Presentation(str(src))
    except Exception:  # noqa: BLE001 — a .potx main part python-pptx will not open
        import tempfile
        import zipfile
        tmp = Path(tempfile.mkdtemp()) / "template.pptx"
        with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "[Content_Types].xml":
                    data = data.replace(b"presentationml.template.main+xml", b"presentationml.presentation.main+xml")
                zout.writestr(item, data)
        deck = pptx.Presentation(str(tmp))
    ids = deck.slides._sldIdLst
    for sid in list(ids):
        deck.part.drop_rel(sid.rId)
        ids.remove(sid)
    return deck


def theme_colours(deck):
    """accent1..6, dk1 of the deck's theme as hex."""
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    out = {}
    try:
        theme = deck.slide_master.part.part_related_by(RT.THEME)
        from lxml import etree
        root = etree.fromstring(theme.blob)
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        for name in ("dk1", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6"):
            el = root.find(f".//a:clrScheme/a:{name}/*", ns)
            if el is not None:
                out[name] = el.get("val") if el.tag.endswith("srgbClr") else el.get("lastClr")
    except Exception:  # noqa: BLE001 — no readable theme: the built-in palette stays
        pass
    return {k: v for k, v in out.items() if v}


if TEMPLATE:
    prs = open_template(TEMPLATE)
    theme = theme_colours(prs)
    accents = [theme[k] for k in ("accent1", "accent2", "accent3") if k in theme] or [PALETTES["navy"]["main"]]
    pal = {"main": darken_for_white(accents[0]), "accents": [darken_for_white(a) for a in accents[1:]],
           "tint": tint_of(accents[0])}
    if theme.get("dk1"):
        INK = RGBColor.from_string(theme["dk1"])
else:
    pal = PALETTES[PALETTE]
    for h in [pal["main"], *pal["accents"]]:
        # A fill white text cannot be read on is the one mistake this design must
        # not make — a brighter shade has to be darkened, not shipped.
        if contrast_with_white(h) < 4.5:
            raise ValueError(f"#{h} is too light for white text ({contrast_with_white(h):.1f}:1, need 4.5)")
    prs = pptx.Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)  # 16:9
MAIN = RGBColor.from_string(pal["main"])
FILLS = [MAIN] + [RGBColor.from_string(h) for h in pal["accents"]]
TINT = RGBColor.from_string(pal["tint"])
W, H = prs.slide_width, prs.slide_height
MARGIN = Inches(0.7) if W > Inches(11) else Inches(0.5)


def _types(layout):
    return [ph.placeholder_format.type for ph in layout.placeholders]


def pick_layout(role):
    """A template layout by what it holds, not its (often translated) name."""
    from pptx.enum.shapes import PP_PLACEHOLDER as PH
    furniture = {PH.DATE, PH.FOOTER, PH.SLIDE_NUMBER}
    layouts = list(prs.slide_layouts)
    def content(l):
        return [t for t in _types(l) if t not in furniture and t not in (PH.TITLE, PH.CENTER_TITLE)]
    def has_title(l):
        return any(t in (PH.TITLE, PH.CENTER_TITLE) for t in _types(l))
    if role == "title":
        hit = [l for l in layouts if PH.CENTER_TITLE in _types(l)]
    elif role == "section":
        hit = [l for l in layouts if "section" in l.name.lower() and has_title(l)]
    elif role == "content":
        hit = [l for l in layouts if PH.TITLE in _types(l) and len(content(l)) == 1
               and content(l)[0] in (PH.BODY, PH.OBJECT)]
    else:  # title only
        hit = [l for l in layouts if PH.TITLE in _types(l) and not content(l)]
    if not hit and role in ("section", "content"):
        return pick_layout("title_only")
    if not hit and role == "title_only":
        hit = [l for l in layouts if has_title(l)]
    return (hit or layouts)[0]


# Where content goes: under the title, above the bottom margin. The built-in
# look is drawn for a 7.5 in tall slide with content from 1.8 in; Y()/L() map
# those numbers into this deck's own space.
X0, XW = MARGIN, W - 2 * MARGIN   # left edge and width of the content area
if TEMPLATE:
    # The area the template's designer left for content: its content layout's
    # body placeholder. Without one, everything under the title.
    _body = next((ph for ph in pick_layout("content").placeholders
                  if ph.placeholder_format.idx != 0 and ph.width and ph.height
                  and ph.width * ph.height > 0.25 * W * H), None)
    _t = next((ph for ph in pick_layout("title_only").placeholders
               if ph.placeholder_format.type is not None and ph.placeholder_format.idx == 0), None)
    if _body is not None:
        X0, XW, CONTENT_TOP, CONTENT_H = _body.left, _body.width, _body.top, _body.height
    else:
        CONTENT_TOP = (_t.top + _t.height + Inches(0.2)) if _t is not None else Inches(1.6)
        CONTENT_H = max(H - CONTENT_TOP - Inches(0.6), Inches(2.5))
else:
    # Ends above the foot line (citation, slide number), 0.75 in from the edge.
    CONTENT_TOP, CONTENT_H = Inches(1.8), Inches(4.95)
K = CONTENT_H / Inches(5.2)


def Y(inches):
    """A built-in-look top position (inches on a 7.5 in slide) in this deck."""
    return int(CONTENT_TOP + (Inches(inches) - Inches(1.8)) * K)


def L(inches):
    """A built-in-look height or circle size, scaled to this deck."""
    return int(Inches(inches) * min(K, 1.0) if inches > 0 else 0)


def add_notes(slide, notes):
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


def fill_background(slide, color):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color


def style_text(frame, size, color, bold=False, align=None):
    for p in frame.paragraphs:
        if align is not None:
            p.alignment = align
        for r in p.runs:
            r.font.size, r.font.color.rgb, r.font.bold = Pt(size), color, bold


def box(slide, shape_type, left, top, width, height, fill, text="", size=18,
        color=WHITE, bold=True):
    """A filled shape, no outline, its text centred in it."""
    shape = slide.shapes.add_shape(shape_type, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    # The stock shape style adds a drop shadow and outline; flat fills only.
    style = shape._element.find('{http://schemas.openxmlformats.org/presentationml/2006/main}style')
    if style is not None:
        shape._element.remove(style)
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.text = text
    style_text(tf, size, color, bold, PP_ALIGN.CENTER)
    return shape


def text(slide, left, top, width, height, value, size, color=INK, bold=False,
         align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.text = value
    style_text(tf, size, color, bold, align)
    return tb


def content_slide(title, layout=5):
    """White slide, title in the main colour. The default layouts are 4:3, so
    the title is placed for the 16:9 width. In a TEMPLATE the layout's own
    title, in its own place and style."""
    if TEMPLATE:
        slide = prs.slides.add_slide(pick_layout("content" if layout == 1 else "title_only"))
        if slide.shapes.title is not None:
            slide.shapes.title.text = title
        return slide
    slide = prs.slides.add_slide(prs.slide_layouts[layout])
    t = slide.shapes.title
    t.left, t.top, t.width, t.height = MARGIN, Inches(0.3), W - 2 * MARGIN, Inches(1.3)
    t.text = title
    t.text_frame.vertical_anchor = MSO_ANCHOR.BOTTOM
    t.text_frame.word_wrap = True
    t.text_frame.margin_left = 0  # flush with the content below
    # A sentence headline (assertion–evidence) runs to two lines: 32 pt keeps
    # two lines inside the box; a short topic title stays large.
    style_text(t.text_frame, 34 if len(title) <= 45 else 30, MAIN, True, PP_ALIGN.LEFT)
    return slide


def alt_text(shape, value):
    """Alt text a screen reader announces (PowerPoint's "Alt Text")."""
    for el in shape._element.iter():
        if el.tag.endswith("}cNvPr"):
            el.set("descr", value)
            return


def place_picture(slide, path, left, top, width, height, alt):
    """The figure as large as fits the box, aspect kept, centred in it."""
    pic = slide.shapes.add_picture(path, left, top, height=height)
    if pic.width > width:  # a wide figure: fit the width instead
        ratio = width / pic.width
        pic.width, pic.height = int(pic.width * ratio), int(pic.height * ratio)
    pic.left = int(left + (width - pic.width) / 2)
    pic.top = int(top + (height - pic.height) / 2)
    alt_text(pic, alt)
    return pic


CHART_TYPES = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
               "line": XL_CHART_TYPE.LINE_MARKERS, "pie": XL_CHART_TYPE.PIE}


def add_chart(slide, kind, categories, series, title):
    if kind not in CHART_TYPES:
        raise ValueError(f"chart type {kind!r}: use one of {', '.join(CHART_TYPES)}")
    if kind == "pie" and len(series) != 1:
        raise ValueError("a pie chart takes exactly one series")
    data = CategoryChartData()
    data.categories = [str(c) for c in categories]
    for name, values in series:
        if len(values) != len(categories):
            raise ValueError(f"series {name!r} has {len(values)} values for {len(categories)} categories")
        data.add_series(str(name), values)
    frame = slide.shapes.add_chart(CHART_TYPES[kind], X0, Y(1.7), XW, L(5.3), data)
    alt_text(frame, f"{kind} chart: {title}")
    chart = frame.chart
    chart.font.size = Pt(14)
    chart.font.color.rgb = INK
    chart.has_title = False  # the slide title says what it shows
    plot = chart.plots[0]
    plot.has_data_labels = True
    labels = plot.data_labels
    labels.font.size = Pt(12)
    if kind == "pie":
        labels.show_value = False
        labels.show_percentage = True
        labels.position = XL_LABEL_POSITION.OUTSIDE_END
        for i, point in enumerate(plot.series[0].points):
            point.format.fill.solid()
            point.format.fill.fore_color.rgb = RGBColor.from_string(CHART_COLOURS[i % len(CHART_COLOURS)])
    else:
        plot.vary_by_categories = False
        if kind == "line":
            labels.position = XL_LABEL_POSITION.ABOVE
        else:
            plot.gap_width = 60
            labels.position = XL_LABEL_POSITION.OUTSIDE_END
        for i, s in enumerate(plot.series):
            colour = RGBColor.from_string(CHART_COLOURS[i % len(CHART_COLOURS)])
            if kind == "line":
                s.format.line.color.rgb = colour
                s.format.line.width = Pt(2.5)
                s.smooth = False
            else:
                s.format.fill.solid()
                s.format.fill.fore_color.rgb = colour
                # Said outright: left out, LibreOffice (and so this skill's
                # renders) draws a negative bar as a positive one.
                s.invert_if_negative = False
        value_axis = chart.value_axis
        # Tick labels with the data's own decimals: no 2.77E-17 at the zero line.
        decimals = max((len(f"{v:.6g}".split(".")[1]) if "." in f"{v:.6g}" else 0)
                       for _, vals in series for v in vals if isinstance(v, (int, float))) if series else 0
        value_axis.tick_labels.number_format = "#,##0" + ("." + "0" * min(decimals, 3) if decimals else "")
        value_axis.tick_labels.number_format_is_linked = False
        if any(isinstance(v, (int, float)) and v < 0 for _, vals in series for v in vals):
            # Labels at the zero line would sit on the negative bars.
            chart.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW
        value_axis.has_major_gridlines = True
        value_axis.major_gridlines.format.line.color.rgb = RGBColor(0xDD, 0xDD, 0xDD)
        value_axis.format.line.fill.background()
        chart.category_axis.format.line.color.rgb = RGBColor(0xBB, 0xBB, 0xBB)
    # python-pptx writes signed axis ids; the schema (and strict readers) want
    # unsigned ones. The same 32 bits read unsigned keep every pairing intact.
    for el in chart._chartSpace.iter():
        if el.tag.rsplit("}", 1)[-1] in ("axId", "crossAx") and el.get("val", "").startswith("-"):
            el.set("val", str(int(el.get("val")) & 0xFFFFFFFF))
    chart.has_legend = kind == "pie" or len(series) > 1
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False


_ICON_SET = None


def icon_png(name, hex_colour, px=512):
    """A lucide icon as a transparent PNG in one colour (rendered by PyMuPDF)."""
    global _ICON_SET
    if _ICON_SET is None:
        if not ICONS or not Path(ICONS).exists():
            raise ValueError("set ICONS to the skill's icons/lucide.json (slide_icons.py search prints the line) to use icons")
        _ICON_SET = json.loads(Path(ICONS).read_text(encoding="utf-8"))["icons"]
    if name not in _ICON_SET:
        near = difflib.get_close_matches(name, list(_ICON_SET), n=5, cutoff=0.5)
        raise ValueError(f"no icon {name!r}" + (f" — did you mean {', '.join(near)}?" if near else
                                                   " — find one with slide_icons.py search WORD"))
    pymupdf = ensure("pymupdf")
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
           f'fill="none" stroke="#{hex_colour}" stroke-width="2" stroke-linecap="round" '
           f'stroke-linejoin="round">{_ICON_SET[name]}</svg>')
    page = pymupdf.open(stream=svg.encode(), filetype="svg")[0]
    pix = page.get_pixmap(matrix=pymupdf.Matrix(px / 24, px / 24), alpha=True)
    return io.BytesIO(pix.tobytes("png"))


def icon_in_circle(slide, name, left, top, d, fill, colour="FFFFFF"):
    """An icon centred in a filled circle — the one motif icons get here."""
    box(slide, MSO_SHAPE.OVAL, left, top, d, d, fill)
    inner = int(d * 0.52)
    pic = slide.shapes.add_picture(icon_png(name, colour), left + (d - inner) // 2,
                                   top + (d - inner) // 2, inner, inner)
    mark_decorative(pic)  # the heading beside it says what it means


def mark_decorative(shape):
    """PowerPoint's "Mark as decorative": screen readers skip it, and the
    Accessibility Checker does not ask for alt text."""
    from lxml import etree
    a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    cnv = next(el for el in shape._element.iter() if el.tag.endswith("}cNvPr"))
    ext_lst = etree.SubElement(cnv, f"{{{a}}}extLst")
    ext = etree.SubElement(ext_lst, f"{{{a}}}ext", uri="{C183D7F6-B498-43B3-948B-1728B52AA6E4}")
    etree.SubElement(ext, "{http://schemas.microsoft.com/office/drawing/2017/decorative}decorative",
                     nsmap={"adec": "http://schemas.microsoft.com/office/drawing/2017/decorative"}, val="1")


def drop_empty_placeholders(slide):
    """A placeholder left empty shows "Click to add text" while editing."""
    for ph in list(slide.placeholders):
        if ph.has_text_frame and not ph.text_frame.text.strip():
            ph._element.getparent().remove(ph._element)


def card_band(items):
    """Top and height of a row of cards: as tall as the longest text needs
    (plus the header), centred in the free area — not stretched to fill it."""
    n = max(len(items), 1)
    width = (XW - Inches(0.35) * (n - 1)) / n
    per_line = max(1, int((width / 12700 - 36) / (LABEL_PT * 0.5)))
    lines = max(max(1, -(-len(str(line)) // per_line)) for _, line in items)
    h = min(int(L(0.95) + Pt(LABEL_PT * 1.3 * lines) + Inches(0.7)), int(CONTENT_H))
    h = max(h, int(Inches(2.2)))
    return CONTENT_TOP + (CONTENT_H - h) // 2, h


def columns(n, top, height, gap=Inches(0.35)):
    width = int((XW - gap * (n - 1)) / n)
    return [(X0 + i * (width + gap), top, width, height) for i in range(n)]


def need(kind, items, low, high):
    if not low <= len(items) <= high:
        raise ValueError(f"{kind}: {len(items)} items — use {low} to {high}, or split the slide")


if TEMPLATE:
    # The template's own title slide, its own look: only the words go in.
    slide = prs.slides.add_slide(pick_layout("title"))
    if slide.shapes.title is not None:
        slide.shapes.title.text = TITLE
    subs = [ph for ph in slide.placeholders if ph.placeholder_format.idx != 0 and ph.has_text_frame]
    if SUBTITLE and subs:
        subs[0].text_frame.text = SUBTITLE
else:
    # Title slide: the whole slide in the main colour, white text.
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    fill_background(slide, MAIN)
    t = slide.shapes.title
    t.left, t.top, t.width, t.height = MARGIN, Inches(2.2), W - 2 * MARGIN, Inches(1.9)
    t.text = TITLE
    t.text_frame.vertical_anchor = MSO_ANCHOR.BOTTOM
    style_text(t.text_frame, 44 if len(TITLE) < 70 else 38, WHITE, True, PP_ALIGN.LEFT)
    sub = slide.placeholders[1]
    if AUTHORS or AFFILIATIONS or VENUE:
        sub.left, sub.top, sub.width, sub.height = MARGIN, Inches(4.45), W - 2 * MARGIN, Inches(2.4)
        tf = sub.text_frame
        tf.word_wrap = True
        lines = [(AUTHORS, 24, True)] + [(a, 16, False) for a in AFFILIATIONS] \
            + [(" · ".join(x for x in (VENUE, DATE) if x), 18, False)]
        lines = [l for l in lines if l[0]]
        for i, (value, size, bold) in enumerate(lines):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.text = value
            para.alignment = PP_ALIGN.LEFT
            para.space_before = Pt(10 if i and lines[i - 1][1] != size else 2)
            for r in para.runs:
                r.font.size, r.font.color.rgb, r.font.bold = Pt(size), WHITE, bold
        for n, logo in enumerate(LOGOS[:3]):
            pic = slide.shapes.add_picture(logo, 0, 0, height=Inches(0.7))
            pic.left = int(W - MARGIN - (n + 1) * (pic.width + Inches(0.3)) + Inches(0.3))
            pic.top = int(H - Inches(0.5) - pic.height)
            alt_text(pic, Path(logo).stem.replace("_", " ").replace("-", " ") + " logo")
    elif SUBTITLE:
        sub.left, sub.top, sub.width, sub.height = MARGIN, Inches(4.55), W - 2 * MARGIN, Inches(0.9)
        sub.text = SUBTITLE
        style_text(sub.text_frame, 22, WHITE, False, PP_ALIGN.LEFT)
    else:
        sub._element.getparent().remove(sub._element)

# ── Research-talk kinds (dict slides) ─────────────────────────────────────────
BODY_PT, LABEL_PT = MIN_PT, max(18, MIN_PT - 4)
SMALL_PT = 16 if MIN_PT < 26 else 18   # captions and citations: read from the room too
CITED = []          # short citations in order of first use
BACKUP = {"on": False}
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


def headline(slide_title):
    """The assertion headline: a sentence, at most two lines."""
    return str(slide_title or "").strip()


def free_area():
    """Left, top, width, height of the content area under the headline."""
    return X0, CONTENT_TOP, XW, CONTENT_H


def arrow_line(slide, x1, y1, x2, y2, colour, width_pt=2.25):
    from pptx.enum.shapes import MSO_CONNECTOR
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, int(x1), int(y1), int(x2), int(y2))
    line.line.color.rgb = colour
    line.line.width = Pt(width_pt)
    ln = line.line._get_or_add_ln()
    from lxml import etree
    tail = etree.SubElement(ln, f"{{{A_NS}}}tailEnd")
    tail.set("type", "triangle"); tail.set("w", "med"); tail.set("len", "med")
    return line


def set_alpha(shape, alpha_pct):
    """Fill transparency (0–100 % opaque) on a solid-filled shape."""
    from lxml import etree
    clr = shape.fill._xPr.find(f".//{{{A_NS}}}srgbClr")
    if clr is not None:
        a = etree.SubElement(clr, f"{{{A_NS}}}alpha")
        a.set("val", str(int(alpha_pct * 1000)))


def label_box(slide, left, top, width, value, size, colour=None, bold=True, align=PP_ALIGN.LEFT, fill=None,
              height=None):
    if height is None:  # as many lines as the text will wrap to
        per_line = max(1, int((int(width) / 12700 - 14) / (size * 0.5)))
        lines = sum(max(1, -(-len(part) // per_line)) for part in str(value).split("\n"))
        height = Pt(size * 1.25 * lines + 8)
    tb = slide.shapes.add_textbox(int(left), int(top), int(width), int(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.text = value
    style_text(tf, size, colour or INK, bold, align)
    if fill is not None:
        tb.fill.solid(); tb.fill.fore_color.rgb = fill
    return tb


def kind_evidence(spec):
    slide = content_slide(headline(spec["title"]))
    left, top, width, height = free_area()
    cap = spec.get("caption")
    if cap:
        height -= Inches(0.5)
    side = spec.get("side") or []
    if len(side) > 2:
        raise ValueError(f"{spec['title'][:40]!r}: {len(side)} side readings — at most 2 (or it is a bullet list)")
    fig_w = int(width * 0.64) if side else width
    pic = place_picture(slide, spec["image"], left, top, fig_w, height, spec.get("alt") or spec["title"])
    if cap:  # belongs to the figure: shown with it, before any build step
        label_box(slide, left, top + height + Inches(0.05), width, cap, SMALL_PT, MUTED, False).name = "Caption"
    if side:
        # The figure's key readings, large, in the space beside it — what the
        # audience should take from the plot (signaling), not a bullet list.
        sx = pic.left + pic.width + Inches(0.5)
        sw = left + width - sx
        y = top + height * 0.15
        for reading in side:
            step(slide)
            tb = label_box(slide, sx, y, sw, str(reading), BODY_PT, MAIN, True)
            tb.name = "Reading"
            y += tb.height + Inches(0.35)
    px, py, pw, ph_ = pic.left, pic.top, pic.width, pic.height
    def at(fx, fy):
        return px + pw * float(fx), py + ph_ * float(fy)
    callouts = spec.get("callouts") or []
    if len(callouts) > 2:
        raise ValueError(f"{spec['title'][:40]!r}: {len(callouts)} callouts — at most 2 (one message per slide)")
    for c in callouts:
        step(slide)
        if "band" in c:
            x0, x1 = at(c["band"][0], 0)[0], at(c["band"][1], 0)[0]
            # "band": [x0, x1] or [x0, x1, y0, y1] — keep it to the plot area
            y0 = at(0, c["band"][2])[1] if len(c["band"]) == 4 else py
            y1 = at(0, c["band"][3])[1] if len(c["band"]) == 4 else py + ph_
            band = box(slide, MSO_SHAPE.RECTANGLE, int(x0), int(y0), int(x1 - x0), int(y1 - y0), MAIN)
            set_alpha(band, 14)
            band.name = "Callout band"
            if c.get("text"):
                # Above the band, but never up into the headline: inside its top if no room.
                ly = max(y0 - Pt(LABEL_PT * 1.25 + 8), CONTENT_TOP - Inches(0.05))
                label_box(slide, x0, ly, max(int(x1 - x0), Inches(2.2)), c["text"], LABEL_PT, MAIN)
        elif "box" in c:
            (x0, y0), (x1, y1) = at(c["box"][0], c["box"][1]), at(c["box"][2], c["box"][3])
            frame = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, int(x0), int(y0), int(x1 - x0), int(y1 - y0))
            frame.fill.background(); frame.line.color.rgb = MAIN; frame.line.width = Pt(3)
            frame.name = "Callout box"
            st = frame._element.find('{http://schemas.openxmlformats.org/presentationml/2006/main}style')
            if st is not None:
                frame._element.remove(st)
            if c.get("text"):
                label_box(slide, x0, y1 + Inches(0.05), Inches(3.5), c["text"], LABEL_PT, MAIN)
        if "at" in c and "text" in c and "band" not in c and "box" not in c:
            lx, ly = at(*c["at"])
            # "at" may be outside the image (x > 1: in the space beside it) —
            # the clearest place for a label is where there is no data.
            room = W - MARGIN - lx
            label_box(slide, lx, ly, max(min(Inches(3.4), room), Inches(1.6)), c["text"], LABEL_PT, MAIN)
            if "point" in c:
                tx, ty = at(*c["point"])
                sx = lx if tx < lx else lx + Inches(3.4) if tx > lx + Inches(3.4) else lx + Inches(1.7)
                sy = ly + Inches(0.3)
                arrow_line(slide, sx, sy, tx, ty, MAIN).name = "Callout arrow"
    return slide


def kind_number(spec):
    """The result as one big number; with "bars": [("Oscillating", 18.6), …]
    the comparison it comes from is drawn beside it (the evidence)."""
    slide = content_slide(headline(spec["title"]))
    left, top, width, height = free_area()
    bars = spec.get("bars") or []
    text_w = width * (0.45 if bars else 1)
    pieces = [(str(spec["value"]), 96, MAIN, True)]
    if spec.get("label"):
        pieces.append((spec["label"], BODY_PT + 4, INK, False))
    if spec.get("detail"):
        pieces.append((spec["detail"], LABEL_PT, MUTED, False))
    # Stack by each piece's own height (a two-line label pushes the detail down).
    def tall(value, size):
        per_line = max(1, int((int(text_w) / 12700 - 14) / (size * 0.5)))
        return int(Pt(size * 1.25 * max(1, -(-len(value) // per_line)) + 8))
    block = sum(tall(v, sz) for v, sz, _, _ in pieces) + Inches(0.15) * (len(pieces) - 1)
    y = top + max((height - block) // 2, 0)
    for value, size, colour, bold in pieces:
        label_box(slide, left, y, text_w, value, size, colour, bold)
        y += tall(value, size) + Inches(0.15)
    if bars:
        step(slide)
        bx, bw = left + width * 0.5, width * 0.5
        top_val = max(abs(float(v)) for _, v in bars) or 1
        row = min(Inches(1.1), height / len(bars))
        y0 = top + (height - row * len(bars)) // 2
        name_w = Inches(2.4)
        for i, (name, v) in enumerate(bars):
            yy = y0 + row * i
            label_box(slide, bx, yy + row * 0.18, name_w, str(name), LABEL_PT, INK, False, PP_ALIGN.RIGHT)
            length = max(int((bw - name_w - Inches(1.6)) * abs(float(v)) / top_val), Inches(0.05))
            hot = i == 0 if spec.get("highlight") is None else str(name) == spec.get("highlight")
            box(slide, MSO_SHAPE.RECTANGLE, bx + name_w + Inches(0.2), yy + row * 0.2, length, int(row * 0.6),
                MAIN if hot else RGBColor(0xB8, 0xBE, 0xC6))
            label_box(slide, bx + name_w + Inches(0.3) + length, yy + row * 0.18, Inches(1.4), f"{v}",
                      LABEL_PT, MAIN if hot else MUTED, hot)
        if spec.get("unit"):
            label_box(slide, bx + name_w + Inches(0.2), y0 + row * len(bars), bw - name_w, spec["unit"], 14, MUTED, False).name = "Caption"
    return slide


def kind_question(spec):
    slide = content_slide(headline(spec.get("title") or "The question"))
    left, top, width, height = free_area()
    q = box(slide, MSO_SHAPE.RECTANGLE, left, top + height // 2 - Inches(1.2), width, Inches(2.4), TINT,
            spec["text"], max(BODY_PT + 6, 30), INK, True)
    q.text_frame.margin_left = q.text_frame.margin_right = Inches(0.5)
    style_text(q.text_frame, max(BODY_PT + 6, 30), INK, True, PP_ALIGN.LEFT)
    return slide


def kind_takehome(spec):
    points = spec["points"]
    need("takehome", points, 2, 3)
    slide = content_slide(headline(spec.get("title") or "Take-home"))
    left, top, width, height = free_area()
    row = min(Inches(1.55), int(height / len(points)))
    y0 = top + (height - row * len(points)) // 2
    d = min(L(0.9), row - Inches(0.25))
    for i, point in enumerate(points):
        y = y0 + row * i
        if i:  # the first shows from the start; the rest arrive one per click
            step(slide)
        box(slide, MSO_SHAPE.OVAL, left, y + (row - d) // 2, d, d, MAIN, str(i + 1), 26)
        t = label_box(slide, left + d + Inches(0.35), y, width - d - Inches(0.35), point, BODY_PT + 2, INK, False)
        t.height = row
        t.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    return slide


def kind_compare(spec):
    slide = content_slide(headline(spec["title"]))
    left, top, width, height = free_area()
    gap = Inches(0.5)
    col = (width - gap) // 2
    for n, side in enumerate((spec["left"], spec["right"])):
        if n:
            step(slide)
        x = left + n * (col + gap)
        head = box(slide, MSO_SHAPE.RECTANGLE, x, top, col, Inches(0.8), FILLS[n % len(FILLS)], side.get("heading", ""), LABEL_PT + 2)
        y = top + Inches(1.0)
        if side.get("image"):
            place_picture(slide, side["image"], x, y, col, height - Inches(1.0) - (Inches(1.0) if side.get("text") else 0),
                          side.get("alt") or side.get("heading") or spec["title"])
            if side.get("text"):
                label_box(slide, x, top + height - Inches(0.9), col, side["text"], LABEL_PT, INK, False)
        elif side.get("text"):
            label_box(slide, x, y, col, side["text"], BODY_PT, INK, False)
    return slide


def node_box(slide, node, x, y, w, h, hot):
    shape = box(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, MAIN if hot else TINT, node["text"],
                LABEL_PT, WHITE if hot else INK, True)
    if not hot:
        shape.line.color.rgb = MAIN
        shape.line.width = Pt(1.75)
    return shape


def kind_diagram(spec):
    slide = content_slide(headline(spec["title"]))
    left, top, width, height = free_area()
    nodes = {n["id"]: n for n in spec["nodes"]}
    cols = max(n["at"][0] for n in spec["nodes"]) + 1
    rows = max(n["at"][1] for n in spec["nodes"]) + 1
    cell_w, cell_h = width / cols, (height - Inches(0.3)) / rows
    w, h = min(Inches(3.4), cell_w * 0.72), min(Inches(1.3), cell_h * 0.6)
    pos = {}
    for nid, n in nodes.items():
        cx = left + cell_w * (n["at"][0] + 0.5)
        cy = top + cell_h * (n["at"][1] + 0.5)
        pos[nid] = (cx, cy)
        node_box(slide, n, int(cx - w / 2), int(cy - h / 2), int(w), int(h), nid == spec.get("highlight"))
    for e in spec.get("edges", []):
        (ax, ay), (bx, by) = pos[e["from"]], pos[e["to"]]
        dx, dy = bx - ax, by - ay
        # leave from and arrive at the facing sides of the two boxes
        if abs(dx) * h >= abs(dy) * w:
            sx, sy = ax + (w / 2 if dx > 0 else -w / 2), ay + dy * (w / 2) / max(abs(dx), 1)
            ex, ey = bx - (w / 2 if dx > 0 else -w / 2), by - dy * (w / 2) / max(abs(dx), 1)
        else:
            sx, sy = ax + dx * (h / 2) / max(abs(dy), 1), ay + (h / 2 if dy > 0 else -h / 2)
            ex, ey = bx - dx * (h / 2) / max(abs(dy), 1), by - (h / 2 if dy > 0 else -h / 2)
        arrow_line(slide, sx, sy, ex, ey, MUTED, 2.5)
        if e.get("text"):
            # Beside the arrow, not on it: off the line's left normal.
            mx, my = sx + (ex - sx) * 0.5, sy + (ey - sy) * 0.5
            length = max(((ex - sx) ** 2 + (ey - sy) ** 2) ** 0.5, 1)
            nx, ny = -(ey - sy) / length, (ex - sx) / length
            if ny > 0:  # prefer above / left of the line
                nx, ny = -nx, -ny
            off = Inches(0.42)
            lw = Inches(2.6)
            label_box(slide, mx + nx * off - lw / 2, my + ny * off - Pt((LABEL_PT - 2) * 0.7), lw, e["text"],
                      LABEL_PT - 2, MUTED, False, PP_ALIGN.CENTER)
    return slide


def brace_scripts(tex):
    """k_ox → k_{ox}: TeX subscripts only the first letter without braces,
    which is never what a paper's notation means."""
    import re
    return re.sub(r"([_^])([A-Za-z0-9]{2,})", r"\1{\2}", tex)


def math_png(tex, size_pt):
    tex = brace_scripts(tex)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    matplotlib.rcParams["mathtext.fontset"] = "stix"
    fig = plt.figure(figsize=(0.01, 0.01))
    fig.text(0, 0, f"${tex}$", fontsize=size_pt, color="#" + str(INK))
    buf = io.BytesIO()
    fig.savefig(buf, dpi=300, transparent=True, bbox_inches="tight", pad_inches=0.04, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def kind_equation(spec):
    slide = content_slide(headline(spec["title"]))
    left, top, width, height = free_area()
    terms = spec.get("terms") or []
    eq_h = height * (0.45 if terms else 0.7)
    try:
        pic = place_picture(slide, math_png(spec["tex"], 40), left, top + Inches(0.1), width, eq_h, "Equation: " + spec["tex"])
    except Exception as e:  # noqa: BLE001 — TeX matplotlib cannot draw
        raise ValueError(f"equation {spec['tex']!r} could not be drawn ({e}); use matplotlib's TeX subset") from e
    y = pic.top + pic.height + Inches(0.4)
    row = min(Inches(0.75), (top + height - y) / max(len(terms), 1))
    for sym, meaning in terms:
        try:
            s_pic = slide.shapes.add_picture(math_png(sym, 24), left + Inches(0.6), int(y), height=int(row * 0.6))
            alt_text(s_pic, "Equation term: " + sym)
        except Exception:  # noqa: BLE001
            label_box(slide, left + Inches(0.6), y, Inches(2.5), sym, LABEL_PT, INK, True)
        label_box(slide, left + Inches(3.0), y, width - Inches(3.0), meaning, LABEL_PT, INK, False)
        y += row
    return slide


def kind_disclosure(spec):
    items = spec.get("items") or []
    if not items:
        raise ValueError("disclosure slide: give its items (funding, conflicts — \"No financial conflicts of interest\" "
                         "only if the user or the paper says so); never invent one")
    slide = content_slide(headline(spec.get("title") or "Disclosures"))
    left, top, width, height = free_area()
    y = top + Inches(0.2)
    for item in items:
        tb = label_box(slide, left, y, width, str(item), BODY_PT, INK, False)
        y += tb.height + Inches(0.25)
    return slide


def kind_acknowledgements(spec):
    slide = content_slide(headline(spec.get("title") or "Acknowledgements"))
    left, top, width, height = free_area()
    y = top + Inches(0.2)
    if spec.get("funding"):
        label_box(slide, left, y, width, "Funding: " + spec["funding"], BODY_PT, INK, False)
        y += Inches(0.9)
    for person in spec.get("people", []):
        label_box(slide, left, y, width, person, LABEL_PT, INK, False)
        y += Inches(0.55)
    for n, logo in enumerate(spec.get("logos", [])[:4]):
        pic = slide.shapes.add_picture(logo, int(left + n * Inches(2.6)), int(top + height - Inches(1.1)), height=Inches(0.9))
        alt_text(pic, Path(logo).stem.replace("_", " ") + " logo")
    return slide


def kind_references(spec):
    slide = content_slide(headline(spec.get("title") or "References"))
    left, top, width, height = free_area()
    keys = CITED + [k for k in REFERENCES if k not in CITED] if spec.get("all") else list(CITED)
    entries = [REFERENCES.get(k, k) for k in keys]
    if not entries:
        raise ValueError("references slide: no slide has a \"cite\" — cite on the slides first")
    tb = slide.shapes.add_textbox(left, top, width, height)
    tb.name = "References"
    tf = tb.text_frame
    tf.word_wrap = True
    size = 16 if len(entries) <= 6 else 14
    for i, entry in enumerate(entries):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.text = entry
        para.space_after = Pt(8)
        for r in para.runs:
            r.font.size, r.font.color.rgb = Pt(size), INK
    return slide


def kind_closing(spec):
    slide = content_slide(headline(spec.get("title") or "Questions?"))
    left, top, width, height = free_area()
    text_w = width - (Inches(3.2) if spec.get("link") else 0)
    y = top + Inches(0.4)
    for line in [spec.get("contact"), spec.get("link")]:
        if line:
            label_box(slide, left, y, text_w, line, BODY_PT, INK if line == spec.get("contact") else MAIN, False)
            y += Inches(0.8)
    if spec.get("link"):
        try:
            segno = ensure("segno")
            buf = io.BytesIO()
            segno.make(spec["link"], error="m").save(buf, kind="png", scale=12, border=2)
            buf.seek(0)
            q = slide.shapes.add_picture(buf, left + width - Inches(2.8), top + Inches(0.2), Inches(2.8), Inches(2.8))
            alt_text(q, "QR code: " + spec["link"])
        except Exception:  # noqa: BLE001 — no QR without segno; the link is on the slide
            pass
    return slide


def kind_chart(spec):
    slide = content_slide(headline(spec["title"]))
    add_chart(slide, spec.get("chart", "column"), spec["categories"], spec["series"], spec["title"])
    chart = next(sh for sh in slide.shapes if sh.has_chart).chart
    hot = spec.get("highlight")
    grey = RGBColor(0xB8, 0xBE, 0xC6)
    plot = chart.plots[0]
    kind = spec.get("chart", "column")
    if kind in ("line",):
        # Direct labels at each line's end instead of a legend (spatial contiguity).
        chart.has_legend = False
        for s_ in plot.series:
            if hot and s_.name != hot:
                s_.format.line.color.rgb = grey
            last = s_.points[len(spec["categories"]) - 1]
            last.data_label.has_text_frame = True
            last.data_label.text_frame.text = s_.name
            last.data_label.position = XL_LABEL_POSITION.RIGHT
            last.data_label.font.size = Pt(LABEL_PT - 2)
            last.data_label.font.bold = True
    elif hot and kind in ("column", "bar"):
        cats = [str(c) for c in spec["categories"]]
        for s_ in plot.series:
            for i, cat in enumerate(cats):
                if hot not in (cat, s_.name):
                    pt = s_.points[i]
                    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = grey
        # A point's own formatting needs its own invertIfNegative = 0, or
        # LibreOffice draws that bar inverted (white) and unsigned.
        from lxml import etree
        C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
        for dpt in plot._element.iter(f"{{{C}}}dPt"):
            if dpt.find(f"{{{C}}}invertIfNegative") is None:
                inv = etree.Element(f"{{{C}}}invertIfNegative"); inv.set("val", "0")
                dpt.find(f"{{{C}}}idx").addnext(inv)
    if spec.get("y_title"):
        chart.value_axis.has_title = True
        chart.value_axis.axis_title.text_frame.text = spec["y_title"]
        style_text(chart.value_axis.axis_title.text_frame, LABEL_PT - 2, INK)
    chart.font.size = Pt(LABEL_PT - 2)
    return slide


RESEARCH_KINDS = {"evidence": kind_evidence, "number": kind_number, "question": kind_question,
                  "takehome": kind_takehome, "compare": kind_compare, "diagram": kind_diagram,
                  "equation": kind_equation, "acknowledgements": kind_acknowledgements, "disclosure": kind_disclosure,
                  "references": kind_references, "closing": kind_closing}
# Tuple kinds given as dicts → their tuple form.
TUPLE_FIELDS = {"bullets": ("title", "points"), "image": ("title", "image"), "figure": ("title", "image", "points"),
                "table": ("title", "headers", "rows"), "section": ("title",), "steps": ("title", "items"),
                "icons": ("title", "items"), "cards": ("title", "items"), "stats": ("title", "items")}


def add_cite(slide, cite):
    if not cite:
        return
    for c in ([cite] if isinstance(cite, str) else cite):
        if c not in CITED:
            CITED.append(c)
    text = "; ".join([cite] if isinstance(cite, str) else cite)
    tb = label_box(slide, MARGIN, H - Inches(0.66), W - 2 * MARGIN - Inches(1.2), text, SMALL_PT, MUTED, False)
    tb.name = "Citation"


section_no = 0
STEP_MARKS = None   # while a "build" slide is made: where each step's shapes begin


def step(slide):
    """The shapes added from here on appear on the next click."""
    if STEP_MARKS is not None:
        STEP_MARKS.append(len(slide.shapes))


def make_slide(raw):
    """Build one slide from its spec (a dict or a tuple)."""
    global section_no
    if isinstance(raw, dict):
        kind = raw.get("kind")
        if kind == "backup":
            BACKUP["on"] = True
            BACKUP.setdefault("first", len(prs.slides))
            raw = {"kind": "section", "title": raw.get("title", "Backup slides"), "backup": True}
            kind = "section"
        if kind == "chart" and "categories" in raw:
            slide = kind_chart(raw)
            add_notes(slide, raw.get("notes", "")); add_cite(slide, raw.get("cite")); return
        if kind in RESEARCH_KINDS:
            slide = RESEARCH_KINDS[kind](raw)
            add_notes(slide, raw.get("notes", "")); add_cite(slide, raw.get("cite")); return
        if kind not in TUPLE_FIELDS:
            raise ValueError(f"Unknown slide kind: {kind!r}")
        spec = (kind, *[raw.get(f) for f in TUPLE_FIELDS[kind]], raw.get("notes", ""))
        cite = raw.get("cite")
        if raw.get("backup"):
            spec = ("section", spec[1], spec[2], "backup")
    else:
        spec, cite = raw, None
    kind = spec[0]
    _before = len(prs.slides)
    if kind == "bullets":
        slide = content_slide(spec[1], layout=1)  # Title and Content
        body = next((ph for ph in slide.placeholders if ph.placeholder_format.idx != 0 and ph.has_text_frame), None)
        if body is None:  # a template with no title-and-content layout
            body = slide.shapes.add_textbox(X0, Y(1.8), XW, L(5.1))
            body.text_frame.word_wrap = True
        tf = body.text_frame
        tf.text = str(spec[2][0]) if spec[2] else ""
        for point in spec[2][1:]:
            tf.add_paragraph().text = str(point)
        if not TEMPLATE:  # a template's bullets keep its own place, size and colour
            body.left, body.top, body.width, body.height = MARGIN, Inches(1.8), W - 2 * MARGIN, Inches(5.1)
            style_text(tf, max(BODY_PT, 24), INK)
        add_notes(slide, spec[3])
    elif kind == "image":
        slide = content_slide(spec[1])
        place_picture(slide, spec[2], X0, Y(1.8), XW, L(5.2), spec[1])
        add_notes(slide, spec[3])
    elif kind == "figure":
        need(kind, spec[3], 1, 4)
        slide = content_slide(spec[1])
        fig_w = int(XW * 0.58)
        place_picture(slide, spec[2], X0, Y(1.8), fig_w, L(5.1), spec[1])
        left = X0 + fig_w + Inches(0.5)
        tb = slide.shapes.add_textbox(left, Y(2.0), X0 + XW - left, L(4.8))
        tf = tb.text_frame
        tf.word_wrap = True
        for i, point in enumerate(spec[3]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = str(point)
            p.space_after = Pt(14)
        style_text(tf, BODY_PT, INK)
        add_notes(slide, spec[4])
    elif kind == "chart":
        slide = content_slide(spec[1])
        add_chart(slide, spec[2], spec[3], spec[4], spec[1])
        add_notes(slide, spec[5] if len(spec) > 5 else "")
    elif kind == "table":
        slide = content_slide(spec[1])
        headers, rows = spec[2], spec[3]
        shape = slide.shapes.add_table(len(rows) + 1, len(headers), X0, Y(1.8),
                                       XW, L(0.5) * (len(rows) + 1))
        table = shape.table
        for j, h in enumerate(headers):
            cell = table.cell(0, j)
            cell.text = str(h)
            cell.fill.solid()
            cell.fill.fore_color.rgb = MAIN
            style_text(cell.text_frame, LABEL_PT, WHITE, True)
        for i, row in enumerate(rows, start=1):
            for j, value in enumerate(row):
                cell = table.cell(i, j)
                # An unknown value is an empty cell — never "0" or "N/A".
                cell.text = "" if value is None else str(value)
                cell.fill.solid()
                cell.fill.fore_color.rgb = TINT if i % 2 == 0 else WHITE
                style_text(cell.text_frame, 18 if len(rows) <= 7 else 16, INK)
        add_notes(slide, spec[4] if len(spec) > 4 else "")
    elif kind == "section":
        section_no += 1
        if TEMPLATE:
            slide = prs.slides.add_slide(pick_layout("section"))
            if slide.shapes.title is not None:
                slide.shapes.title.text = spec[1]
            add_notes(slide, spec[2] if len(spec) > 2 else "")
            return
        slide = prs.slides.add_slide(prs.slide_layouts[5])  # Title Only
        fill_background(slide, MAIN)
        if len(spec) > 3 and spec[3] == "backup":
            section_no -= 1  # the backup divider is not a numbered part
        else:
            text(slide, MARGIN, Inches(1.9), Inches(3), Inches(1.2), f"{section_no:02d}", 60, WHITE, True)
        t = slide.shapes.title
        t.left, t.top, t.width, t.height = MARGIN, Inches(3.2), W - 2 * MARGIN, Inches(1.6)
        t.text = spec[1]
        t.text_frame.vertical_anchor = MSO_ANCHOR.TOP
        style_text(t.text_frame, 40, WHITE, True, PP_ALIGN.LEFT)
        add_notes(slide, spec[2] if len(spec) > 2 else "")
    elif kind == "steps":
        need(kind, spec[2], 2, 5)
        slide = content_slide(spec[1])
        cols = columns(len(spec[2]), CONTENT_TOP + (CONTENT_H - L(2.8)) // 2, L(3.6))
        d = L(1.15)
        for n, ((left, top, width, height), item) in enumerate(zip(cols, spec[2]), start=1):
            if n > 1:
                step(slide)
                # The joining line, one segment per step, so a build grows it with
                # the steps; drawn before this circle, so it sits behind it.
                prev = cols[n - 2]
                x_from = prev[0] + prev[2] // 2 + d // 2  # from the earlier circle's edge
                box(slide, MSO_SHAPE.RECTANGLE, x_from, top + d // 2 - Inches(0.03),
                    left + width // 2 - x_from, Inches(0.06), TINT)
            head, line = item[0], item[1]
            if len(item) > 2 and item[2]:
                icon_in_circle(slide, item[2], left + (width - d) // 2, top, d, MAIN)
            else:
                box(slide, MSO_SHAPE.OVAL, left + (width - d) // 2, top, d, d, MAIN, f"{n:02d}", 26)
            text(slide, left, top + d + L(0.25), width, L(0.6), head, LABEL_PT + 2, INK, True, PP_ALIGN.CENTER)
            text(slide, left, top + d + L(0.95), width, L(2.2), line, LABEL_PT, MUTED, False, PP_ALIGN.CENTER)
        add_notes(slide, spec[3])
    elif kind == "icons":
        need(kind, spec[2], 2, 4)
        slide = content_slide(spec[1])
        n = len(spec[2])
        row_h = min(L(1.35), int(CONTENT_H / n))
        d = min(L(1.0), row_h - Inches(0.2))
        top0 = CONTENT_TOP + (CONTENT_H - row_h * n) // 2
        for i, (icon, head, line) in enumerate(spec[2]):
            if i:
                step(slide)
            top = top0 + row_h * i
            icon_in_circle(slide, icon, X0, top + (row_h - d) // 2, d, FILLS[i % len(FILLS)])
            left = X0 + d + Inches(0.4)
            text(slide, left, top + L(0.05), X0 + XW - left, L(0.5), head, LABEL_PT + 4, INK, True)
            text(slide, left, top + L(0.62), X0 + XW - left, row_h - L(0.6), line, LABEL_PT, MUTED)
        add_notes(slide, spec[3])
    elif kind == "cards":
        need(kind, spec[2], 2, 4)
        slide = content_slide(spec[1])
        for n, ((left, top, width, height), (head, line)) in enumerate(
                zip(columns(len(spec[2]), *card_band(spec[2])), spec[2])):
            if n:
                step(slide)
            box(slide, MSO_SHAPE.RECTANGLE, left, top, width, L(0.95), FILLS[n % len(FILLS)], head, LABEL_PT + 2)
            card = box(slide, MSO_SHAPE.RECTANGLE, left, top + L(0.95), width,
                       height - L(0.95), TINT, line, LABEL_PT, INK, False)
            card.text_frame.vertical_anchor = MSO_ANCHOR.TOP
            card.text_frame.margin_top = card.text_frame.margin_left = card.text_frame.margin_right = Inches(0.25)
            style_text(card.text_frame, LABEL_PT, INK, False, PP_ALIGN.LEFT)
        add_notes(slide, spec[3])
    elif kind == "stats":
        need(kind, spec[2], 2, 4)
        slide = content_slide(spec[1])
        d = L(2.3)
        for k, ((left, top, width, height), (value, label)) in enumerate(zip(
                columns(len(spec[2]), CONTENT_TOP + (CONTENT_H - L(3.4)) // 2, L(4.5)), spec[2])):
            if k:
                step(slide)
            box(slide, MSO_SHAPE.OVAL, left + (width - d) // 2, top, d, d, MAIN, str(value), 36)
            text(slide, left, top + d + L(0.3), width, L(1.5), label, LABEL_PT, INK, False, PP_ALIGN.CENTER)
        add_notes(slide, spec[3])
    else:
        raise ValueError(f"Unknown slide kind: {kind!r}")
    if cite and len(prs.slides) > _before:
        add_cite(prs.slides[len(prs.slides) - 1], cite)



# ── Builds: what appears on each click ───────────────────────────────────────
# A slide built with "build": true reveals its parts in steps — callouts after
# the figure, one take-home at a time, method steps in order — the way Beamer's
# \pause, Quarto's fragments and PowerPoint's click animations do (Mayer's
# segmenting principle). BUILD_MODE "click" writes PowerPoint's own appear-on-
# click animations (PowerPoint, Keynote; a PDF shows the finished slide);
# "slides" writes one slide per step under the same number (Beamer overlays),
# which survives a PDF export.
LOGICAL = [None]    # per slide: a shared key for step slides, else None (the title slide is first)


def add_click_builds(slide, groups, paragraphs=None):
    """PowerPoint "Appear" on click: one click per group of shapes; or, for a
    text placeholder, one click per paragraph (paragraphs = (shape, n))."""
    from lxml import etree
    P = "http://schemas.openxmlformats.org/presentationml/2006/main"
    def el(tag, parent=None, **attrs):
        e = etree.Element(f"{{{P}}}{tag}") if parent is None else etree.SubElement(parent, f"{{{P}}}{tag}")
        for k, v in attrs.items():
            e.set(k, str(v))
        return e
    ids = iter(range(1, 100000))
    timing = el("timing")
    root = el("cTn", el("par", el("tnLst", timing)), id=next(ids), dur="indefinite", restart="never", nodeType="tmRoot")
    seq = el("seq", el("childTnLst", root), concurrent="1", nextAc="seek")
    main = el("cTn", seq, id=next(ids), dur="indefinite", nodeType="mainSeq")
    clicks = el("childTnLst", main)
    targets = []
    if paragraphs:
        shape, n = paragraphs
        steps = [[(shape.shape_id, i)] for i in range(1, n)]  # the first paragraph shows from the start
    else:
        steps = [[(sh.shape_id, None) for sh in g] for g in groups]
    for step in steps:
        outer = el("cTn", el("par", clicks), id=next(ids), fill="hold")
        el("cond", el("stCondLst", outer), delay="indefinite")
        inner = el("cTn", el("par", el("childTnLst", outer)), id=next(ids), fill="hold")
        el("cond", el("stCondLst", inner), delay="0")
        effects = el("childTnLst", inner)
        for k, (spid, para) in enumerate(step):
            eff = el("cTn", el("par", effects), id=next(ids), presetID="1", presetClass="entr", presetSubtype="0",
                     fill="hold", grpId="0", nodeType="clickEffect" if k == 0 else "withEffect")
            el("cond", el("stCondLst", eff), delay="0")
            st = el("set", el("childTnLst", eff))
            bhvr = el("cBhvr", st)
            c = el("cTn", bhvr, id=next(ids), dur="1", fill="hold")
            el("cond", el("stCondLst", c), delay="0")
            tgt = el("spTgt", el("tgtEl", bhvr), spid=spid)
            if para is not None:
                el("pRg", el("txEl", tgt), st=para, end=para)
            el("attrName", el("attrNameLst", bhvr)).text = "style.visibility"
            el("strVal", el("to", st), val="visible")
            targets.append((spid, para is not None))
    for tag, evt in (("prevCondLst", "onPrev"), ("nextCondLst", "onNext")):
        el("sldTgt", el("tgtEl", el("cond", el(tag, seq), evt=evt, delay="0")))
    bld = el("bldLst", timing)
    for spid, para in dict(targets).items():
        el("bldP", bld, spid=spid, grpId="0", **({"build": "p"} if para else {"animBg": "1"}))
    # Schema order: cSld, clrMapOvr, transition?, timing, extLst?
    sld = slide._element
    ext = sld.find(f"{{{P}}}extLst")
    (ext.addprevious(timing) if ext is not None else sld.append(timing))


def groups_of(slide, marks):
    shapes = list(slide.shapes)
    bounds = list(marks) + [len(shapes)]
    return [shapes[bounds[i]:bounds[i + 1]] for i in range(len(marks)) if bounds[i + 1] > bounds[i]]


for raw in SLIDES:
    built = isinstance(raw, dict) and raw.get("build")
    first = len(prs.slides)
    STEP_MARKS = [] if built else None
    make_slide(raw)
    if not built or len(prs.slides) == first:
        LOGICAL.extend([None] * (len(prs.slides) - first))
        continue
    slide = prs.slides[len(prs.slides) - 1]
    bullets = raw.get("kind") == "bullets"
    if bullets:
        body = next((ph for ph in slide.placeholders if ph.placeholder_format.idx != 0 and ph.has_text_frame), None)
        n = len(body.text_frame.paragraphs) if body is not None else 0
        groups = []
    else:
        groups = groups_of(slide, STEP_MARKS)
        n = len(groups)
    steps = (n - 1) if bullets else n
    if BUILD_MODE == "slides" and steps > 0:
        # Beamer overlays: the slide again for each step, each showing one step
        # more; the complete slide (built first) moves to the end. Notes go on
        # the complete one.
        marks = []
        for _ in range(steps):
            STEP_MARKS = []
            make_slide({**raw, "notes": ""})
            marks.append(STEP_MARKS)
        versions = list(prs.slides)[first:]
        for k, s_ in enumerate(versions[1:]):
            if bullets:
                b = next(ph for ph in s_.placeholders if ph.placeholder_format.idx != 0 and ph.has_text_frame)
                for para in list(b.text_frame.paragraphs)[k + 1:]:
                    para._p.getparent().remove(para._p)
            else:
                for g in groups_of(s_, marks[k])[k:]:
                    for sh in g:
                        sh._element.getparent().remove(sh._element)
        ids = prs.slides._sldIdLst
        complete = ids[first]
        ids.remove(complete)
        ids.insert(first + steps, complete)
        LOGICAL.extend([("built", first)] * (steps + 1))
        continue
    if bullets and n > 1:
        add_click_builds(slide, [], paragraphs=(body, n))
    elif groups:
        add_click_builds(slide, groups)
    LOGICAL.append(None)

# Slide numbers (and the footer) on every slide but the title: the audience
# asks "can you go back to slide 7?". Backups are B1, B2 … Step slides
# (BUILD_MODE "slides") share their slide's number, as Beamer overlays do.
NUMBERS, count, prev = [], 0, object()
for i in range(len(prs.slides)):
    key = LOGICAL[i] if LOGICAL[i] is not None else ("one", i)
    if key != prev:
        count += 1
        prev = key
    NUMBERS.append(count)
divider = BACKUP.get("first")
base = NUMBERS[divider] if divider is not None else None
for i in range(len(NUMBERS)):
    if divider is not None and i >= divider:
        NUMBERS[i] = "" if i == divider else f"B{NUMBERS[i] - base}"
    else:
        NUMBERS[i] = str(NUMBERS[i])
for i, s_ in enumerate(prs.slides):
    if i == 0:
        continue
    label = NUMBERS[i]
    # A full-colour slide (title, section) has its own <p:bg> solid fill.
    # (Reading python-pptx's background.fill would ADD a background to every slide.)
    dark = not TEMPLATE and s_._element.find(
        ".//{http://schemas.openxmlformats.org/presentationml/2006/main}bg//{%s}solidFill" % A_NS) is not None
    foot = WHITE if dark else MUTED
    if label:
        tb = label_box(s_, W - MARGIN - Inches(1.1), H - Inches(0.62), Inches(1.1), label, 14, foot, False, PP_ALIGN.RIGHT)
        tb.name = "Slide number"
    if FOOTER and not any(sh.name == "Citation" for sh in s_.shapes):
        tb = label_box(s_, MARGIN, H - Inches(0.62), W / 2, FOOTER, 14, foot, False)
        tb.name = "Footer"

# ── The venue's rules and the talk's length ───────────────────────────────────
kinds = [(r.get("kind") if isinstance(r, dict) else r[0]) for r in SLIDES]
if VENUE_RULES:
    if "disclosure" in VENUE_RULES.get("required", []) and (not kinds or kinds[0] != "disclosure"):
        raise ValueError(f"{VENUE_RULES['name']}: {VENUE_RULES.get('required_note', 'a disclosure slide')} — put a "
                         "{\"kind\": \"disclosure\", …} first in SLIDES (with what the user or the paper states)")
    if any("disclosure" in f for f in VENUE_RULES.get("forbid", [])) and "disclosure" in kinds:
        raise ValueError(f"{VENUE_RULES['name']} shows its own disclosure slide: leave yours out")
    if VENUE_PROFILE == "asco" and any(isinstance(r, dict) and r.get("link") for r in SLIDES):
        print("NOTE: ASCO allows a QR code only with its mandatory disclaimer — add it, or drop the link.")
if TALK_MINUTES:
    main = [k for k in (kinds[:kinds.index("backup")] if "backup" in kinds else kinds)
            if k not in ("section", "references", "acknowledgements", "closing", "disclosure")]
    low, high = max(1, TALK_MINUTES // 2), TALK_MINUTES + 1
    verdict = "fits" if low <= len(main) <= high else ("too many — cut or move to backups" if len(main) > high
                                                        else "few — fine if each is rich, else add evidence")
    print(f"TALK LENGTH: {len(main)} main content slide(s) for {TALK_MINUTES} min "
          f"(about {low}–{high} fit; ~1 per minute at most): {verdict}.")

for s_ in prs.slides:
    drop_empty_placeholders(s_)
out = Path(OUT)
out.parent.mkdir(parents=True, exist_ok=True)
from pptx.opc.constants import CONTENT_TYPE as CT
prs.part._content_type = CT.PML_TEMPLATE_MAIN if out.suffix.lower() == ".potx" else CT.PML_PRESENTATION_MAIN
prs.save(out)
print(f"Wrote {out.resolve()} — {len(prs.slides)} slide(s)")
