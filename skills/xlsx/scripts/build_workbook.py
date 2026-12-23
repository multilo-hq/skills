# spreadsheet — Excel workbook template (write it with `Write`, run it with `Bash`).
#
# The agent edits the `# === EDIT ===` block, then runs `python build_workbook.py`.
# It writes a real .xlsx: header row frozen, columns sized to their content,
# numbers stored as numbers — and, when asked for, number formats, a totals
# row of FORMULAS, drop-down lists, highlighted cells, input cells set apart
# with a note, and native Excel charts (editable, drawn from the cells).
#
# openpyxl comes with Multilo's Python; the import below installs it only if it
# is missing (another environment, say).

import os
import subprocess
import sys
from pathlib import Path

try:
    import openpyxl
except ImportError:
    # `uv pip install` into the interpreter that is running this script. Falls
    # back to pip so this template also works under a plain system Python.
    # By full path: Windows would run a project's own uv.exe first.
    uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
               for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
    for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, "openpyxl"],
                [sys.executable, "-I", "-m", "pip", "install", "openpyxl"]):
        try:
            if subprocess.run(cmd, capture_output=True).returncode == 0:
                break
        except FileNotFoundError:
            continue
    import openpyxl

from openpyxl.chart import BarChart, LineChart, PieChart, Reference, ScatterChart, Series
from openpyxl.formatting.rule import ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

# Run in place, from the skill's own folder, this template writes nothing:
# its example output would be left in the user's project (a stray
# `workbook.xlsx` for the user to delete). Write an adapted copy, set OUT,
# and run that.
if (Path(__file__).resolve().parent.name == "scripts"
        and (Path(__file__).resolve().parent.parent / "SKILL.md").exists()):
    print(f"{Path(__file__).name} is the skill's template, so it wrote nothing. "
          "Write an adapted copy (set OUT to the file you want) and run the copy.")
    sys.exit(0)

# === EDIT ====================================================================
OUT = "workbook.xlsx"          # path to write, relative to the working directory
SHEET = "Data"                 # sheet name — say what it holds, not "Sheet1"

HEADERS = ["Sample", "Treatment", "Yield (g)", "Replicate"]

# Real rows only. Numbers as numbers (12.4, not "12.4") so Excel can total them;
# an unknown value is None (an empty cell), never 0 and never "N/A".
ROWS = [
    ["S-01", "control", 12.4, 1],
    ["S-02", "control", 11.9, 2],
    ["S-03", "treated", 15.2, 1],
    ["S-04", "treated", None, 2],
]

# Everything below is optional — leave a setting empty ({} / [] / "") to skip it.
# Columns are named by their header.
FORMATS = {"Yield (g)": "0.0"}        # Excel number formats: "0.00", "#,##0", "0.0%" (stored as 0.15), "yyyy-mm-dd"
TOTALS = {}                           # {"Yield (g)": "SUM"} — a totals row of formulas: SUM, AVERAGE, MIN, MAX, COUNT
CHOICES = {}                          # {"Treatment": ["control", "treated"]} — a drop-down list on that column
HIGHLIGHT = []                        # ("Yield (g)", "<", 12) — cells meeting the rule get a light red fill;
                                      # ("Yield (g)", "scale") — a white→blue colour scale
INPUTS = []                           # ["Yield (g)"] — columns a person fills in: light yellow fill
NOTE = ""                             # a line under the table: what to fill in, where numbers came from
CHARTS = []                           # ("column"|"bar"|"line"|"pie"|"scatter", "Chart title",
                                      #  "x column", ["y column", ...]) — native charts beside the table
# === END EDIT ================================================================
# Settings an adapted copy may leave out take their defaults.
FORMATS = globals().get("FORMATS", {})
TOTALS = globals().get("TOTALS", {})
CHOICES = globals().get("CHOICES", {})
HIGHLIGHT = globals().get("HIGHLIGHT", [])
INPUTS = globals().get("INPUTS", [])
NOTE = globals().get("NOTE", "")
CHARTS = globals().get("CHARTS", [])

wb = openpyxl.Workbook()
ws = wb.active
ws.title = SHEET

ws.append(HEADERS)
for row in ROWS:
    ws.append(row)

# Header: bold, frozen, so a long sheet stays readable while scrolling.
for cell in ws[1]:
    cell.font = Font(bold=True)
    cell.alignment = Alignment(vertical="center")
ws.freeze_panes = "A2"

# Column widths from the longest value in each column, capped so one long cell
# cannot push the rest off screen. A workbook the user must resize to read is
# not finished.
for i, _ in enumerate(HEADERS, start=1):
    longest = max(
        [len(str(ws.cell(row=r, column=i).value or "")) for r in range(1, ws.max_row + 1)],
        default=0,
    )
    ws.column_dimensions[get_column_letter(i)].width = min(max(longest + 2, 10), 40)

ws.auto_filter.ref = ws.dimensions
last = ws.max_row  # the last data row (totals and notes go below it)


def col(header):
    if header not in HEADERS:
        raise ValueError(f"no column {header!r} — the headers are {HEADERS}")
    return HEADERS.index(header) + 1


def span(header, first=2, end=None):
    letter = get_column_letter(col(header))
    return f"{letter}{first}:{letter}{end or last}"


for header, fmt in FORMATS.items():
    for r in range(2, last + 2):
        ws.cell(row=r, column=col(header)).number_format = fmt

if TOTALS:
    total_row = last + 1
    ws.cell(row=total_row, column=1, value="Total" if set(TOTALS.values()) == {"SUM"} else "Summary").font = Font(bold=True)
    for header, fn in TOTALS.items():
        if fn.upper() not in ("SUM", "AVERAGE", "MIN", "MAX", "COUNT"):
            raise ValueError(f"TOTALS {header!r}: {fn!r} — use SUM, AVERAGE, MIN, MAX or COUNT")
        c = ws.cell(row=total_row, column=col(header), value=f"={fn.upper()}({span(header)})")
        c.font = Font(bold=True)
        c.number_format = FORMATS.get(header, "General")

for header, options in CHOICES.items():
    listed = ",".join(str(o) for o in options)
    if len(listed) > 250:
        raise ValueError(f"CHOICES {header!r}: too long for an in-cell list — put the options on their own sheet")
    dv = DataValidation(type="list", formula1=f'"{listed}"', allow_blank=True,
                        showErrorMessage=True, errorTitle="Not in the list",
                        error=f"Pick one of: {', '.join(map(str, options))}")
    ws.add_data_validation(dv)
    dv.add(span(header, end=max(last, 2) + 500))  # room for rows added later

for rule in HIGHLIGHT:
    header = rule[0]
    if len(rule) == 2 and rule[1] == "scale":
        ws.conditional_formatting.add(span(header), ColorScaleRule(
            start_type="min", start_color="FFFFFF", end_type="max", end_color="5B9BD5"))
        continue
    ops = {"<": "<", "<=": "<=", ">": ">", ">=": ">=", "=": "=", "!=": "<>"}
    if len(rule) != 3 or rule[1] not in ops:
        raise ValueError(f"HIGHLIGHT {rule!r}: use (column, one of {list(ops)}, value) or (column, 'scale')")
    first = f"{get_column_letter(col(header))}2"
    value = rule[2] if isinstance(rule[2], (int, float)) else '"' + str(rule[2]).replace('"', '""') + '"'
    # An empty cell is not 0: only cells that hold a value are tested.
    test_ = (f"AND(ISNUMBER({first}),{first}{ops[rule[1]]}{value})" if isinstance(rule[2], (int, float))
             else f'AND({first}<>"",{first}{ops[rule[1]]}{value})')
    ws.conditional_formatting.add(span(header), FormulaRule(
        formula=[test_], fill=PatternFill("solid", start_color="F8CBAD"), font=Font(color="9C0006")))

for header in INPUTS:
    for r in range(2, last + 1):
        ws.cell(row=r, column=col(header)).fill = PatternFill("solid", start_color="FFF2CC")

if NOTE:
    note_row = last + (3 if TOTALS else 2)
    ws.cell(row=note_row, column=1, value=NOTE).font = Font(italic=True, color="595959")

# Okabe–Ito: readable with colour-blindness.
CHART_COLOURS = ["0072B2", "E69F00", "009E73", "D55E00", "CC79A7", "56B4E9", "F0E442", "000000"]
anchor_row = 2
for kind, title, x_header, y_headers in CHARTS:
    kinds = {"column": BarChart, "bar": BarChart, "line": LineChart, "pie": PieChart, "scatter": ScatterChart}
    if kind not in kinds:
        raise ValueError(f"chart {kind!r}: use one of {', '.join(kinds)}")
    if kind == "pie" and len(y_headers) != 1:
        raise ValueError("a pie chart takes exactly one y column")
    chart = kinds[kind]()
    chart.title = title
    chart.height, chart.width = 7.5, 15
    xs = Reference(ws, min_col=col(x_header), min_row=2, max_row=last)
    if kind == "scatter":
        chart.style = 13
        chart.scatterStyle = "lineMarker"  # required by the schema; openpyxl leaves it out
        for y in y_headers:
            ser = Series(Reference(ws, min_col=col(y), min_row=1, max_row=last), xs, title_from_data=True)
            ser.marker.symbol, ser.graphicalProperties.line.noFill = "circle", True
            chart.series.append(ser)
    else:
        for y in y_headers:
            chart.add_data(Reference(ws, min_col=col(y), min_row=1, max_row=last), titles_from_data=True)
        chart.set_categories(xs)
    if kind == "bar":
        chart.type = "bar"
    if kind in ("column", "bar", "line", "scatter"):
        chart.x_axis.title, chart.y_axis.title = x_header, y_headers[0] if len(y_headers) == 1 else None
        chart.x_axis.delete = chart.y_axis.delete = False  # newer Excel hides axes otherwise
        if len(y_headers) == 1:
            chart.legend = None
    for i, ser in enumerate(chart.series):
        colour = CHART_COLOURS[i % len(CHART_COLOURS)]
        if kind == "line":
            ser.graphicalProperties.line.solidFill = colour
            ser.smooth = False  # a curve between points would show values nobody measured
        elif kind == "scatter":  # points only: the series line stays off
            ser.marker.graphicalProperties.solidFill = colour
            ser.marker.graphicalProperties.line.solidFill = colour
        elif kind != "pie":
            ser.graphicalProperties.solidFill = colour
            ser.graphicalProperties.line.solidFill = colour
            ser.invertIfNegative = False  # left out, LibreOffice draws negative bars as positive
    if kind == "pie":
        from openpyxl.chart.series import DataPoint
        for i in range(last - 1):
            pt = DataPoint(idx=i)
            pt.graphicalProperties.solidFill = CHART_COLOURS[i % len(CHART_COLOURS)]
            chart.series[0].dPt.append(pt)
    ws.add_chart(chart, f"{get_column_letter(len(HEADERS) + 2)}{anchor_row}")
    anchor_row += 16

out = Path(OUT)
if out.parent and not out.parent.exists():
    out.parent.mkdir(parents=True, exist_ok=True)
wb.save(out)

if CHARTS:
    # Alt text for each chart (openpyxl has no setting for it): its title, the
    # way Excel's Accessibility Checker asks.
    import re
    import zipfile
    titles = iter(f"{kind} chart: {title}" for kind, title, _, _ in CHARTS)
    tmp = out.with_suffix(".tmp.xlsx")
    with zipfile.ZipFile(out) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if re.match(r"xl/drawings/drawing\d+\.xml$", item.filename):
                text_ = data.decode("utf-8")
                def add_descr(m):
                    title = next(titles, "")
                    if not title or "descr=" in m.group(1):
                        return m.group(0)
                    safe = title.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
                    return f'<{m.group(1)} descr="{safe}"{m.group(2)}>'
                data = re.sub(r"<((?:xdr:)?cNvPr\b[^>]*?)(/?)>", add_descr, text_).encode("utf-8")
            zout.writestr(item, data)
    tmp.replace(out)

extras = [f"{len(CHARTS)} chart(s)" if CHARTS else "", "totals row" if TOTALS else "",
          f"{len(CHOICES)} drop-down(s)" if CHOICES else "", f"{len(HIGHLIGHT)} highlight rule(s)" if HIGHLIGHT else ""]
print(f"wrote {out.resolve()} — sheet '{SHEET}', {last - 1} data row(s), {len(HEADERS)} column(s)"
      + "".join(f", {e}" for e in extras if e)
      + (". It has formulas: run check_office.py --recalc on it." if TOTALS else ""))
