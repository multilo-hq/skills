---
name: doc-coauthoring
description: "Use when writing a long document or a paper section: a full paper, thesis chapter, report, proposal or spec ('write my full paper', 'a 6,000-word chapter on X'), or one section of a paper or thesis ('write the introduction', 'revise my methods', 'interpret my results', 'shorten my abstract'). Section guides inside; whole documents are built in a file section by section to a word target. A literature review uses literature-review."
license: Apache-2.0
allowed-tools: Read, Write, Edit, Skill, AskUserQuestion, Agent, librarySearch, citeSuggest, citeVerify, citeInsert, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  version: '1.0'
  icon: file-pen-line
  keywords: full paper, whole paper, full draft, complete draft, thesis chapter, dissertation, report, white paper, proposal, specification, design doc, long document, write the whole, word count, pages, introduction, intro, methods, methodology, results, findings, discussion, conclusion, abstract, CARS, IMRaD, reproducibility, limitations, hedging
---

# Writing a whole document

**Only one section?** ("write the introduction", "revise my methods",
"interpret my results", "shorten my abstract"): read that section's guide and
follow it, working in the user's document. No skeleton or word targets:

| Section | Guide |
|---|---|
| Introduction | `references/sections/introduction/guide.md` |
| Methods / methodology | `references/sections/methods/guide.md` |
| Results / findings | `references/sections/results/guide.md` |
| Discussion | `references/sections/discussion/guide.md` |
| Conclusion | `references/sections/conclusion/guide.md` |
| Abstract | `references/sections/abstract/guide.md` |

Each guide names its own reference files for detail. The rest of this skill is
for a whole document.

A single reply is a few pages at most. A whole document is therefore built
**in a file, one section at a time**, against a word target that is checked as
you go. The length comes from the work, not from one long answer. Never paste
the document into the chat.

## 1. Settle the brief from what the user wrote

Take what the user already said: the kind of document, its readers, its length
("20 pages" ≈ 6,000 words at about 300 words a page), the sections or template,
the citation style, and the material to work from (their files, library, data,
notes).

- **Not given:** pick a sensible default and say it in one line ("I'll write a
  standard IMRaD paper of about 5,000 words in APA; tell me if you need
  otherwise"). Then start.
- **Ask with `AskUserQuestion` only when something important can't be
  inferred,** in one question, never a form. The usual cases: a paper or
  report whose results need data or findings the user hasn't given; or no
  material at all and it is unclear whether to search for sources.

## 2. Gather the material

- Read the files the user pointed to, and any notes, outline or earlier draft
  in the project. A template or required section list wins over your own.
- **Sources:** `librarySearch` for the user's papers; the `find-papers` skill to
  find new ones (save them with its `download` command and check they are in
  `library/`). A paper with no free copy is kept, cited only for what its
  abstract states, and listed at the end with its DOI link.
- **Checking the data:** a helper script you write to read the data goes in
  your scratchpad, never in the user's project.
- **Numbers come only from the user's data or sources.** Never invent results,
  statistics, sample sizes or quotes. If a section needs a fact you don't
  have, search for it once with `librarySearch`; if it isn't there, write the
  rest and list what is missing in your reply. Never leave placeholder text
  such as "[value]" in the document.
- **Terms:** note the key abbreviations and terms with their meanings as the
  user's sources use them, under `terms:` in the file's front matter (below),
  and use exactly those throughout. Never guess what an abbreviation stands for.

## 3. Skeleton with word targets

Write the skeleton into a **new, named Markdown file** with `Write`, in the
project's Drafts folder or wherever the user's documents live (for example
`Drafts/Sleep extension trial.md`). Never put a whole document into
`$activeFile` or an unsaved "untitled" tab: it has no file on disk, so the
work is lost if the tab is closed. Only when the user asks for it in the
document they have open, write there. Put every section heading in,
and the word targets and terms in the front matter at the top, keyed by the
exact heading text (quote a heading that contains a colon):

    ---
    terms: "WM = working memory; ANCOVA = analysis of covariance"
    targets:
      Introduction: 600
      Methods: 1200
      ...
    ---
    # <Title>
    ## Introduction
    ## Methods
    ...
    ## References

Never put targets or notes in the body as HTML comments: the editor shows
those as code.

To link to a section (a table of contents, "see Methods"), link to its
heading: `[Methods](#methods)`, the heading text in lower case with spaces as
`-` and punctuation dropped, as GitHub does; another file's section is
`[Results](Results.md#findings)`. Never add `<a id>` or `<a name>` tags.

The targets add up to the whole length. Give the core sections the most words.
Each section has one distinct job: never both "Introduction to X" and
"Overview of X" (`wordcount.py` lists such pairs under `duplicates`; merge
them). Above about 8,000 words, split chapters into `###` subsections of at
most about 1,000 words, each with its own target. A thesis or report gets a
table of contents; a paper doesn't. The editor and the exported document
don't show the front matter. Tell the user the outline
in a few lines and carry on; don't wait for approval unless they asked to see
it first.

## 4. One section per step

Write the body first. **Write the Discussion only after reading the Results in
full, and the Introduction's last paragraph, the Conclusion and the Abstract
last**, from what the body actually says. For each section:

1. **Read the section's guide** from the table at the top before writing that
   section: every one of them, the Abstract and Conclusion included (write the
   abstract last). For background or related work, also load
   `literature-review` with `Skill`; for an analysis of the user's data, load
   `analyze`. Follow that guidance for the section. To match the field's
   conventions, you may `librarySearch` how the user's papers wrote this kind
   of section; copy the shape, never the words.
   **Figures and tables** go where they carry evidence, mostly in the Results;
   none in the Introduction or Conclusion. Each needs a stated purpose and real
   data behind it. About 1 is typical for an essay, 3 for a review, 6 for a
   paper.
2. **Write the section** under its heading with `Edit`. Replace that section
   only; never rewrite the whole file. Cite every claim about prior work: find
   support with `librarySearch` or `citeSuggest`, check specific claims with
   `citeVerify`, insert with `citeInsert`. Never type a citation by hand.
   **The Abstract cites nothing:** it summarises this paper's own work, and
   prior work is cited in the body (APA, ICMJE and most journals). Put no
   `citeInsert`, `[1]` or "(Author, Year)" in it.
3. **Count the words:**
   `python "${CLAUDE_SKILL_DIR}/scripts/wordcount.py" DRAFT.md`. It reports
   each section against its target and `next`, the first section still under
   90% of its target. Citations, comments and the reference list are not
   counted.
4. **Keep it consistent.** Add the definitions and numbers the section commits
   to under `terms:` in the front matter. Never state one differently in a later section.
5. **Carry on with `next`.** When a section comes out short, add substance (an
   example, a comparison, a limitation, what the evidence leaves open), never
   filler.

Tell the user in one line per section where you are ("Methods done, about
2,100 of 5,000 words").

## 5. Reader check

When `wordcount.py` says `"done": true`:

1. Read the whole file once for flow, repetition and contradictions, and fix
   what you find. Every number or finding in the abstract must appear in the
   body. `wordcount.py`'s `abstractCitations` must be empty: for each one it
   lists, delete the citation and keep the sentence about this paper's own
   work, moving any claim about other work into the Introduction or
   Discussion, where it can be cited.
2. **Fresh reader:** write 5 questions a real reader of this document would
   need answered (for a paper: what was done, what was found, how sure, how it
   differs from prior work, the main limitation). Give a general-purpose
   subagent (`Agent` without `subagent_type`) the file's path and the
   questions, and ask it to answer from the document alone and to name
   anything ambiguous, unsupported or contradictory. Fix what it finds in the
   sections concerned, then count again.

## 6. Finish

- The reference list comes from `citeInsert`, in the document's style.
- **Word file:** if the user asked for Word, or the project's documents are
  Word, convert the finished file with the `docx` skill.
- **Reply:** a short summary, the real word count, the number of sources cited,
  and anything still missing (data, figures, abstract-only papers with their
  DOI links). End with the file's path on its own line so it shows as a file
  card.

## If it stops partway

The file is saved after every section. When the user says "continue" (or the
run stopped for credits), run `wordcount.py`: `next` is where to pick up. Never
start over.
