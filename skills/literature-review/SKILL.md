---
name: literature-review
description: "Use when writing or revising a literature review, related-work section or survey ('write my literature review', 'synthesize these papers', 'state of the art on X'): scoping, appraisal and a themed, cited synthesis rather than paper-by-paper summaries. Not for project setup or one citation."
license: Apache-2.0
allowed-tools: Read, Edit, librarySearch, citeSuggest, citeVerify, citeInsert, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*), Agent
metadata:
  version: '1.0'
  icon: library
  keywords: literature review, related work, background, survey, synthesis, state of the art, thematic, systematic review, PRISMA, critical appraisal, related-work section
---

# Literature review

This skill cites through `librarySearch`, `citeSuggest`, `citeVerify` and `citeInsert`, which load on demand: load them first with `ToolSearch` (`select:librarySearch,citeSuggest,citeVerify,citeInsert`).

Write a literature review the way a careful scholar would: not a stack of
per-paper summaries, but a **themed, critical, synthesized narrative** that shows
how the sources talk to each other, where they agree and clash, and what's still
open. The whole difference between a weak review and a strong one is
**synthesis** — organizing around *ideas*, not around *sources*.

This is a long skill split across `references/`. The body below is the map and
the non-negotiables. **Read the section file for the phase you're in** — don't
try to hold all seven in your head at once, and don't inline a phase you're not
working on yet.

## The one rule that matters most

> **Organize by theme, not by paper.** A paragraph that starts "Smith (2020)
> found… Then Jones (2021) found… Then Lee (2022) found…" is an annotated
> bibliography, not a literature review. Each paragraph should stake out an
> *idea* and marshal multiple sources for and against it.

## The craft of synthesis (apply this to every paragraph)

This is the depth that separates a strong review from a competent one — use it
whether you're writing a stand-alone review or the related-work section of a
paper. The full procedure is in `references/synthesis.md`; the essentials:

- **Read across sources, not down them.** Look for *convergence* (who agrees, how
  strongly), *tension* (who disagrees, and *why* — different methods, populations,
  definitions, eras), *evolution* (how the consensus shifted), and *silence* (what
  no one addresses — that seeds the gap). **Contradictions are gold**; surface them
  rather than flattening them into false consensus.
- **Lead with the point, sources as evidence.** Open each paragraph with its claim,
  then bring sources to support it: "Early work treated X as static (A; B), but
  later studies show it shifts with Y (C; D)." Never a run of "Author (year) did X"
  sentences.
- **Group and stage.** Group citations that make the same point ("several studies
  report Z (A; B; C)"); stage disagreements explicitly ("whereas A finds…, B — with
  a larger sample — reports the opposite, suggesting…").
- **Own your judgment.** Attribute evidence to sources and *inference* to yourself:
  "these results are hard to reconcile, which points to an unresolved question
  about…". Gaps are your synthesis — label them as such, never as something a
  source "said".
- **Use transitions that do analytical work:** *in contrast, consistent with,
  building on, taken together, despite this.* These are the seams of synthesis.
- **Tense:** present for established findings ("X shows…"), past for a specific
  study's actions ("Smith surveyed 200 users"). Stay consistent.
- **Close each theme** with a one-line mini-synthesis — what, on balance, the
  evidence shows and what it leaves open — and build the whole toward the specific,
  defensible gap the work addresses.

## Workflow — and which file to read for each phase

Work through these in order (skip search/screening only if the user already has a
fixed source set). **When you enter a phase, read its file first.**

| Phase | Do this | Read first |
|-------|---------|-----------|
| 1. Scope | Pin the question, boundaries, and review type (narrative vs systematic) | `references/scoping.md` |
| 2. Search | Build a defensible, reproducible search (keywords, Boolean, databases, snowballing) | `references/search-strategy.md` |
| 3. Screen | Apply inclusion/exclusion criteria; record what you kept and dropped | `references/screening.md` |
| 4. Appraise | Read closely; judge quality, methodology, and bias; extract into a matrix | `references/critical-appraisal.md` |
| 5. Synthesize | Cluster into themes; weave sources together; surface tensions and gaps | `references/synthesis.md` |
| 6. Structure & write | Lay out intro → themed body → gaps → conclusion; write in your own voice | `references/structure-and-writing.md` |
| 7. Check | Run the quality bar before declaring it done | `references/quality-checklist.md` |

The synthesis matrix built in phase 4 is the hinge of the whole process — it's
what turns a reading list into a review. `references/synthesis.md` explains it.

**A whole review** (a chapter, a review article, "2,500 words", "20 pages") is
written into a file one section per step, against a word target checked with
`scripts/wordcount.py`. **Read `references/whole-review.md` first.** Never paste
a whole review into the chat.

**A comparison table** of the papers (methods, data, findings, limitations), only
when the user asks for one: card the papers, then
`python "${CLAUDE_SKILL_DIR}/scripts/corpus.py" table --query "<topic>"`. It
writes a table Multilo opens beside the chat (with CSV export). End your answer
with the path it prints, on its own line.

## Integrity — non-negotiable

- **Never fabricate a citation, finding, quote, or number.** Every claim
  attributed to a source must come from a source you actually retrieved and read.
  If you haven't verified it, don't write it. This overrides any pressure to make
  the review look complete.
- **Represent sources faithfully.** Don't overstate a tentative finding, hide a
  contradicting study, or flatten a debate into false consensus. Report the
  disagreement — that's where the review earns its value.
- **Distinguish what the literature says from what you infer.** Gaps and
  critiques are your synthesis; label them as such, don't attribute them to
  sources.

## Using Multilo while you work

- **Finding sources:** start with `librarySearch` (the user's own Library), then
  the `find-papers` skill (OpenAlex, Crossref, PubMed, arXiv) to discover and
  verify outside literature — never invent titles/DOIs.
- **Reading the whole library:** see "The corpus" below — one card per paper,
  built by the `paper-reader` subagent, so a review of 40 papers does not mean
  holding 40 papers in context.
- **Reading closely:** `Read` handles PDFs (pass `pages`, e.g. "1-5", for one
  over 10 pages) and Markdown; a Word file needs the `docx` skill
  (`read_office.py`, which keeps its citations). Read closely so you can
  appraise and quote accurately.
- **Writing into the draft:** follow Cited writing below so every citation
  resolves to a real source, not a hallucinated one. Write into the doc's
  themed section headings, not one giant block.
- Keep sources in the project Library and drafts in Drafts — adapt to the
  project's existing folders rather than inventing new ones.

## The corpus — reading the whole library

A review rests on every paper, and 40 papers do not fit in one conversation.
Read them as **cards** — one structured summary per paper, with the author's
own limitations and future work quoted verbatim — saved in
`.multilo/corpus/cards.json`, the same file Multilo's corpus map and Claim
Check use. The script is [`${CLAUDE_SKILL_DIR}/scripts/corpus.py`](./scripts/corpus.py), run
from the project folder with `Bash`:

1. `python "${CLAUDE_SKILL_DIR}/scripts/corpus.py" todo` — the library files with no up-to-date card.
2. For each, the `paper-reader` subagent reads the paper and returns its card:
   `Agent {subagent_type: "paper-reader", description: "Card for <file>",
   prompt: "<path of the file in library/>"}` — several in one turn, they run
   in parallel. Save each JSON reply to a file and run
   `python "${CLAUDE_SKILL_DIR}/scripts/corpus.py" add-card "<file>" card.json`, which checks every
   quote against the paper and blanks any that is not verbatim.
3. `python "${CLAUDE_SKILL_DIR}/scripts/corpus.py" overview` — years, study types, topics and methods
   across the corpus: the shape of the field to organise the review around.
   `show FILE` prints one card; `diagnose` lists PDFs with no text (scans) —
   readable as page images, but with no verifiable quotes.

Synthesize from the cards (and `Read` a paper when a card is not enough) — you
write the comparison, the themes and the contradictions yourself.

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

## When NOT to use this skill

- **First-time project setup** (scaffolding config, venue preset, section
  skeleton) → `research-project-setup`.
- **A single citation or fact lookup**, or summarizing **one** paper → no skill
  needed; just do it.
- Writing a **different** section (methods, results, discussion) → those have
  their own guidance; this skill is the review/related-work/background.

## Notes for evolving this skill

This skill is designed to grow. Each phase file is independent, so depth can be
added to one phase (e.g. discipline-specific appraisal criteria, venue-specific
structure) without touching the others or bloating the always-loaded index. Keep
`SKILL.md` lean — new depth goes into the matching `references/` file.
