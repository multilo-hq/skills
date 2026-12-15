---
name: xlsx
description: "Use whenever an Excel file (.xlsx, .xlsm, .csv to turn into Excel) is involved — reading, analysing, editing, cleaning or creating one ('put this in a spreadsheet', 'export to Excel', 'fix the formulas', 'a budget sheet'). Produces a real .xlsx on disk. Not for Google Sheets: use the Google Sheets connector."
license: Apache-2.0
allowed-tools: Read, Write, Edit, Grep, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  aliases: spreadsheet
  # Deliberately no file-types: the surface filter would hide this skill
  # whenever a Markdown paper is open, which is exactly when a researcher asks
  # for a spreadsheet.
  version: '2.1'
  icon: table
  keywords: excel, xlsx, spreadsheet, workbook, worksheet, sheet, read excel, edit excel, export to excel, csv to excel, data table, formatted table, formulas, xlsx file
---

# Spreadsheet (.xlsx)

A `.xlsx` is a zip of XML: `Read` cannot open one and `Write`/`Edit` cannot make
or change one. Work through the scripts in [`${CLAUDE_SKILL_DIR}/scripts/`](./scripts/) and Python
(`openpyxl`, `pandas` — both come with Multilo's Python) with `Bash`. Run the
commands below exactly as written — `${CLAUDE_SKILL_DIR}` is this skill's
folder, so they work from the project folder.

| Task | How |
|---|---|
| **Read** a workbook | `python "${CLAUDE_SKILL_DIR}/scripts/read_office.py" FILE.xlsx` — every sheet, cells by A1 address (`--formulas`, `--sheet NAME`, `--max-rows N`) |
| **Analyse** the data | `pandas.read_excel(FILE, sheet_name=None)` in a script |
| **Create** one | adapt `${CLAUDE_SKILL_DIR}/scripts/build_workbook.py` |
| **Edit** one (values, formulas, sheets) | an `openpyxl` script — below |
| **Check** any result | `python "${CLAUDE_SKILL_DIR}/scripts/check_office.py" FILE.xlsx` (`--recalc` after formulas) |

## Read

`read_office.py` shows each sheet as a table with row numbers and column
letters, so you can name the exact cell. A formula shows its value; with
`--formulas` also the formula itself. "(not calculated)" means no program has
calculated it yet — run `check_office.py FILE --recalc`. Answer from the cells,
never from the file name.

## Create

1. **Know what goes in it.** Data in a file: read it (`read_office.py`, or
   `Read` for `.csv`/`.tsv`). In the conversation or the open document: use
   that. **Never invent rows to fill a sheet** — a fabricated cell is a
   fabricated finding.
2. **Adapt [`${CLAUDE_SKILL_DIR}/scripts/build_workbook.py`](./scripts/build_workbook.py)**: fill
   the `# === EDIT ===` block (output path, sheet name, header row, rows). One
   sheet unless the user asked for more. Its optional settings, each named by
   column header:
   - `FORMATS` — number formats (`"0.0"`, `"#,##0"`, `"0.0%"`, `"yyyy-mm-dd"`);
   - `TOTALS` — a totals row of real formulas (SUM, AVERAGE, MIN, MAX, COUNT);
   - `CHOICES` — a drop-down list, so people can only type allowed values;
   - `HIGHLIGHT` — a light red fill on cells meeting a rule (`("Cost", ">", 100)`,
     empty cells never match) or a colour scale (`("Score", "scale")`);
   - `INPUTS` + `NOTE` — set apart the columns a person fills in, and say
     under the table what to fill in and where numbers came from;
   - `CHARTS` — native Excel charts beside the table (column, bar, line, pie,
     scatter), drawn from the cells so they follow edits. Use one when the
     user wants to see the numbers, not as decoration.
3. **`Write` it into the project, run it with `Bash`.**

## Edit an existing workbook

Write a script with `openpyxl` (load → change → save as a NEW file unless the
user asked to replace theirs). It keeps the formatting, sheets and formulas you
do not touch. What trips people up:
- `load_workbook(f)` gives formulas with no values; `load_workbook(f,
  data_only=True)` gives the last calculated values with the formulas gone.
  To read both, load twice. Never save a workbook loaded with `data_only=True`
  — that throws its formulas away.
- Merged cells: write only the top-left cell of the range.
- `.xlsm`: `load_workbook(f, keep_vba=True)` and save as `.xlsm`, or its macros
  are gone.
- **Links to other files** (`='[1]Sheet'!B2` — `[1]` is another workbook, not a
  sheet): openpyxl drops their saved values, and nothing here can get them
  back (`--recalc` leaves those cells alone; Excel refreshes them only where
  the other file exists). Before saving over such a workbook, tell the user,
  or copy those cells' values in as values if they asked for a standalone copy.
- A sheet name with a space is quoted in a formula: `='Raw data'!B5`.
- Write only into the cells the user's file treats as inputs (a distinct font
  colour or fill usually marks them); leave its formulas alone.
- **Match the file's conventions** — its number formats, fonts, input-cell
  colours, column order. They override everything here.
- Charts, pivot tables and macros: openpyxl may drop what it does not
  understand. For those, change the XML instead: `python
  scripts/office_unpack.py book.xlsx` → `Grep`/`Edit` (text cells live in
  `xl/sharedStrings.xml`) → `python "${CLAUDE_SKILL_DIR}/scripts/office_pack.py" DIR book-edited.xlsx`.

## Formulas

A cell derived from others — a total, a mean, a ratio — is a formula
(`ws["B10"] = "=SUM(B2:B9)"`), so the sheet stays right when its inputs change;
that is what an Excel user expects. openpyxl stores formulas without values, so
after writing any: `python "${CLAUDE_SKILL_DIR}/scripts/check_office.py" book.xlsx --recalc` has
LibreOffice calculate them, then lists any cell holding an error (#DIV/0!,
#REF! …). Fix every error. Calculated is not the same as right: check a few
results by hand. If LibreOffice is not installed, say the formulas were not
calculated here (Excel calculates them when the file is opened).

- **Write two or three formulas, recalculate, and check they pull the right
  cells** before filling a whole grid: an off-by-one range calculates without
  error and is still wrong.
- **Functions that survive**: Excel 2007 ones (`SUMIFS`, `INDEX`/`MATCH`,
  `IFERROR`, `SUMPRODUCT`) as they are; `TEXTJOIN`, `CONCAT`, `IFS`, `SWITCH`,
  `MAXIFS`, `MINIFS` written with the `_xlfn.` prefix (`=_xlfn.TEXTJOIN(...)` —
  Excel shows it without). Never `XLOOKUP`, `XMATCH`, `FILTER`, `SORT`,
  `UNIQUE` or `SEQUENCE`: written by openpyxl they become `#NAME?` or fill only
  one cell — look up with `INDEX`/`MATCH`, and sort, filter or de-duplicate in
  Python before writing.
- Every assumption (a rate, a price, a growth figure) in its own labelled cell
  that formulas refer to (`=B5*(1+$B$2)`, never `=B5*1.05`), with where it came
  from beside it — the user, or a source you can name.
- Formulas the same across a row or column of periods; a lone hand-edited cell
  is the commonest silent error. Guard a denominator that can be zero.

## Check before you say it is done

`python "${CLAUDE_SKILL_DIR}/scripts/check_office.py" book.xlsx` — a real workbook: structure, its XML
against the official ECMA-376 schemas, and Excel's own extension markup against
Microsoft's [MS-XLSX] and [MS-ODRAWXML] schemas; error cells listed. Schema
problems → run again with `--repair`; still BROKEN → rebuild. For an edited
file, `--original book.xlsx` counts only what the edit broke. `--render`
draws the sheets as images (in a temp folder) to `Read` and look at; for a
workbook with charts, also start `Agent {subagent_type: "visual-review",
description: "Look at the rendered sheets", prompt: "<the image paths>, one
line on what it is"}` and fix what it finds.

FORMULA WARNINGS name formulas likely to break or to be wrong: a function a
script-written file cannot use, a missing `_xlfn.` prefix, a typed number
among matching formulas, one formula unlike its neighbours, an unquoted sheet
name with a space. Fix each real one; say why you kept any you left.

Then say the real path and what is in it (sheets, rows, columns). Write into
the project folder, not a temp directory.

## Quality bar
- A header row, frozen, and columns wide enough to read — the template does all
  three. A workbook the user has to resize before reading is not finished.
- Numbers stored as numbers, not text. Dates as dates.
- One sheet per idea. Do not stack unrelated tables into one grid.
- If a value is unknown, leave the cell empty. Never write `0`, `N/A` or a guess
  into a cell the data does not support.
- Percentages stored as fractions with a `0.0%` format (`0.15`, not `15`);
  money with its unit in the header (`Cost (USD)`); years as text, not
  `2,024`.
- A sheet you make for someone to fill in: a short note saying which cells to
  fill, and those cells set apart (a light fill). In a financial model, the
  usual convention unless the file has its own: blue text for typed-in inputs,
  black for formulas, green for links to another sheet.

## If Python is not set up
The first `python` command asks the user once to set it up (a one-time
download). If they decline, say plainly that an `.xlsx` cannot be read or made
here and offer a CSV instead — `Write` can produce that directly, and Excel
opens it.
