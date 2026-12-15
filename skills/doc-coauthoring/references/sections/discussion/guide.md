<!-- Was the `discussion` skill; now part of doc-coauthoring. -->
# Discussion

This skill cites through `librarySearch`, `citeSuggest`, `citeVerify` and `citeInsert`, which load on demand: load them first with `ToolSearch` (`select:librarySearch,citeSuggest,citeVerify,citeInsert`).

The Discussion is an **argument about what the findings mean** — not a second
telling of the Results. It answers the research question, interprets the findings,
sets them against prior work, states what they imply, and admits what they can't
show. Two failures sink it: **restating results** (the single most common mistake)
and **overclaiming** (the most damaging one).

## The two rules that matter most

> **1. Interpret, don't restate.** Explain what the findings *mean* and *why* —
> data don't speak for themselves. Simply repeating the Results is tautologous.
>
> **2. Calibrate every claim to the evidence.** "Spin" — wording that makes
> results look more favorable than the data support — is the primary anti-pattern
> and concentrates right here. Never write "prove"; hedge uncertain claims
> (*suggests, may, is consistent with*); match causal language to the design.

## Shape: the inverse funnel

The Discussion mirrors the Introduction in reverse — **open narrow, widen out**:

1. **Open by answering the research question** — a concise statement of the
   principal findings, in the first paragraph. Not study design, not a background
   recap, not a detailed re-listing of results.
2. **Interpret** — say *why* the findings came out as they did; propose mechanisms;
   address the unexpected.
3. **Relate to prior work** — show how findings **agree with, extend, or
   contradict** existing research, and *explain discrepancies* rather than ignore
   them. Situate them in the *totality* of evidence, not your one study alone.
4. **Implications — the "so what"** — theoretical, practical, policy; kept
   **proportionate** to the study's scope, not inflated.
5. **Limitations**, then **future work** (see below).
6. **Close** with a one-line bottom-line synthesis of the contribution — no new
   results, no new interpretation.

A useful, concrete scaffold (BMJ, Docherty & Smith) — treat as a flexible
checklist, not a fixed order: principal findings → strengths & weaknesses of the
study → strengths & weaknesses vs. other studies → meaning (mechanisms &
implications) → unanswered questions & future research.

## Limitations and future work

- **Acknowledge limitations honestly** — doing so *strengthens* credibility, not
  weakens it. Don't be apologetic or self-flagellating, and don't bury real ones.
- Pair each limitation with **its implication** for the findings' validity /
  generalizability. Place them by field convention (early for context, or late).
- Keep **limitations distinct from future work**, then **turn limitations into
  concrete next steps** and end forward-looking.

## Claims, hedging, and spin (the heart of it)

- **Hedge to a balanced middle** — under-hedging overstates; over-hedging reads as
  no result. Hedging is a precision tool, not weak writing.
- **Non-significant ≠ equivalent, a "trend", or benefit.** Don't manufacture
  meaning the Results reported as null. Don't create discord between Results and
  Discussion.
- **Don't extrapolate** clinical/practice/policy recommendations beyond the study
  population and design from a single study without flagging the need for
  confirmation.
- **Speculation is allowed but must be labeled** — hedged "perhaps/may" ideas that
  seed future hypotheses, never dressed as established findings.
- Claim strength lives at the **sentence level** (word choice), so structure alone
  can't fix overclaiming — check it sentence by sentence.

## Focus, boundaries, integrity

- **Select the key results** that answer the question for in-depth discussion (and
  address important unexpected/contradictory ones) — don't march through every
  finding, don't sprawl, don't chase tangents or criticize other researchers.
- **Boundaries:** the **Results** reports (neutral); the **Discussion** interprets
  and argues (analytical, cites literature); the **Conclusion** briefly restates
  the take-away with nothing new.
- **Never fabricate.** Every interpretation rests on the study's *actual* results;
  every comparison cites a *real* retrieved source (see Cited writing below;
  outside literature through the `find-papers` skill) — not an invented one.
  Distinguish evidence from inference.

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
| Inverse funnel, BMJ scaffold, genre moves, paragraphing | `references/sections/discussion/structure-and-moves.md` |
| Interpreting (mechanisms), relating to prior work, implications | `references/sections/discussion/interpreting-and-relating.md` |
| Honest limitations → future-work directions | `references/sections/discussion/limitations-and-future.md` |
| Hedging, no-spin, non-significance, bounded speculation | `references/sections/discussion/claims-and-hedging.md` |
| Sources this doctrine is grounded in | `references/sections/discussion/evidence-base.md` |

## When NOT to use this guide

- **Reporting** the findings (numbers, figures, tables) → the results guide (`references/sections/results/guide.md`).
- The **Conclusion** (brief take-away, no new interpretation) or a stand-alone
  **abstract** → their own guides in `references/sections/`.
