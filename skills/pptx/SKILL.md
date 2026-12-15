---
name: pptx
description: "Use whenever a PowerPoint (.pptx) is involved — reading, editing or making one ('make a PowerPoint', 'turn this paper into a presentation', 'slides for my conference talk', 'a deck for my defense', 'lab meeting slides'). Builds research talks the evidence-based way (sentence headlines over figures, callouts, native charts, diagrams, equations, citations on slides) and produces a real .pptx on disk. Not for Google Slides: use the Google Slides connector."
license: Apache-2.0
allowed-tools: Read, Write, Edit, Grep, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  aliases: slides
  # No file-types: people ask for a deck while their paper is open.
  version: '3.3'
  icon: presentation
  keywords: slides, presentation, icons, animations, builds, beamer, venue, disclosure slide, research talk, conference talk, AGU, thesis defense, lab meeting, assertion evidence, powerpoint, pptx, .pptx, deck, read pptx, edit pptx, speaker notes, talk, lecture, lab meeting, defense, conference talk, keynote, export to powerpoint
---

# Slides (.pptx)

A `.pptx` is a zip of XML: `Read` cannot open one and `Write`/`Edit` cannot make
or change one. Text written into a file named `.pptx` is a file PowerPoint
cannot open. Work through the scripts in [`${CLAUDE_SKILL_DIR}/scripts/`](./scripts/) with `Bash`,
exactly as written below — `${CLAUDE_SKILL_DIR}` is this skill's folder, so the
commands work from the project folder. `python-pptx` comes with Multilo's
Python.

| Task | How |
|---|---|
| **Read** a deck | `python "${CLAUDE_SKILL_DIR}/scripts/read_office.py" FILE.pptx` — each slide's text, tables and speaker notes |
| **Create** one | adapt `${CLAUDE_SKILL_DIR}/scripts/build_pptx.py` |
| A paper's **figures** as images | `python "${CLAUDE_SKILL_DIR}/scripts/paper_figures.py" --pdf paper.pdf [--id DOI_OR_ARXIV]` |
| **Edit** one in place | `office_unpack.py` → `Edit` the slide XML → `office_pack.py` |
| **Add** a slide (a copy, or from a layout) | `office_unpack.py` → `pptx_add_slide.py` → `office_pack.py` |
| **Look** at the whole deck | `python "${CLAUDE_SKILL_DIR}/scripts/pptx_thumbnail.py" FILE.pptx`, then `Read` the image |
| **Check** any result | `python "${CLAUDE_SKILL_DIR}/scripts/check_office.py" FILE.pptx` (`--render` to look) |

## Read

`read_office.py` prints every slide in show order under
`<!-- Slide number: N -->`, with the file that holds it, its title, text,
tables, charts and notes. Summarize and quote from that — never from the file
name.

## Create

A research talk is not a paper on slides. Researchers watching a talk follow
the speaker; the slides carry the claim and its evidence. This is how the best
research talks are built — assertion–evidence (Alley: sentence headlines alone
raised recall from 69 % to 79 %; whole AE talks gave better comprehension and
fewer misconceptions) and Mayer's multimedia principles — and how this skill
builds them.

1. **Plan the talk before any slide.** From the real source only — the paper,
   a file (`Read` it, `read_office.py` for Office), or the conversation.
   - **The paper, and its figures.** A deck about a paper shows that paper's
     figures. Use the open file or the project's copy first. Only a title, DOI or
     topic given → find it on the web (the `find-papers` skill: `fetch`, then
     `download` for the open-access PDF); paywalled with no open copy → ask
     the user for the PDF rather than build without it. Then
     `python "${CLAUDE_SKILL_DIR}/scripts/paper_figures.py" --pdf paper.pdf [--id DOI_OR_ARXIV]`
     — the authors' own images from arXiv when the paper is there, otherwise
     each figure cut from the PDF, with its number and caption, into
     `figures/<paper>/` (`figures.json`). Pick figures by caption, never a
     guessed number; `Read` each one you use (a crop can miss a label). A
     figure it could NOT cut out is named: render that page and look. The
     library's figure index (`figures` skill, `list --json`) has the same for
     papers already in the library. Show the paper's own figure — its method
     overview and its main results — rather than redrawing it as a `diagram`;
     redraw only a figure that has no usable image.
   - **Venue:** for a named meeting run
     `python "${CLAUDE_SKILL_DIR}/scripts/venue_guide.py" agu` (also `acs`,
     `ieee`, `aps`, `sfn`, `asco`, `egu`, `chi`; no argument lists them). It
     gives the slot, the smallest text, required and forbidden slides (SfN's
     disclosure slide comes first; ASCO shows its own, so never add one), file
     rules and the official template. Set `VENUE_PROFILE = "agu"` in the copy:
     the builder applies the minimum size, refuses a deck that breaks the
     venue's slide rules, and reports the slide count against the minutes.
     Tell the user the rules change yearly and their acceptance email wins.
     **Never put a society's logo on a slide**; if they want the official look,
     they download the venue's template and you build in it (`TEMPLATE =`).
     Unknown venue: ask the slot length and any required slides.
   - **Template:** an attached `.potx`/`.pptx` to build in wins. Otherwise
     look in the project (`Glob` `**/*.potx` and `**/*template*.pptx`, not
     `.multilo/`): exactly one → build in it and say so in one line ("Built in
     *lab-template.potx* — say if you want a fresh design"); several → ask
     which, in the same message as your other questions. A finished deck is
     never a template unless the user says so. None found → design one, and
     only if you are asking something anyway, add one line: "If you have a
     template, drop it in; otherwise I'll design one." Never ask just for
     this. They named a template you cannot find ("our lab template") → ask
     for the file; do not imitate its look from the name. A Google Slides
     link cannot be read: ask for File → Download → .pptx.
   - **Length:** ask (or take from the request or the venue) the minutes
     (`TALK_MINUTES`). About one slide per minute (0.5–1); a 12-minute talk is
     ~10–12 main slides plus backups. A lab meeting needs a "questions for the group"
     slide; a defense lists contributions early and has a publications slide.
   - **Shape:** title (authors with affiliations, venue, date) → the problem
     and the gap (what is known, cited; what is not) → the question → the
     method as ONE schematic → 3–5 result slides, one finding each → the
     explanation or model AFTER the results it explains (the audience has just
     seen what needs explaining) → 2–3 take-home
     assertions → acknowledgements and funding (from the paper) → questions /
     contact → backups (detail you may be asked for).
   - Write the **headlines first, as sentences** — read in order they should
     tell the whole story. "Oscillation more than doubled iron release by day
     42", not "Results". At most two lines (≤ ~15 words).
2. **Adapt [`${CLAUDE_SKILL_DIR}/scripts/build_pptx.py`](./scripts/build_pptx.py)**: fill its
   `# === EDIT ===` block — `TITLE`, `AUTHORS`, `AFFILIATIONS`, `VENUE`,
   `DATE`, `FOOTER` (e.g. "Okafor · AGU 2026"), `MIN_PT` (the venue's minimum
   body size if it gives one — AGU 28, most 18–24), `REFERENCES` (full entries
   for the short `cite`s), and `SLIDES` as dicts (the block lists every kind).
   One message per slide; the body is **evidence, not bullets**:
   - a result with a figure → `evidence`: ONE panel as large as the slide
     allows (cut multi-panel figures into panels), and **one or two
     `callouts` on every result figure** — the headline says what to see, the
     callout shows where (signaling): they point at the finding — a shaded `band`
     (a time window, a treatment), an arrow from a short label to a `point`, a
     `box`. Callout positions are fractions of the image; get the plot area
     from `python "${CLAUDE_SKILL_DIR}/scripts/figure_frame.py" fig.png --x MIN MAX`
     so a band lands on the data. Labels go where there is no data, or beside
     the figure (`"at": [1.04, 0.1]`). A short `caption` and a `cite` for a
     figure that is not the speaker's own ("Adapted from Smith et al. 2021").
     A tall panel leaves the slide's right side empty: put its one or two key
     readings there, large (`"side": ["−1.32 ‰ oscillating", "−0.54 ‰ static"]`)
     — the numbers the audience should take from the plot.
   - **Re-plot for the room when you can.** A paper figure has 6–9 pt text on
     a slide. If the data or the plotting script is in the project, re-make
     the figure with `slide_plot.py` (`use_style()` — 18–22 pt text, thick
     lines, the slide's shape; `end_labels(ax, names)` — names at the line
     ends instead of a legend) and save it beside the original.
   - A `table` row label says which row it is: two variants of one method
     get what differs in the label ("LoRA (4.7M)", "LoRA (37.7M)"), from
     the source's own columns, even where the paper's table repeats the name.
   - numbers to compare → `chart` (native, editable): `highlight` the one that
     matters (the rest go grey), line names at the line ends, `y_title` with
     units. One headline number → `number` (`"value": "2.4×"`, its label, the
     statistic as `detail`, and `bars` with the values it comes from).
   - a model, mechanism, pipeline → `diagram` (boxes on a grid, labelled
     arrows, `highlight` the part the headline is about); an equation →
     `equation` (rendered from TeX, each term explained underneath — never a
     placeholder or a generic equation); the research question → `question`;
     two conditions side by side → `compare`; the method's stages → `steps`.
   - **Builds** (`"build": True` on a slide): its parts appear one click at a
     time — callouts after the figure, take-homes, method steps, cards, bars,
     bullets (the first shows at once). Use them where the talk tells a
     sequence and the speaker should control the pace (segmenting), not on
     every slide. `BUILD_MODE = "click"` writes PowerPoint animations
     (PowerPoint, Keynote); `"slides"` writes one page per step under one
     slide number, Beamer-style — choose it when the talk will be shown from a
     PDF (AGU, SfN and ASCO rooms accept PDFs; animations do not survive one).
   - A `disclosure` slide holds only what the user or the paper states
     (funding, "no financial conflicts of interest"); ask when it is not
     stated — never assume "none".
   - Text on a content slide: at most ~40 words besides the headline, no list
     over 3 items, nothing under 18 pt (body ≥ `MIN_PT`). If it needs more,
     it is two slides — or the speaker says it (`notes`).
   - **Cite on the slide**, at its foot (`"cite": "Raiswell & Canfield 2012"`)
     wherever a slide states someone else's finding, and end with a
     `references` slide listing them. **Never a number, citation or equation
     the source does not have.** Speaker `notes` carry what you say, with
     timing.
   - `takehome` (2–3 numbered assertions, not "Thank you"),
     `acknowledgements` (the paper's funding statement and named people),
     `closing` (contact; `link` to the paper becomes a QR code), then
     `{"kind": "backup"}` and the backup slides (numbered B1, B2 …).
   - **Charts are native**, colour-blind safe; **no decoration**: no clip art,
     no stock images, no stripes or bars under titles; icons
     (`ICONS = "${CLAUDE_SKILL_DIR}/scripts/icons/lucide.json"`, names from
     `slide_icons.py search WORD`) only where an icon says what its heading
     says. Slide numbers are added for you.
   `PALETTE` (`navy`, `warm`, `teal`) or the user's colours set the one main
   colour; a fill too light for white text is refused — darken it.
3. **`Write` it into the project, run it with `Bash`**, then check it — with
   the source: `check_office.py talk.pptx --source paper.md` — and look (below).
   Tell the user the real path, the slide count against their minutes, and
   anything you could not take from the source. Built without a template →
   end with one line: "Have a template (your lab's, company's or the
   venue's)? Drop the .pptx or .potx here and I'll rebuild this deck in it,
   same content." When they do, set `TEMPLATE =` in the same builder copy,
   run it again to a new file, and check and look as before. Do not
   re-plan or re-write the slides.

**In the user's own template** ("use our lab template", a `.potx`, a deck to
copy the look of): set `TEMPLATE = "lab-template.pptx"` in the builder copy.
The deck then takes that file's slide size, layouts, fonts, title style and
theme colours; its own sample slides are left out; cards, circles, charts and
tables go in the area the template's content layout leaves for content, in
the theme's colours (darkened where white text needs it). Everything else is
as above. Render it and look: a template with artwork in the content area, or
a dark background, may need a different slide kind. If the render's font
differs from the template's theme font (not installed here), say the preview
uses a substitute and PowerPoint will show the real font. Nothing from the
template's own sample slides (names, numbers, client text) may reach the deck.
To change an existing deck's slides in place, or to reuse one particular
template slide (a team photo grid, a timeline), edit it instead:
1. `python "${CLAUDE_SKILL_DIR}/scripts/pptx_thumbnail.py" template.pptx` and
   `read_office.py template.pptx` — see which slide fits each part.
2. `office_unpack.py template.pptx`, then do ALL the structure first —
   `pptx_add_slide.py --copy N` / `--layout NAME`, reorder and remove in
   `<p:sldIdLst>`, `pptx_clean.py` — and only then `Edit` the text.
3. Template slots are not your items: four team boxes for three people means
   deleting the fourth box's whole group, not just its text. One `<a:p>` per
   bullet; let bullets come from the layout, never a typed `•`.
4. `office_pack.py` to a new file, then the checks below with
   `--original template.pptx` (a template's own schema slips are not yours).

**Multilo's own slide format.** If the user has the Slides pack and wants to
edit and present the deck inside Multilo, write a `.slides.md` file instead:
Quarto-style Markdown where each `## Heading` starts a slide and
`::: {.notes}` … `:::` holds speaker notes. They export it to PowerPoint or PDF
from the Slides view. When unsure, build the `.pptx` — it opens everywhere.

## Edit an existing deck

Keep the original unless the user asked you to replace it: write a new file.
1. `python "${CLAUDE_SKILL_DIR}/scripts/office_unpack.py" talk.pptx` — unpacks into
   `.multilo/office/talk_pptx/` in the project and lists the slides in show
   order with the file each lives in (`ppt/slides/slideN.xml` — N is not the
   show order).
2. Change text with `Edit` in that slide file — exact strings, in place; text is
   in `<a:t>`. Never reformat or pretty-print the XML.
   - **Reorder** slides: reorder the `<p:sldId>` entries in
     `ppt/presentation.xml`'s `<p:sldIdLst>`.
   - **Remove** a slide: delete its `<p:sldId>` entry there, then run
     `python "${CLAUDE_SKILL_DIR}/scripts/pptx_clean.py" .multilo/office/talk_pptx` — it removes the
     slide file and the notes, images and charts nothing uses any more.
   - **Add** a slide: `python "${CLAUDE_SKILL_DIR}/scripts/pptx_add_slide.py" .multilo/office/talk_pptx --copy 3`
     (a copy of slide 3, with its own notes and charts) or `--layout "Title and Content"`
     (a new slide with that layout's empty placeholders); `--at N` sets its show
     position. It prints the new file — `Edit` its text there. Never copy a
     slide by hand in the XML: its relationships, notes and content types must
     all be added with it.
3. `python "${CLAUDE_SKILL_DIR}/scripts/office_pack.py" .multilo/office/talk_pptx talk-edited.pptx` —
   rebuilds it and runs the check, counting only problems your edit added.

## Check before you say it is done

- `python "${CLAUDE_SKILL_DIR}/scripts/check_office.py" talk.pptx` — a real presentation: structure,
  its XML against the official ECMA-376 schemas, and PowerPoint's own extension
  markup against Microsoft's [MS-PPTX] and [MS-ODRAWXML] schemas; then each
  slide's text. A slide with no text is named; fix it. LEFTOVER PLACEHOLDER
  TEXT (lorem ipsum, XXX, `{{…}}`, [insert …], a template's sample words)
  must be replaced or removed before you say it is done. MAY NOT FIT names
  text that is probably too long for its box, and shapes or tables off the
  slide: look at those slides first. TALK CHECKS name topic headlines,
  text-heavy slides, long lists, small text and missing slide numbers;
  `--source paper.md` lists every number on the slides the paper does not
  have (AI-made decks get numbers wrong more than anything else) — fix each
  or say why it is right. ACCESSIBILITY lists what PowerPoint's
  Accessibility Checker would: a picture or chart with no alt text, a slide
  with no title or the same title as another, text too faint for its fill,
  a table with no header row — fix each. Schema problems → run
  again with `--repair`; still BROKEN → rebuild. For an edited deck,
  `--original talk.pptx` counts only what the edit broke.
- `python "${CLAUDE_SKILL_DIR}/scripts/pptx_thumbnail.py" talk.pptx` — every slide, small and numbered,
  in one image: `Read` it to check the order and spot an empty or crowded slide.
- `python "${CLAUDE_SKILL_DIR}/scripts/check_office.py" talk.pptx --render` — every slide as
  an image, in a temp folder (nothing to clean up). **`Read` the images and look**: text running off a slide, an empty
  slide, a figure too small to read, text over a shape, light text on a light
  fill, things nearly touching or not lined up. The first render usually has a
  few — fix them, render again, and stop. Look at the images as a reader would,
  not as the person who wrote the script: you will see what you meant to make. If LibreOffice is not
  installed, say the layout was not visually checked.
- **Then, every time, a second look:** start
  `Agent {subagent_type: "visual-review", description: "Look at the rendered slides", prompt: "<the image paths>, one line on what the deck is"}`
  — even when your own look found
  nothing. It did not make the deck, so it sees what rendered, not what was
  meant; your own look is not a substitute. Fix each defect it lists that you
  can see too, render again, and stop after that round. Only if it cannot
  start, look again yourself and say so.

## Never

- `Write` content into a `.pptx`, or copy/rename a text file to `.pptx`.
- Overwrite the user's original without being asked.
- Leave a broken `.pptx` behind for the user to find.
