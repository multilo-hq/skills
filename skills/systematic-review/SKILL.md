---
name: systematic-review
description: "Use for a systematic or scoping review: protocol, repeatable searches, dual screening, PRISMA diagram, data extraction, risk of bias, meta-analysis. For a narrative review, use literature-review."
license: Apache-2.0
allowed-tools: Read, Edit, Write, AskUserQuestion, Agent, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  version: '0.2'
  icon: filter
  keywords: systematic review, scoping review, meta-analysis, forest plot, funnel plot, risk of bias, RoB 2, ROBINS-I, GRADE, data extraction, PRISMA, PRISMA 2020, PRISMA-S, flow diagram, screening, dual screening, inclusion criteria, exclusion criteria, kappa, PICO, RIS, nbib, dedupe, Covidence, Rayyan
---

# Systematic review

Run a review another researcher could repeat and audit. The record is
[`${CLAUDE_SKILL_DIR}/scripts/review.py`](./scripts/review.py), run from the project folder with `Bash`.
It keeps every paper and decision in `systematic-review/` and does all the
counting. Every command you need is named below, so do not read the script.

## Rules that are never bent

- **Never type a count.** Every number in the diagram, the Methods and the
  Results comes from `review.py status`, `prisma` or `report`. If the script
  refuses, fix the record. Do not draw the diagram another way.
- **Never screen in this chat.** Screening runs in `systematic-screener` workers
  on a low-cost model, and their decisions go straight into files. Do not read
  batches or decision files here: that is what makes a large review affordable.
- **Never hide what is missing.** A paper you cannot get is `not-retrieved`. A
  database you cannot reach is named as not searched. A search cut short is
  reported as cut short.
- **The researcher decides.** You and the screeners propose. The researcher
  approves the protocol and settles disagreements, and is told plainly that AI
  screening needs their checking and must be disclosed.
- **Keep going until you need the researcher.** Go on to the next step in the
  same turn. End a turn only to ask the researcher something, when the review
  is done, or while a background command you started is still running (you
  hear when it ends). Never end a turn with "I'll continue", "I'm starting X"
  or "next I will" when nothing is running: the researcher reads that as a
  stop. When you report progress, use the `inWords` lines from `status` as
  they are, and never words of your own like "retrieval decision" or
  "sought".

**Run one script command per `Bash` call.** Never join commands with `&&` or `;`,
and leave `; & | < > $` and backticks out of every `--why`, `--query` value you can.
Anything else asks the researcher for approval each time. The commands are built so
you rarely need two in a row: `protocol set FILE --lock`, `import ... --dedupe`,
`batches` and `form lock` print the worker list, and `conflicts` prints the counts.

A review runs across many messages. This skill's permission to run its script
lasts until the researcher's next message, so load the skill again with `Skill`
before running commands after they reply. Otherwise every worker's command asks
for approval.

## The steps

**1. Protocol.** Run `init`. Draft the question (PICO, or PCC for a scoping
review), the inclusion criteria and the exclusion reasons, then put them to the
researcher. Vague criteria cause wrong exclusions, so make each one testable from
an abstract. Draft the PubMed query too and run `probe pubmed "QUERY" [--from Y]
[--to Y]`: it prints how many records the search brings and what screening them
may cost, and saves nothing. Show the researcher the count. When `probe` calls the
review large, offer a narrower question, a scoping review, or going ahead at that
cost, in the same question, before anything is spent. When it says the count is
over the plan's review size, the review cannot be screened as it stands: offer a
narrower question first. In the same question, offer limits that remove records
before screening at no cost: a year range, languages, and publication types to
leave out (editorials, comments, errata, retraction notices and retracted papers are
common; letters can be research letters, so say so if they ask about letters). Add
only the ones the researcher chooses: a limit is part of the protocol and is
reported in Methods. Save as JSON, and lock it once they approve:

```json
{"question": "…", "framework": "PICO", "screeners": 2,
 "include": ["Children aged 5–12", "…"],
 "exclude": [{"code": "wrong-population", "text": "Wrong population"},
             {"code": "wrong-design", "text": "Not an empirical study"}],
 "limits": {"years": [2016, 2024], "languages": ["en"],
            "excludeTypes": ["editorial", "comment", "erratum", "retraction-notice", "retracted"]}}
```

`limits` is optional. It uses what each database record says about itself; a record
that gives no language or type is kept and screened. After importing (step 2), run
`limits` to see what it removes, with examples, and tell the researcher the
number in one line; when it says PubMed records lack language or type, run
`repair-metadata` first (free).

`protocol set FILE --lock`. Never move or rename a review folder: a second review
goes in its own project folder. After locking, any change goes through
`protocol amend FILE --reason "…"`, which logs it as a deviation.

**2. Search.** Read `references/search-and-import.md`. Run
`translate --to europepmc "PUBMED QUERY"` and `translate --to openalex "…"`, and
show the researcher each translated query with its list of changes, in the same
question as the PubMed query; search a database only with the query they approved.
Then run `search pubmed "QUERY" [--from Y] [--to Y]`, `search europepmc "…"` and
`search openalex "…"`: they fetch every page and record the query, date and total.
OpenAlex runs on Multilo's access and costs a few credits (at cost, about 4 for
7,000 records). If OpenAlex says it was not searched, tell the researcher in one
line and name it as not searched; do not retry it. For Scopus, Embase, Web of
Science and others, ask the researcher to export and use `import FILE --source
Scopus --query "…" --reported N`. Then run `dedupe`, and show them any near
matches it lists.

**3. Show the cost, then pilot.** Run `estimate` and tell the researcher, in one
or two sentences, about how many credits it may use and that it is an estimate. Then
`screen --stage ta --pilot 50` (Multilo's screening: one call per paper and
screener, no agents; if it says the worker agents do it, run
`batches --stage ta --pilot 50` and screen those as in step 4), then
`conflicts --stage ta`. Show the researcher the disagreements and the kappa. If
the criteria are causing them, fix the criteria now (`protocol amend`), when a fix
is cheap.

**4. Title and abstract screening.** Start `run` with `Bash` and
`run_in_background: true`. When Multilo's screening is available, it screens every
paper itself (each screener separately, the criteria judged one by one),
stopping at the credit cap (the estimate + 20%) or for conflicts, then goes on to the
full texts (step 6). Act on its `needs` and `next` when you hear it end. If it
says the worker agents do the screening (the researcher's own API key, or no
Multilo sign-in), use them: `batches --stage ta` lists the first workers.
Repeat until `pending` is 0: start one `Agent` per entry in `next`
with its `subagent_type` and `prompt` exactly as given, in a single message, then run `work --stage ta` for the next ones. Do
not summarise each batch to the researcher; report progress in round numbers.
A worker that fails is listed again by `work`, so just run it again. If workers
keep failing, stop and tell the researcher. Never screen the papers yourself or
start another kind of agent instead, and never write a decision for a screener.

**5. Settle disagreements.** First read `unclearRules` (also in the
screening's `inWords`): it names an exclusion reason that many conflicts turn
on, and often the title word those papers share. That rule is unclear, not the
papers. Ask the researcher, in one `AskUserQuestion` card per rule, how to treat
those papers (quote the rule and the word), write the answer into the rule's
text with `protocol amend FILE --reason TEXT`, and start
`screen --stage ta --again CODE` in the background: it re-screens only the papers
that rule excluded or split. Then go on with what is left. Never amend the rule
without the researcher's answer. `conflicts --stage ta` lists them. Up to 4: put
them to the researcher in one `AskUserQuestion` card, and save each answer with
`resolve ID --stage ta include|exclude [--reason CODE] --why "…"`. More than 4:
run `conflicts --stage ta --xlsx`, which writes a sheet with both screeners'
reasons. Ask once whether the researcher will fill it in. When they say it's
done, run `resolve --stage ta --file PATH`; it saves the rows they filled and
names the rest.

**6. Get the full texts: `run`, in the background.** When the protocol has no
`fullTextMissing` yet, ask the researcher once: should a report with no free full
text be judged on its title and abstract (marked as abstract-only in the
diagram and the report; recommended, as Elicit does), or recorded as not
retrieved? Save the answer with `config --full-text-missing abstract` (or
`not-retrieved`). Then start `run` with `Bash` and `run_in_background: true`, and
tell the researcher in one line what it does. It attaches PDFs from
`systematic-review/fulltext/inbox/`, tries every free legal copy (Europe PMC, Unpaywall,
OpenAlex, the publisher's page), applies the rule to what is still missing, and
writes `systematic-review/missing-full-texts.xlsx` with a link for each one. You hear when it
ends; act on its `next` and `needs`. If it stopped at its time limit, start it
again. Never stop it with `TaskStop`: it saves as it goes, and a stopped run leaves papers waiting.
`run` downloads free legal copies even when this chat's web access is off.
The web-access setting is for your own web tools; finding the review's full
texts is part of the review. Use `run --offline` only when there is no network
at all, or the researcher asks for it. It marks those papers "not searched
online", the review still finishes, and a later `run` searches them again. Never download papers one by one in the chat, never wait on a
publisher's CAPTCHA or login page, and never use Sci-Hub or any other
unauthorised copy. Tell the researcher that any PDF they get (library, author,
open copy) goes in the inbox folder, and the next `run` adds it. A PDF that
replaces an abstract is screened again on the full text. Use
`same-study ID MAIN_ID` when two reports describe one study. Keep the stages
(full texts, full-text screening, conflicts, extraction, write-up) as a
`TodoWrite` list.

**7. Full-text screening.** `run` does it when Multilo's screening is available
(it sends each paper's text and checks every quote). Otherwise
`batches --stage ft`, then the same worker loop as step 4 with `--stage ft`.
Then settle conflicts as in step 5. Every decision here needs
a quote, and the script checks it against the paper (it ignores line numbers,
page headers and citation marks). If a screener's quote is still not found on
the second try, the decision is saved, marked, and listed by `conflicts` for the
researcher. Don't retry it again.

**8. Diagram and record.** `prisma` writes `systematic-review/prisma-2020.svg` in
the PRISMA 2020 layout, and refuses if the numbers do not add up or the review is
unfinished (`--draft` makes a marked draft). `report` writes
`systematic-review/review-record.md`, with the searches, counts, AI use and
deviations for Methods and the PRISMA-S appendix. `trace BOX` lists the papers
behind any box when someone asks where a number came from.

To draw a PRISMA 2020 diagram from numbers you already have (a published
review's figure, or counts the user gives), don't draw one from scratch: write
the counts to a JSON file and run `prisma --counts FILE.json --out PATH.svg`.
That's the same template, with its stage labels, and with text wrapped to fit
each box. The keys are `databases` and `registers` (a number, or
`{"PubMed": 412, …}`), `duplicates`, `automation`, `other_removed`, `screened`,
`records_excluded`, `sought`, `not_retrieved`, `assessed`, `reports_excluded`
(a number, or `{"reason": n, …}`), `studies_included`, `reports_included`, and
`other` (`identified`, `sought`, `not_retrieved`, `assessed`, `excluded`) for
other methods. A `Check:` line means the numbers don't add up. Draw them as the
source gives them, and say so. The caption names the diagram (PRISMA 2020 flow
diagram) and where its numbers come from. Save the figure, and any document
around it, in the folder the project keeps its results in.

## After screening: extraction, risk of bias, meta-analysis

These steps use [`${CLAUDE_SKILL_DIR}/scripts/synthesis.py`](./scripts/synthesis.py). Read
`references/synthesis-steps.md` when you reach step 9: it has the form format, the
rules for each step and how to report the results. Every number and statistic
comes from this script, never from a calculation in chat.

If the protocol has `"synthesis": "narrative"` (a scoping review, or one the
researcher wants written from the papers), skip steps 9–11: no form, no
extraction, no risk of bias. Go straight to the write-up in step 12. Set it in
the protocol when the researcher asks for a narrative synthesis or a scoping
review.

**9. Extraction and risk of bias.** Each worker does both in one pass, so a paper
is read only once. Agree the form with the researcher, then `form set FILE --lock`, which
lists the workers. Start one `Agent` per entry, as in step 4, and `work --stage study`
lists the next ones.

**10. Settle them.** `conflicts --stage extract` lists disagreements on numbers for
the researcher, and `resolve --stage extract` saves each answer. `table` writes the
evidence table. Risk-of-bias judgements are drafts: published tests of AI on RoB 2
show only weak to moderate agreement with human assessors, and in our own test
against a Cochrane review, about half the domains matched. Use `rob-show` to show
the researcher every judgement with its quote (do not read the workers' files),
settle disagreements with `resolve --stage rob`, and run `rob-confirm ID` only after
they have approved that study in this chat. `rob-plot` draws the traffic-light
figure.

**11. Meta-analysis.** Only when the studies are similar enough to pool, which is
the researcher's call. Otherwise write a narrative synthesis, and do not force a
pooled number. `meta OUTCOME` writes the forest plot, funnel plot and result file.
It refuses until the numbers are settled and checked. Before pooling, name every
study that would be left out and why, and let the researcher decide. Never set a
number both workers agreed to `NR` yourself; if you doubt one, such as a denominator
that is not the number randomised, ask. Losing a study changes the answer more than
a small difference in a denominator.

**12. Certainty and write-up.** Draft a GRADE assessment with `grade set OUTCOME
FILE`, and `grade confirm` only after the researcher approves. Then write the
review's sections from `synthesis.py evidence` (page through it with `--from`).
Write one Markdown file per section in the project folder, cite studies as
`[R00123]`, and save each with `synthesis.py narrative set NAME FILE`. The
names are `summary`, one per theme of findings (for example
`aging-and-toxicity`), `discussion`, and `limitations`. A section is saved only
when every cited id is an included study, every quoted passage is in that
study, and every number is in a cited paper (with its unit, near the claim's
own words), the record or the meta-analysis. When it refuses, fix the text
from the papers; never drop the citation to get past it. Use the
`literature-review` skill's `synthesis.md` reference for how to synthesise.

**Always a result.** `synthesis.py final` writes `systematic-review/report.md`, `systematic-review/report.docx` and
`systematic-review/review.xlsx` (every record and decision, the full texts, the included studies,
extraction, risk of bias and the missing papers), plus the PRISMA figure. Run it
at the end, and whenever the researcher asks for a file or for the review so
far: it never refuses. While anything is open, the report is marked DRAFT and
lists what is open; tell the researcher that, in one line, with the file
links. `review.py repair-years` gives older PubMed records their missing year.

## When not to use this

A narrative review, related-work section or "state of the art" goes to
`literature-review`. If someone asks for a systematic review but only wants a
quick overview, say what the difference is and let them choose.
