---
name: find-papers
description: "Use when the user wants papers or a journal list from OUTSIDE their library ('find papers on X', 'look up this DOI', 'all papers by Dr X', 'list journals with impact factor 3-7 in my field', 'get me the PDF', 'what cites this paper', 'was this retracted', 'trials on X'): searches OpenAlex, Crossref, PubMed, arXiv and Europe PMC, lists a researcher's publications and registered clinical trials, lists journals, follows a paper's citations and references, checks retractions, downloads open-access PDFs. Not for advice on where to publish or which venue suits their work: answer that directly. For their own papers, librarySearch."
license: Apache-2.0
allowed-tools: Read, Write, Agent, librarySearch
metadata:
  aliases: literature
  version: '1.0'
  icon: search
  keywords: literature search, papers, find papers, related work, openalex, crossref, pubmed, arxiv, doi, pmid, arxiv id, journals, impact factor, open access, pdf, download paper, bibtex, systematic search, citations, cited by, references, snowballing, citation chasing, retraction, retracted, retraction watch, expression of concern, correction
---

# Literature search

This skill uses `librarySearch`, which loads on demand: load it first with `ToolSearch` (`select:librarySearch`).

Everything outside the user's library goes through one script,
[`scripts/literature.py`](./scripts/literature.py), run with `Bash` as
`python scripts/literature.py …`. It
asks OpenAlex, Crossref, PubMed and arXiv and prints real records with their DOI, arXiv id or PMID. You do
the thinking: what to search, what is relevant, what to tell the user.

| Task | Command |
|---|---|
| Search | `python scripts/literature.py search "QUERY" [--limit 10] [--from 2015 --to 2024 \| --last 5 \| --last 7d] [--sources pubmed,openalex] [--abstracts]` |
| A sheet of many papers | `python scripts/literature.py table "QUERY" [--from 2015 --to 2024 \| --last 5] [--limit 1000] [--out Results/papers.xlsx]` |
| A researcher's publications | `python scripts/literature.py author "NAME" [--affiliation "UNIVERSITY"] [--orcid 0000-…] [--id A123] [--last 5] [--sort recent\|cited] [--limit 50] [--abstracts]` |
| Registered clinical trials | `python scripts/literature.py trials "QUERY" [--status recruiting\|completed] [--last 5] [--limit 20]` |
| Look up papers (record, abstract, citations) | `python scripts/literature.py fetch '10.1038/s41545-021-00127-0' ['DOI' …]` (or `arXiv:1706.03762`, or a PMID; up to 50 at once) |
| Find journals | `python scripts/literature.py journals "environmental science" --min-if 3 --max-if 7 [--sort impact] [--oa]` |
| Get the open PDF into the library | `python scripts/literature.py download 'DOI_OR_ID'` |
| BibTeX | `python scripts/literature.py bibtex 'DOI' ['DOI' …]` |
| Check a reference as written against the record | `python scripts/literature.py check-reference 'DOI' --authors "Family, Given; Family, Given" --year 2019 --volume 75 --issue 11 --pages 2603-2615 ['DOI' …]` |
| Papers that cite a paper (forward snowballing) | `python scripts/literature.py citations 'DOI' [--limit 25] [--sort cited\|recent]` |
| Papers a paper cites (backward snowballing) | `python scripts/literature.py references 'DOI' [--limit 50]` |
| Retractions, expressions of concern, corrections | `python scripts/literature.py retractions 'DOI' ['DOI' …] [--file refs.bib] [--library]` |

Always put a DOI in single quotes: many have parentheses or semicolons
(`'10.1016/s0005-7967(99)00091-1'`), which the shell otherwise reads as syntax.

**Run the script; never `Read` it.** It is long, and reading it costs far more
than running it. Every command above is complete; for a command's other
options run `python scripts/literature.py COMMAND --help`.
Do not write your own search code for anything the table covers: a
researcher's works is `author`, Europe PMC is `--sources europepmc`, an exact
PubMed search string goes to `--sources pubmed` as written (field tags, MeSH,
Boolean: `'"sleep deprivation"[MeSH] AND adolescen*[tiab]'`), and a day
window is `--last 7d`, which prints each paper's date.

**Say what each command does.** Give every `Bash` call a `description` the user
reads as the step, naming what you search and where: "Search PubMed and
OpenAlex for screen time and adolescent sleep", "List Matthew Walker's papers
since 2021", "Check 12 references for retractions". Not "Run literature.py".


The printed list is what you need to screen and report. `--json` saves the full
records to a file and prints the list with the file's path: `Grep` or `Read`
only the fields you need, never the whole file. `--out results.md` saves a long
list. A search asks the four engines at once and answers within about 30 s; an
engine that was slow or busy is named, and the others' records still come back.

## Procedure

1. **The library first.** Before searching outside, run `librarySearch` for
   the topic: the user may already have the key papers. Say what they have.
2. **Plan the queries.** Split the question into its concepts and write 2–4
   queries: the core terms, synonyms and the field's own vocabulary (for
   biomedicine, MeSH terms work on PubMed), one per angle. Keep each short —
   the engines match words, not sentences. Start broad, then narrow. Scale the
   searches to the question — a few for a quick answer, more for a review;
   stop when you have enough to answer — not when the databases run out.
3. **Run them.** For "the last N years" use `--last N` (this year and the
   N−1 before it) and say the range in your answer. For days, weeks or months
   ("published in the past week") use `--last 7d` (or `2w`, `3m`), or give
   `--from`/`--to` a date: `--from 2026-11-01 --to 2026-11-15` (`search` only;
   `table` takes years). A day or month window prints each paper's date:
   the record's own, already inside the window, so report it as printed and
   do not `fetch` papers again to check it. Few papers fall in a week, so
   keep the default `--limit`. The output's "Years in
   these results" line shows what the list covers; when it names years with
   no results, search those years on their own or raise `--limit` before you
   call the list complete. When the user asks for a list or a sheet of papers
   ("all papers on X", "an Excel sheet of up to 5,000"), use `table` instead
   of `search`. It pulls up to `--limit` records (default 1,000, at most 5,000)
   from PubMed, Europe PMC and OpenAlex, removes duplicates, ranks them against
   the question, and writes an `.xlsx` with titles, authors, years, journals,
   links and abstracts, plus the same list as a table that Multilo opens
   beside the chat (filters, abstracts, CSV/BibTeX/RIS export). Report its real
   counts (found, listed, per database), link the sheet, and end your answer
   with the `table` path it prints, on its own line. Never cut it to a few hand-picked papers. Large OpenAlex
   pulls use a few credits. It is a ranked list, not a screened one; for a systematic review
   use the systematic-review skill. Narrow with `--from/--to` when the user wants recent work,
   `--sources pubmed` for clinical and life-science questions, `arxiv` for
   computing, physics and preprints, `europepmc` for preprints and PMC full
   text in the life sciences (it is slower: ask it alongside, not alone, when
   time matters). "Papers by Dr X" is `author`: when several people share the
   name it lists them; pick by the user's field or university (`--affiliation`)
   or ask, and never merge two people. If `author` fails, say the list is
   unavailable: keyword searches for the name are not a substitute. Trials registered but not yet
   published are `trials`: cite a trial's published results when they exist,
   and say when a trial has none. An engine that fails is named in the
   output; the others still answer — say which one failed.
4. **Screen.** Read titles and `--abstracts`; keep what answers the question,
   drop the rest. Relevance in the output is engine agreement plus how much of
   the query a record mentions — a guide, not a judgement. Prefer peer-reviewed
   work and note preprints as preprints.
5. **Snowball from the best papers** when the user wants the literature
   around a paper, or a review needs completeness: `references` (what it
   builds on) and `citations` (later work, `--sort recent` for the newest).
   Screen those lists like a search.
6. **Report** a `search` (a `table` run is reported as step 3 says):
   two or three sentences on what the papers show together (where they agree,
   where they differ), then the paper table. Build it with one command, with the
   DOIs (or arXiv ids, PMIDs) of the papers you keep, in the order you want
   them, library papers included:

   `python scripts/literature.py report 'DOI' 'DOI' … [--dates]`

   It prints the table with its headings, each paper's link, first author,
   journal (preprints and retractions labelled), year (the date with
   `--dates`, when the user asked for days or weeks) and citation count, and
   leaves out Design, N or Cited when most papers have nothing for it. Put
   the table in your answer as printed and replace only each ‹design› and
   ‹finding›, from that paper's abstract it prints below the table:

   | Paper | Journal | Year | Design, N | Key finding | Cited |
   |---|---|---|---|---|---|
   | [Title](https://doi.org/…), First author et al. | Sleep | 2024 | RCT, 120 adults | One sentence, with its number | 85 |

   Design, N is the study type and sample size (or the data used); Key
   finding is one sentence, with its number. Keep every other cell and the
   headings as printed: never rename, merge or drop a column. A field the
   user names (outcome, setting) is an extra column after them. Run `report`
   once: do not search again or open papers to fill a cell. A low citation
   count on a recent paper is not a fault. Say which papers are open access.
7. **Before you give a reference with its authors** (a reference list, a
   bibliography, a citation in a document), copy the names from the script's
   record, run `fetch` for any list cut short with "et al." that the user needs
   in full, then run `check-reference` on every reference with every field you
   wrote (authors, year, volume, issue, pages or article number). Correct each
   MISMATCH from the record. Where it says LABEL IT (a preprint, a conference
   paper, a possible meeting abstract), say what the source is in the reference
   or the text. If a reference is COULD NOT CHECK, say in your reply that it is
   unchecked.

**A broad search** — many queries, dozens of candidates — floods the
conversation. Hand it to the `source-scout` subagent: `Agent {subagent_type:
"source-scout", prompt: "<the question, years, field, study types>"}`. It runs
this script and returns at most 15 ranked papers with the queries it used.

## Retractions

A record that was retracted prints `RETRACTED (…)` first, with the notice's
date and DOI (Crossref, with the Retraction Watch database, and OpenAlex). Never
cite a retracted paper as evidence; if it matters to the story, say it was
retracted and when. `retractions` checks a list: DOIs, every DOI in a file
(`--file` — a .bib, .ris, or the user's document), or the library's records
(`--library`). It reports RETRACTED, EXPRESSION OF CONCERN, CORRECTED or OK per
DOI. For "check my library for retractions" run it with `--library`, and list
what it found with the notice date and link (`https://doi.org/<notice DOI>`).

## Downloading

`download` finds an open-access copy in every location Unpaywall
and OpenAlex know, arXiv, PubMed Central, and the article page's
`citation_pdf_url` — checks it is really a PDF, and saves it into the project
library folder as `Author Year - Title.pdf`. Multilo indexes it: it shows up in
the library and in `librarySearch` shortly.
- Download what the user asked for or agreed to — not everything a search found.
- "NO OPEN PDF" means no legal free copy is known. Say so; never look for one
  elsewhere. The user may have access through their institution. Keep the paper
  anyway: `fetch` gives its record and abstract, which can be cited for what the
  abstract states, and nothing more. At the end, list the papers with no free copy,
  with their DOI links, so the user can download them through their library and add
  them to `library/`.
- "NO PDF DOWNLOADED" with an open copy: some publishers refuse downloads that
  do not come from a web browser. Do what the message says — open the link it
  gives with `openBrowserPage`; Multilo's browser saves the PDF into the
  project library. A browser check or CAPTCHA is the user's to complete.

## Journals

`journals` uses OpenAlex sources. Its "IF-analogue" is OpenAlex's 2-year mean
citedness: the open-data analogue of the Journal Impact Factor, **not**
Clarivate's JCR figure. Always call it that when you report it.

## Never

- Cite, list or describe a paper you did not get from the script or the library.
  No remembered titles, no plausible DOIs. A search with no good result is a
  finding: report it.
- Add, guess or expand any author name or initial. Write only what the record
  gives. Where it says given names are not in the record, write the surname alone
  and tell the user the initials are missing. A real paper with an invented
  author is still a false reference, and a DOI check won't catch it.
- Call a preprint published, or an IF-analogue an impact factor.
