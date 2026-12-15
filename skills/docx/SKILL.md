---
name: docx
description: "Use whenever a Word document (.docx, .dotx, or an old .doc/.rtf/.odt) is involved — reading, editing or making one ('export to Word', 'save as .docx', a Markdown draft into Word, a journal's Word template, filling in a Word form or template, a .docx that will not open), and for tracked changes and comments: redlining, suggesting edits the author can accept or reject, accepting or rejecting changes, replying to or resolving reviewers' comments. Not for a report, letter or summary the user did not ask to have as Word. Produces a real .docx on disk. Not for Google Docs."
license: Apache-2.0
allowed-tools: Read, Write, Edit, Grep, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  aliases: word-document
  # No file-types: a researcher asks for a Word copy while their Markdown draft
  # is open, which is exactly when a surface filter would hide this skill.
  version: '2.5'
  icon: file-text
  keywords: word, docx, .docx, word document, read docx, edit docx, export to word, save as word, microsoft word, convert to word, markdown to word, md to docx, docx to markdown, find and replace, track changes, tracked changes, redline, suggest edits, accept changes, reject changes, word comments, reviewer comments, word template, dotx, fill template, fill form, doc to docx, rtf, odt
---

# Word document (.docx)

Make a Word file when the user asks for Word (or .docx), gives you one to
change, wants tracked changes, or will send it somewhere that needs Word. A
report, a letter, a summary asked for without that is written in the project
as Markdown — the user can export it to Word any time (and you can, later).

A `.docx` is a zip of XML. `Read` cannot open one and `Write`/`Edit` cannot
make or change one: text written into a file named `.docx` — or `cp`, `mv`,
`echo … >` into one — is a file Word cannot open. Everything here runs through
the scripts in [`${CLAUDE_SKILL_DIR}/scripts/`](./scripts/) with `Bash`, exactly as written below
— `${CLAUDE_SKILL_DIR}` is this skill's folder, so the commands work from the
project folder.

| Task | How |
|---|---|
| **Read** a .docx | `python "${CLAUDE_SKILL_DIR}/scripts/read_office.py" FILE.docx` (add `--out notes.md` for a long one, then `Read` that) |
| **Create** from Markdown (most requests) | `python "${CLAUDE_SKILL_DIR}/scripts/word_convert.py" to-docx draft.md report.docx` |
| **Create** from data or a fixed layout | adapt `${CLAUDE_SKILL_DIR}/scripts/build_docx.py` |
| **Fill in** a template or form (`{{name}}`, content controls, .dotx) | `python "${CLAUDE_SKILL_DIR}/scripts/docx_fill.py" template.docx filled.docx --data values.json` |
| **Old format** (.doc, .rtf, .odt, .wpd) | `python "${CLAUDE_SKILL_DIR}/scripts/office_convert.py" old.doc` → a .docx beside it, then as below |
| **Rewrite** an existing one (sections, structure) | `to-md` → edit the `.md` → `to-docx` to a NEW file |
| **The Word file again** after more changes | edit the SAME `.md` → `to-docx` to the SAME file with `--replace` (see *Again*, below) |
| **Format only** — APA, a template, layout, "tidy it up" | `to-md` → change only layout in the `.md` → `to-docx … --format-only` (see *Format only*, below) |
| **Change words in place** (keep everything else exactly) | `office_unpack.py` → `Edit` the XML → `office_pack.py` |
| **Suggest edits as tracked changes** (redline) | `office_unpack.py` → `docx_redline.py` → `office_pack.py` |
| **Comment**, reply, list, resolve or delete comments | `office_unpack.py` → `docx_comment.py` → `office_pack.py` |
| **Accept or reject** tracked changes | `office_unpack.py` → `docx_accept_changes.py [--reject]` → `office_pack.py` |
| **Check** any result | `python "${CLAUDE_SKILL_DIR}/scripts/check_office.py" FILE.docx` |

## Read

`read_office.py` prints the document as Markdown: headings, lists, tables,
figures, comments and tracked changes. Its citations come out as citation links
with the reference list in the frontmatter, so you can say what each claim
cites. Summarize, quote and answer from this — never from the file name.

## Create

**From Markdown** — a draft, a summary `.md`, notes, what you just wrote:
1. If the content is only in the conversation, `Write` it to a `.md` first.
   Revisions you made in your replies are NOT in an existing `.md` until you
   `Edit` them in — a Word file made from it otherwise comes out unchanged.
   Citations go in Multilo's form (insert them with `citeInsert` while the `.md`
   is open) so they become live citations in Word.
2. `python "${CLAUDE_SKILL_DIR}/scripts/word_convert.py" to-docx draft.md report.docx`. Headings,
   lists, tables, images, citations (live Zotero/Mendeley fields) and the
   reference list become real Word structure, and so do:
   - **footnotes** — `text.[^1]` with `[^1]: The note.` becomes a Word footnote;
   - **captions** — a paragraph `Figure 2. …` right under an image, or
     `Table 1. …` right above a table, becomes a numbered Word caption, and
     "Figure 2" / "Table 1" in the text a cross-reference that follows it;
   - **page and type** from the frontmatter, pandoc's keys: `papersize: a4`,
     `linestretch: 2` (or `double`), `fontsize: 11pt`, `mainfont: Arial`,
     `margin: 2.5cm`, `align: left`, `orientation: landscape`, `toc: true`.
     Without them it is US Letter, Times New Roman 12pt, 1.5 spacing — so ask
     or use the user's style guide (APA: double-spaced; most of the world: A4);
   - **a template's look** — `--reference-doc journal.docx` (or `reference-doc:`
     in the frontmatter) takes a journal's, university's or the user's own
     Word template: its styles, page, headers and footers. Citations stay live.
   - **a page break** — a paragraph that is only `\newpage` (pandoc's and
     Quarto's form), e.g. before References or a new section;
   - **a reference list** — entries under a `References` heading get APA's
     0.5-inch hanging indent by themselves;
   - **APA tables** — `tablestyle: apa` in the frontmatter: rules above and
     below the header row and at the bottom, no vertical lines, no shading.
   - **APA 7 throughout** — `docstyle: apa` in the frontmatter: APA headings
     (level 1 centred bold; 2 flush-left bold; 3 bold italic; `####`/`#####`
     run into their paragraph), left-aligned double-spaced text with a 0.5-inch
     first-line indent, APA tables, and `Table 1. Title` / `Figure 1. Title`
     captions written as APA's bold label line and italic title line above the
     table or figure. Add `fontsize: 12pt` and `mainfont: Times New Roman` (or
     the font the user's guide names).
   - **long tables** — a table with long cells runs over as many pages as it
     needs, its header row repeating on each. Keep the body type (10 pt or
     more) and the user's margins: never shrink the font, the margins or the
     page to squeeze a table onto one page unless the user asked for one page.
     A wide table may go `orientation: landscape`.
   Layout is set HERE, in the `.md`, then converted again: never unpack the
   `.docx` and edit its XML for indents, page breaks or table borders, and
   never write a helper script for them.
   It will not replace an existing file unless you pass `--replace` (a file
   this conversation made, exported again — see *Again*) or `--overwrite`
   (the user's own file — only if they asked).

**From data or a fixed layout** — a results table from a CSV, a letter, a
one-off layout: adapt [`${CLAUDE_SKILL_DIR}/scripts/build_docx.py`](./scripts/build_docx.py) — fill its
`# === EDIT ===` block, `Write` it into the project, run it. Its `PAGE` sets
paper (A4 or Letter), orientation, margins, font, a header and "Page N of M";
its blocks include numbered lists, tables with column widths and a header row
that repeats on every page, figures and tables with numbered captions, a
contents list and page breaks. Its header comment lists what goes wrong with
python-docx — keep those fixes.

**From a template the user has** — a form, a letter template, a journal's
cover sheet, a .dotx: `python "${CLAUDE_SKILL_DIR}/scripts/docx_fill.py" template.docx --list`
shows what it asks for (`{{placeholders}}`, content controls); `Write` the
values to a JSON file and run `docx_fill.py template.docx filled.docx --data values.json`.
A table row of `{{items.name}}`-style placeholders repeats once per entry of
a list. It never invents a value: anything without one is listed and the
command fails — ask the user for those.

## Edit an existing .docx

Keep the original unless the user asked you to replace it: write a new file.

**Again — the user asks for the Word file after more changes** ("give me the
Word file", "export it again", "the updated version"):
1. Keep working in the SAME `.md` you made before. Never run `to-md` again
   over it: that throws away every edit made since.
2. `Edit` every revision from this conversation into that `.md` — sections
   you rewrote, added or cut, including ones that so far exist only in your
   replies.
3. `Grep` the `.md` for one sentence from each section you revised or added.
   Anything missing goes in now.
4. Export to the SAME file as last time with `--replace`
   (`to-docx paper.md paper-revised.docx --replace`): one file that changes,
   not `-2`, `-3`… — the copy the user has open updates by itself. Never
   `--replace` the user's original; the script refuses it.
5. Read what it printed: "changed from the previous file: …" is what to tell
   the user changed. **IDENTICAL TEXT** means the revisions are not in the
   `.md` — go back to step 2; never say the file is updated.

**Format only — the user asks to format, lay out or apply a style** ("APA
format this", "use this template", "fix the layout", "make it look
professional") and did not ask for the wording to change:
1. The words are the user's. Every sentence, the title, the headings and
   every picture stay exactly as they are — do not shorten, reword, merge or
   drop anything, and do not "fix" wording you were not asked about.
2. `to-md` the file, then change only layout: the `.md`'s frontmatter
   (`papersize`, `fontsize`, `linestretch`, `margin`, `toc` …), heading
   levels, or `--reference-doc` for a template's look. Change the `.md` with
   `Edit`, never `Write` it out again — rewriting the whole file is how
   sentences, the title and `![…](…)` picture lines get lost.
3. Export with `--format-only` (`to-docx paper.md paper-formatted.docx
   --format-only`). It compares the result with the user's original and
   fails on TEXT CHANGED (it names the paragraphs) or PICTURES DROPPED — put
   the user's text or pictures back with `Edit` and export again.
4. If a change of wording is genuinely needed (APA wants "et al." in a
   citation), say so and ask; never slip it in.

- **Rewrites, new sections, restructuring:**
  `python "${CLAUDE_SKILL_DIR}/scripts/word_convert.py" to-md paper.docx paper.md` → edit `paper.md`
  with `Edit` → `python "${CLAUDE_SKILL_DIR}/scripts/word_convert.py" to-docx paper.md paper-revised.docx`.
  To keep the original's exact page and paragraph styles, add
  `--reference-doc paper.docx` to the `to-docx` step. Footnotes, captions,
  the title, author and paper size come back as they went.
- **A few words, a number, a table cell — everything else untouched:**
  1. `python "${CLAUDE_SKILL_DIR}/scripts/office_unpack.py" paper.docx` — unpacks into
     `.multilo/office/paper_docx/` in the project and prints where things are.
     Runs Word split a phrase across are merged first, so visible text is
     findable.
  2. `Grep` for the phrase in that folder's `word/document.xml` (headers,
     footers and footnotes are their own files), `Read` around it, and change it
     with `Edit` — exact strings, in place. Never reformat or pretty-print the
     XML. Text is in `<w:t>`; text with leading or trailing spaces needs
     `xml:space="preserve"`.
  3. `python "${CLAUDE_SKILL_DIR}/scripts/office_pack.py" .multilo/office/paper_docx paper-edited.docx`
     — rebuilds it and runs the check, counting only problems your edit added.

  Headers and footers are `word/header1.xml`, `word/footer1.xml` … (which one
  a page uses is in the last `<w:sectPr>` of `document.xml`); footnotes are
  `word/footnotes.xml`. A contents list, page numbers, captions' numbers and
  cross-references are FIELDS (`<w:fldChar>` … `<w:instrText> TOC …`): never
  type over their shown text — Word recomputes it. To have Word refresh them
  on opening, `<w:updateFields w:val="true"/>` goes in `word/settings.xml`.
  If the document already has tracked changes, make your edits tracked too
  (`docx_redline.py`, below).

**Tracked changes** — use them when the user says *track*, *redline*, *suggest
edits*, *show me what you changed*, or is sending the file back to a co-author,
supervisor or editor; and whenever the document already has tracked changes
(a document under review stays under review). Never hand-write `<w:ins>`/`<w:del>`.
- `python "${CLAUDE_SKILL_DIR}/scripts/docx_redline.py" .multilo/office/paper_docx --find "exact old text" --replace "new text" --author "NAME"`
  — marks only the words that differ ("results show" → "results clearly
  show" is one insertion), keeps their formatting, and finds text across
  bold/italic/links, in footnotes, headers and footers too. `--replace ""`
  deletes. `--delete-paragraph "text in it"` deletes a whole paragraph;
  `--insert-paragraph "New text." --after "text in the paragraph before"`
  (or `--before`, `--style Heading2`) adds one.
- Several changes: write them to a JSON list and pass `--edits edits.json` —
  all are made or none (the script prints the format). Prefer one call with
  the whole review over many small ones.
- `--author`: the user's name when the changes are theirs; otherwise leave the
  default. `--track-on` turns Track Changes on, so their own next edits in
  Word are tracked too.
- `office_pack.py` then checks that every text change is a tracked change by
  that author. BROKEN means something changed without being tracked — undo it
  and make it with `docx_redline.py`.

**Comments** — on the unpacked folder, then `office_pack.py` as above.
Never hand-write comment XML: a comment lives in several linked parts.
- `python "${CLAUDE_SKILL_DIR}/scripts/docx_comment.py" .multilo/office/paper_docx --anchor "exact text it is about" --text "The comment." --author "NAME"`
  — anchors it to that text (the first place it appears; `--occurrence 2` for
  the next) and keeps Word's comment parts in step. It prints the comment's
  id; `--reply-to ID --text "…"` adds a reply in the same thread. Use the
  user's name as author when you know it.
- `--list` shows every comment with its id, author, thread and the text it is
  on — read it before replying, so the reply goes to the right thread.
  `--resolve ID` marks a thread resolved (Word's Resolve); `--delete ID`
  deletes a comment and its replies. Resolve or delete only when asked.
- `python "${CLAUDE_SKILL_DIR}/scripts/docx_accept_changes.py" .multilo/office/paper_docx`
  — Word's "Accept All Changes": insertions kept, deletions gone, formatting
  changes kept, deleted paragraphs gone without leaving empty lines. `--reject`
  is "Reject All Changes"; `--author NAME` does it for one reviewer only. Do it
  only when asked; read the changes first (`read_office.py` shows them) and
  say what was accepted or rejected.

## Check before you say it is done

- `python "${CLAUDE_SKILL_DIR}/scripts/check_office.py" report.docx` — a real Word file: structure,
  its XML against the official ECMA-376 schemas, and Word's own extension
  markup against Microsoft's [MS-DOCX] and [MS-ODRAWXML] schemas; then its
  headings, paragraphs and tables. If it reports schema problems, run it again
  with `--repair` (fixes in place what is safe to fix) — still BROKEN means
  make it again. For an edited file, `--original paper.docx` counts only what
  the edit broke. LEFTOVER PLACEHOLDER TEXT (lorem ipsum, XXX, `{{…}}`,
  [insert …], to-do markers) must be filled or removed before you say it is done.
  ACCESSIBILITY lists what Word's Accessibility Checker would: pictures with
  no alt text (`![What it shows](fig.png)` in Markdown gives them one), a long
  document with no headings, a skipped heading level, a table with no header
  row — fix each.
- `python "${CLAUDE_SKILL_DIR}/scripts/check_office.py" report.docx --render` — every page
  as an image, in a temp folder (nothing to clean up). **`Read` the images and look**: a table off the page, a missing
  figure, a heading in the wrong place. Fix and rebuild. If LibreOffice is not
  installed, say the layout was not visually checked. MAY NOT FIT (from the
  check itself) names tables and pictures wider than the page's text area.
- **A second look** at a document you made or laid out: start
  `Agent {subagent_type: "visual-review", description: "Look at the rendered
  pages", prompt: "<the image paths>, one line on what it is"}` and fix each
  defect it lists that you can see too. If it cannot start, look again yourself.
- The same check lists every author-date citation that sits AFTER its
  sentence's full stop ("...distracted. (Deng et al., 2026)") and groups side
  by side ("(A, 2020) (B, 2021)"). APA puts it inside: "...distracted (Deng et
  al., 2026)." with one group per sentence. Fix each one it lists.
- Asked to check a format (APA, a journal's style): the script checks only the
  above. Check the rest yourself (each in-text citation against the reference
  list, the entries' order and form, headings, spacing), and in your reply say
  what you checked and what you could not. Never call it "consistent" for a
  part you did not look at.

Then tell the user the real path and, in a few lines, the answers or findings the document holds (for a comparison table, the main differences) — not its layout or that it exists; the reply is what reliably reaches them.

## Never

- `Write` content into a `.docx`, or copy/rename a text file to `.docx`.
- Overwrite the user's original without being asked.
- Leave a broken `.docx` behind for the user to find.
- Invent content to fill a document. A table cell with no data stays empty.

## If Python is not set up

The first `python` command asks the user once to set it up. If they decline, a
`.docx` cannot be read or made here; for Markdown they can right-click the `.md`
in the file explorer and choose **Export to Word…**.
