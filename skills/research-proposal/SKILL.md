---
name: research-proposal
description: "Use when the user wants a research proposal drafted, usually from a found gap ('turn this gap into a proposal', 'draft a research proposal on X'): builds a grounded brief from the library, agrees the scope, writes it section by section with real citations."
license: Apache-2.0
allowed-tools: Read, Write, Edit, AskUserQuestion, librarySearch, citeSuggest, citeVerify, citeInsert
metadata:
  default-state: user-invocable-only
  version: '1.1'
  icon: pen-tool
  keywords: research proposal, proposal, grant proposal, project proposal, research plan, pursue this gap, draft proposal, research questions, hypotheses, proposed methods
---

# Research proposal

This skill cites through `librarySearch`, `citeSuggest`, `citeVerify` and `citeInsert`, which load on demand: load them first with `ToolSearch` (`select:librarySearch,citeSuggest,citeVerify,citeInsert`).

A proposal is only as good as its brief: a gap the evidence supports, and the
library papers that support it. Build the brief first, then write the proposal
yourself from it.

## Procedure

1. **The gap.** Use the one the user chose — usually from the
   `find-research-gap` skill, which gives a gap with its supporting papers and
   verbatim quotes. If the user only named a topic, run that skill first, or
   ask which gap they mean. Do not invent one.
2. **The evidence.** For each claim the gap rests on, have the library paper
   and a verbatim quote: from the gap's evidence, from
   `.multilo/corpus/cards.json` (each card's stated limitations and future
   work carry the author's quotes, marked verified when checked against the
   paper), or from `librarySearch`. Up to six quotes; a quote that is not
   verbatim does not go in.
3. **Agree the scope** with the user in one question (`AskUserQuestion`): the
   kind of proposal (thesis chapter, grant, short concept note), its length,
   and anything required (a funder's sections, a word limit). Skip what they
   already said.
4. **Save the brief** (format below) to `.multilo/proposals/<slug>-brief.md`
   with `Write` — the record of what the proposal rests on.
5. **Write the proposal** into a new file (or the open document, if the user is
   working in one), **one section at a time**: Background, The Gap, Research
   Questions / Hypotheses, Proposed Methods, Expected Contribution — or the
   funder's sections. `Write` the file with the section headings, then fill each
   section with `Edit`. Cite as below; every claim about prior work rests on a
   library paper.
6. **Tell the user** where the proposal and its brief are, and what is thin
   (a section with little evidence behind it, a method still to decide).

**A long, full-length proposal** (a full thesis chapter or grant, thousands of
words): after the brief, follow the `doc-coauthoring` skill (load it with
`Skill`) to write it section by section against the agreed length.

## The brief

```
Research proposal addressing the gap: <gap, one sentence>

Background / motivation: <why it matters, 2–4 sentences>
Grounded in these library papers: <file names from library/>
Author-stated evidence for the gap (quote verbatim where used):
- <paper>: "<verbatim quote>"
…
Kind and length: <e.g. thesis chapter, ~3,000 words> <required sections, if any>

Structure: Background, The Gap (cite the evidence above), Research Questions /
Hypotheses, Proposed Methods, Expected Contribution. Ground every claim in the
project library; do not fabricate sources or findings.
```

## Cited writing

Never type a citation by hand. For every claim that needs one:
1. **Find the support.** `librarySearch {query}` returns passages from the
   user's library; `citeSuggest {claim}` returns candidate sources for one
   claim, the library first. For papers the user does not have, use the
   `find-papers` skill.
2. **Write the sentence** with `Edit`.
3. **Check it** when the claim is specific: `citeVerify {claim, passage}`.
4. **Insert the citation:** for a paper in the library, `citeInsert {source,
   claim, evidenceSnippet, anchor}` — `source` is its file name, or its entry in
   the project's reference list (`"refs.bib#key"`), and that record supplies
   title, authors, year and DOI (a paper without a
   record is refused: ask the user for the reference, never make one up). For
   an outside paper, `citeInsert {title, authors, year, doi, container, claim,
   evidenceSnippet, anchor}` from the record you found. `anchor` is the exact
   end of the sentence you just wrote; add `file_path` when that document is not
   the open one (a file you wrote with `Write`).

## Never

- Write a proposal around a gap with no library evidence behind it — say the
  library cannot support it yet, and offer the `find-papers` skill to find papers.
- Put a quote in the brief or the proposal that is not verbatim from the paper.
- Invent preliminary results, sample sizes or budgets. Leave a clearly marked
  placeholder for the user to fill.
