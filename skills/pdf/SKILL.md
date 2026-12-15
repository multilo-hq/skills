---
name: pdf
description: "Use when the user wants to make, change or take something out of a PDF: create or export one, merge, split, reorder, delete, rotate or crop pages, fill a form (fillable or flat), save its text, tables (CSV/Excel), images, or comments and highlights, set its title and author, add a watermark or stamp, add or remove a password or print/copy restrictions, compress or repair it, make a scanned PDF searchable (OCR). Produces real files. Just reading a PDF needs no skill (Read)."
license: Apache-2.0
allowed-tools: Read, Write, Edit, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*), Bash(soffice --headless *)
metadata:
  version: '1.3'
  icon: file-type
  keywords: pdf, .pdf, ocr, scanned pdf, searchable pdf, create pdf, export to pdf, save as pdf, merge pdf, combine pdf, split pdf, extract pages, delete pages, reorder pages, rotate pdf, crop pdf, compress pdf, reduce pdf size, repair pdf, fill form, pdf form, acroform, pdf tables, pdf to excel, pdf to csv, pdf text, pdf highlights, pdf comments, annotations, pdf metadata, letterhead, stamp, reportlab, pypdf
---

# PDF

Real PDFs come from a library. Everything here runs through the bundled
scripts with `Bash`, exactly as written below (`${CLAUDE_SKILL_DIR}` is this
skill's folder); their libraries (pypdf, pdfplumber, reportlab,
PyMuPDF, openpyxl) come with Multilo's Python, and each script installs one only if it is missing. Never overwrite the user's original — write a new file
(the scripts refuse to write over a file they read); if they asked to
replace it, check the new file first, then move it over the old one.

## Pick the task

- **Create a PDF from content or data** — a report, handout or table: adapt
  [`${CLAUDE_SKILL_DIR}/scripts/build_pdf.py`](./scripts/build_pdf.py) (reportlab), fill its
  `# === EDIT ===` block, `Write` it into the project and run it. It numbers the
  pages and sets the title and author. Sub- and superscripts are markup
  (`H<sub>2</sub>O`, `x<super>2</super>`), never Unicode ₂: the built-in font
  has no such characters and they print as black boxes. Accented letters,
  Greek and maths signs are fine; for Chinese, Cyrillic, Arabic and the like
  set `FONT_FILE` to a font that has them — the script names any character
  it cannot draw and stops rather than write boxes.
- **A PDF of a Markdown document** — a paper, report or notes the user wrote
  or you drafted: `python "${CLAUDE_SKILL_DIR}/scripts/md_to_pdf.py" paper.md paper.pdf`.
  It goes through Multilo's Word export, so citations are formatted and the
  reference list is built, and the frontmatter's `papersize`, `fontsize`,
  `linestretch`, `margin`, `docstyle: apa` and `--reference-doc STYLE.docx`
  apply. With LibreOffice it is Word's exact layout; without it the pages are
  laid out here (headings, tables, figures, footnotes, equations, page
  numbers — no Word template headers or footers). It never replaces a file
  unless you pass `--overwrite` because the user asked. Prefer this to
  `build_pdf.py` for any prose document.
- **A PDF of an existing Word file or deck** — convert that file instead of
  rebuilding it: `soffice --headless --convert-to pdf --outdir OUT FILE` when
  LibreOffice is installed. Without it, build the PDF from the content with
  `build_pdf.py`, and say the original's exact layout was not kept.
- **Pages: merge, split, extract, reorder, delete, rotate, crop** — [`${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py`](./scripts/pdf_tools.py):
  - `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" merge out.pdf a.pdf b.pdf:1-3,7`
    (after a colon, only those pages of that file; bookmarks are kept)
  - `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" split in.pdf parts/ --ranges 1-3,4-9` (or `--every 5`)
  - `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" extract in.pdf out.pdf --pages 3-5`
    — pages come out in the order given, so `--pages 3,1,2` reorders
  - `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" delete in.pdf out.pdf --pages 4,9-10`
  - `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" rotate in.pdf out.pdf --degrees 90 --pages 2`
  - `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" crop in.pdf out.pdf --margins 36,36,36,36`
    (points off the page as shown: top,right,bottom,left; or `--box x0,top,x1,bottom`
    read off `render`). Cropping hides, it does not delete: never crop to
    remove confidential content.
- **Fill a form**:
  1. `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" fields form.pdf` lists every field with its exact
     name (`parent.child` for nested ones), type, page and box — in the same
     numbers as `render`'s images — and the values it takes: a radio group's
     options, a list's choices.
  2. `render` the pages and match each box to the label beside it: field names
     like `Text12` do not say what they are for.
  3. `Write` a `values.json` mapping those exact names to values — only values
     the user gave you or that are in their documents. A checkbox takes `true`
     or `false`; a radio or list takes one of its listed values.
  4. `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" fill form.pdf filled.pdf values.json` — it checks
     every name and value first and writes nothing if one is wrong, redraws
     each field so every viewer shows it, and reads the values back.
  A signature field is the user's to sign: leave it empty and say so.
- **Fill a flat form** (`fields` finds none — a printed form, a scan):
  1. `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" structure form.pdf` prints each label,
     underline and checkbox with its position (points from the top-left of the page
     as shown — the same numbers as `render`, `fields` and `overlay`).
     Also `render` it and look, to know what each blank is for.
  2. `Write` a `fields.json`: `{"fields": [{"page": 1, "box": [x0, top, x1, bottom],
     "text": "Smith", "size": 10}]}` — each box the blank space after its label
     (from the label's right edge to the next label or the line's end, down to
     its underline); a checkbox's own box with `"text": "X"`.
  3. `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" overlay form.pdf filled.pdf fields.json` —
     refuses boxes that overlap, leave the page or are too small for the text.
  4. `render` the result and LOOK: each value inside its blank, none on a
     label. Move a box and run again until it is right.
  A scan has no text for `structure`: read positions off the rendered page
  (`render` prints how pixels turn into points), then zoom in on each blank
  with `render form.pdf --pages 1 --box x0,top,x1,bottom` — a sharp close-up
  of that area, with the sum that turns its pixels back into page points.
- **Watermark** — `pdf_tools.py watermark in.pdf out.pdf --text "DRAFT"` (a light
  diagonal word on every page, or `--pages`).
- **Letterhead, logo or stamp from another PDF** — `pdf_tools.py stamp in.pdf out.pdf
  letterhead.pdf [--pages 1] [--under]`: that file's page (`--stamp-page N`) is
  laid over each page, or under it with `--under` (a letterhead behind the
  text). Make the stamp file the same page size, with the mark where it goes.
- **Password and restrictions** — `pdf_tools.py encrypt in.pdf out.pdf --password PW` (AES-256);
  `--no-print`, `--no-copy`, `--no-modify` with an `--owner-password` (different,
  the one that lifts them) block those in viewers — with no `--password` it still
  opens for anyone. `pdf_tools.py decrypt in.pdf out.pdf --password PW` for an
  unprotected copy. Only passwords the user gave you, and say where the
  protected copy is. Restrictions stop honest viewers, not a determined person.
- **Title, author, subject, keywords** — `pdf_tools.py metadata in.pdf out.pdf --title "…"
  --author "…"` (what a viewer's properties and a library show); `info` reads them.
- **Smaller file** — `pdf_tools.py compress in.pdf out.pdf [--image-dpi 150]`: drops
  unused data and recompresses; `--image-dpi` also resamples pictures above that
  resolution (150 for screen, 300 for print). It prints the size before and
  after; render a page with a figure to check it is still sharp.
- **A file that will not open, or has missing pages** — `pdf_tools.py repair in.pdf out.pdf`
  rebuilds it into a clean copy and says whether anything was damaged.
- **A scan → searchable text (OCR)** — `pdf_tools.py ocr scan.pdf scan-searchable.pdf`
  adds an invisible text layer over each page that has none (the pages look
  the same; text can now be searched, selected, copied and `Read`). It uses
  Tesseract when the computer has it (`--lang deu`, `--lang fra+eng` …),
  otherwise a built-in engine for English and Chinese that downloads once
  (about 60 MB) — say so before the first run. `--pages` limits it; `--force`
  reads pages that already have text. OCR misreads: check names, numbers and
  formulas against the page image before quoting them. Just reading a scan
  needs no OCR — `Read` shows its pages as images.
- **Images out of a PDF** — `pdf_tools.py images in.pdf figures/ [--pages 2-4]`
  saves each embedded picture as its own file.
- **Tables out of a PDF** — `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" tables in.pdf --pages 2-4`
  prints them as Markdown; `--xlsx tables.xlsx` saves one sheet per table (plain
  numbers as numbers; codes such as 02139 or 3.10 stay text), `--csv folder/`
  one CSV each. Tables without ruled lines are found
  by text alignment, and it says so: render that page and check the columns.
- **Text out of a PDF, to a file** — `pdf_tools.py text in.pdf out.txt [--pages 3-9]`
  (`--layout` keeps columns where they sit on the page; or `--box x0,top,x1,bottom`,
  read off `render`, takes one area of each page, such as a column or a
  header). A page with no text is a scan: `ocr` it first.
- **Comments and highlights** — `pdf_tools.py annotations paper.pdf [notes.md]` lists
  each one with its page, author, date, the highlighted words and the comment.

## Check before you say it is done

- `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" info out.pdf` — confirms it opens, with its page
  count, page size, title and author.
- `python "${CLAUDE_SKILL_DIR}/scripts/pdf_tools.py" render out.pdf` — renders the pages to images, in a temp folder (the paths are printed).
  **`Read` the images and look**: filled values in their boxes, merged pages in
  the right order, nothing cut off, clipped or overlapping, no black boxes
  where characters should be, tables whole, page numbers right. Fix and redo
  if not. `--dpi 150` (or `--box`) for small print.
- For a PDF you made or filled: start `Agent {subagent_type: "visual-review",
  description: "Look at the rendered pages", prompt: "<the image paths>, one
  line on what it is"}` for a second look, and fix what it finds that you can
  see too.

Then tell the user the real path and what is in it.

## Never

- Invent content, or fill a field with a value nobody gave you.
- Modify the original file in place unless asked.
- Say a form is filled without rendering it and looking.
- Sign for the user, or crop or cover text to "remove" something confidential:
  it is still in the file.
