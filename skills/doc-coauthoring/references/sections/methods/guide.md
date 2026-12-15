<!-- Was the `methods` skill; now part of doc-coauthoring. -->
# Methods

This skill cites through `librarySearch`, `citeSuggest`, `citeVerify` and `citeInsert`, which load on demand: load them first with `ToolSearch` (`select:librarySearch,citeSuggest,citeVerify,citeInsert`).

The Methods section has one job: **reproducibility**. Write enough detail that a
competent independent researcher, with access to the data and materials, could
replicate the study, judge its rigor, and build on it. Every rule below serves
that goal.

## The one principle — require what authors chronically omit

The dominant, empirically documented failure is **under-reporting**: audits find
randomization reported in only 30–40% of animal papers, blinding in ~20%, and
sample-size justification in **under 10%**. Journal checklists alone don't fix
this. So don't trust defaults — **actively require and verify** the
reproducibility-critical elements. If one is missing, ask for it or mark it
`[need value: …]`; never quietly omit it.

## Match the design to its reporting guideline

Identify the study design and report **every Methods item its guideline names**:
- **CONSORT** — randomized trials · **STROBE** — observational (cohort /
  case-control / cross-sectional) · **PRISMA** — systematic reviews / meta-analyses
  · **SPIRIT** — trial protocols · **STARD** — diagnostic accuracy · **TRIPOD** —
  prediction models · **ARRIVE** — animal research · **CARE** — case reports.
- The **EQUATOR Network** library is the lookup (searchable by design & section).
  Confirm the required items in the venue's author guide (the `literature`
  skill's `journals` command finds a venue's home page).

## Structure

Organize as a purposeful sequence, not a flat list — the obligatory backbone is
**design → participants/materials/data → procedure → data analysis**:

- Use **descriptive subheadings** when long, and **mirror this structure in the
  Results** so each procedure ties back to a study aim.
- **Past tense** (the work is done). **Voice is field-dependent** — passive is
  common in lab/engineering writing, active "we" is fine in many fields; match the
  venue. Passive is not a universal rule; past tense is.

## What to report (the reproducibility checklist)

- **Sample size** per group and total, **and how it was determined** — the a priori
  power calculation (effect size, power 1−β, α). Never give an n without justifying it.
- **Randomization & blinding** — sequence generation, allocation concealment, type
  (blocking/stratification), and who was blinded. **Disclose even when none applied.**
- **Inclusion/exclusion & eligibility** criteria, and whether any outlier/exclusion
  rules were **set a priori** (undisclosed post-hoc exclusion breeds false positives).
- **Materials precisely** — reagents/equipment with manufacturer (+ location per
  ICMJE), cell-line authentication, antibody validation + lot, and **RRIDs** where
  available.
- **Software with exact version numbers**, plus the code/repository needed to
  reproduce any computational analysis. Version-pinning is not optional.
- **Outcomes** — prespecified primary and secondary, with how/when each was assessed.
- **The statistical analysis plan** — enough that a reader with the data could
  reproduce every result; report **all** analyses and distinguish **prespecified
  from exploratory** (selective reporting is p-hacking). See
  `references/sections/methods/statistics-and-analysis.md`.
- **Ethics** — IRB/ethics approval, informed consent, and (for trials) prospective
  **registration** with the number.
- **Data / code / materials availability** statement, deposited with a citable DOI.

## Rationale, brevity, and the Results boundary

- **Justify non-obvious choices** in a purpose-procedure form ("to control for X,
  we…"), but **don't over-explain standard procedures — cite them** instead.
- **Cite published methods** rather than re-describe — *unless* you modified them
  or they're novel, then describe in full. Citation is not a substitute for the
  detail a reader needs to reproduce.
- **Methods vs. Results boundary:** Methods contains only what was *planned /
  available when the protocol was written*. Anything **learned during the study**
  (including participant flow, response rates) belongs in **Results**. Methods says
  what you *did*; Results says what you *found*.
- **Don't pad** with irrelevant detail and **don't hide constraints or
  non-optimal decisions** — exhaustive on reproducibility-critical parameters,
  ruthlessly relevant otherwise.

## Integrity

Never fabricate a procedure, parameter, instrument, approval, or registration
number. Describe what was *actually* done; if a required detail isn't known, flag
it `[need value: …]` rather than inventing it.

## Cited writing

Never type a citation by hand. For every claim that needs one:
1. **Find the support.** `librarySearch {query}` returns passages from the
   user's library; `citeSuggest {claim}` returns candidate sources for one
   claim, the library first. For papers the user does not have, use the
   `find-papers` skill.
2. **Write the sentence** into the draft with `Edit`.
3. **Check it** when the claim is specific: `citeVerify {claim, passage}` says
   whether the passage really supports it.
4. **Insert the citation:** for a paper in the library, `citeInsert {source,
   claim, evidenceSnippet, anchor}` — `source` is its file name, or its entry in
   the project's reference list (`"refs.bib#key"`), and that record supplies
   title, authors, year and DOI (a paper without a
   record is refused: ask the user for the reference, never make one up). For
   an outside paper, `citeInsert {title, authors, year, doi, container, claim,
   evidenceSnippet, anchor}` from the record you found. `anchor` is the exact
   end of the sentence you just wrote; add `file_path` when that document is not
   the open one (a file you wrote with `Write`). Multilo formats it in the document's citation style
   and adds it to the reference list.

## Which reference file to read

| Focus | Read first |
|-------|-----------|
| Structure, order, subheadings, Methods↔Results, tense/voice | `references/sections/methods/structure-and-order.md` |
| The full required-elements checklist, item by item | `references/sections/methods/what-to-report.md` |
| Statistical analysis plan, prespecified vs exploratory, pipelines | `references/sections/methods/statistics-and-analysis.md` |
| Matching design to CONSORT/STROBE/etc.; discipline branching | `references/sections/methods/guidelines-and-disciplines.md` |
| Sources this doctrine is grounded in | `references/sections/methods/evidence-base.md` |

## When NOT to use this guide

- **Reporting the findings** (what happened, the data) → the results guide (`references/sections/results/guide.md`).
- The **Discussion**, or a stand-alone **abstract** → their own guides in `references/sections/`.
