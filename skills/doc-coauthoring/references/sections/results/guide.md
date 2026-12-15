<!-- Was the `results` skill; now part of doc-coauthoring. -->
# Results

This skill cites through `librarySearch`, `citeSuggest`, `citeVerify` and `citeInsert`, which load on demand: load them first with `ToolSearch` (`select:librarySearch,citeSuggest,citeVerify,citeInsert`).

The Results section reports **what was found** — clearly, selectively, and in
importance-first order — grounded in the project's **real data**. Two things make
it strong or weak: the discipline to *report, not interpret*, and the judgment to
show only the figures and tables that actually carry the argument.

## Data first — this section is not written from memory

Results describe real findings, so **work from the actual data**, not prose you
imagine:

- **Find the data.** It lives in the project — `Results/`, `data/`, `figures/`,
  or the root (`.csv`/`.xlsx`/`.json`, or existing figure images). `Read` text
  data and images; an `.xlsx` needs the `xlsx` skill (its
  `read_office.py`, or pandas). Compute summaries or charts from it (a Python
  script via `Write` + `Bash`).
- **Never state a number that isn't in the real data or a generated artifact.**
  No invented means, p-values, or trends. If a needed value is missing, say so —
  don't fabricate it.

## The one rule that matters most

> **Report, don't interpret.** State what the data show. Comparison to other
> studies, causal explanation, "as expected / surprisingly", and implications
> belong in the **Discussion**. This is a *functional* boundary — it still holds
> even in a combined "Results and Discussion" section (some fields require one);
> there you report first, then comment, per result.

## Organize by importance, not chronology

- **Lead with the main finding.** Do not narrate analyses in the order you ran
  them — chronological order is a classic mistake.
- **Mirror the paper's spine:** organize around the research questions/hypotheses
  from the Introduction, in the Methods' order; every reported test maps to a
  stated question.
- **Separate primary, secondary, and exploratory** results so readers can tell
  pre-planned tests from post-hoc discovery.
- A section arc: a one-line opening tying to the question → the findings
  (each: state the trend, support with data, note exceptions) → a brief summary.
- Each finding cycles: **present** the result → **point** to its figure/table →
  a *minimal* factual comment (not interpretation).

## Figures and tables — judicious, never a data dump

Most reporting sentences need **no** new artifact. Add one only when it genuinely
carries the argument. Choose **by function**:

- **Text** — a few numbers statable in a sentence or two. Default to this.
- **Table** — many *precise* numerical values that readers need exactly.
- **Figure** — a *trend, pattern, or relationship* that numbers convey poorly.

Rules:
- **Only include artifacts that explain the argument** — not one per variable, not
  exhaustive. Bulk data goes to supplements.
- **Never duplicate the same data** across text, table, and figure — each datum
  appears in exactly one place; a table and a figure must not show the same thing.
- **Point to artifacts; don't re-narrate them.** "Yield rose with temperature
  (Fig. 2)" — not a prose restatement of every cell.
- **Self-contained:** each has an informative caption a reader understands alone,
  with units and error bars defined. Reference every artifact in the text and
  number them in order of first mention.
- **Each pointer names what is there:** before finishing, check every
  "(Table N)" and "(Fig. N)" against that table's or figure's caption. A test
  whose numbers sit in no table gets no table pointer, or gets its own table.

## Statistical reporting (quantitative work)

- **Descriptives before inferentials:** n, means, SDs per group before tests.
- **Quantify with uncertainty:** report effect sizes with confidence intervals —
  not bare p-values.
- **Report the trio:** test statistic, degrees of freedom, and the **exact**
  p-value together (they cross-check each other). Exact p, not "NS" or "p=.000".
- **Numbers as the style prints them, not as software prints them:** in APA,
  two decimals, `p = .004` / `p < .001` (never `1.02e-07` or `p = .000`), no
  leading zero for values that can't exceed 1, and variables named in words.
- **Say which variance you mean** (SD vs SEM vs CI) — never leave it ambiguous.
- **Non-significant ≠ equivalent**, and statistically significant ≠ important.
- **Report negative and unexpected results** and all planned analyses — no
  cherry-picking small p-values. Check stats for internal consistency (a p that
  doesn't match its own statistic/df is an error, not a rounding choice).

## Style, integrity, and field fit

- **Past tense** for specific results ("yield increased"); present only for
  general truths and pointing to artifacts ("Table 1 shows…").
- **Objective and precise** — no vague hedging ("appeared to be greater").
- **Field fit:** report-only is the default (biomedical/IMRaD); soft/social
  sciences comment more within Results, and some fields require combined
  Results-and-Discussion — adapt. For a registered design, follow its EQUATOR
  guideline (CONSORT/STROBE/PRISMA) for mandatory items. Qualitative results
  organize thematically around the questions, evidenced with data excerpts.
- **Never fabricate** a number, and never report raw data dumps — present
  summarized, analyzed findings.

## Cited writing

Never type a citation by hand. For every claim that needs one:
1. **Find the support.** `librarySearch {query}` returns passages from the
   user's library; `citeSuggest {claim}` returns candidate sources for one
   claim, the library first. For papers the user does not have, use the
   `literature` skill.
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
| Organization, order, move structure | `references/sections/results/structure-and-order.md` |
| Text vs table vs figure, captions, referencing | `references/sections/results/figures-and-tables.md` |
| Stats reporting, p-values, effect sizes, errors | `references/sections/results/statistics-reporting.md` |
| Tense, tone, discipline & combined modes, EQUATOR, qualitative | `references/sections/results/style-and-variation.md` |
| Sources this doctrine is grounded in | `references/sections/results/evidence-base.md` |

## When NOT to use this guide

- **Interpreting** the findings (meaning, comparison, implications) → the
  discussion guide (`references/sections/discussion/guide.md`). Results reports; Discussion interprets.
- The **Methods**, or a stand-alone **abstract** → their own guides in `references/sections/`.
