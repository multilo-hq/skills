---
name: find-research-gap
description: "Use when the user wants to find or test a RESEARCH GAP ('find me a research gap', 'what should I work on', 'read all my PDFs and find a gap', 'has this been done'): reads the whole library, has the gap-critic try to refute each candidate, keeps survivors with verbatim evidence. A gap stitched from librarySearch chunks is an ungrounded guess. Not for a literature review (use literature-review)."
license: Apache-2.0
allowed-tools: Read, Write, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*), Agent, librarySearch
metadata:
  version: '2.0'
  icon: lightbulb
  keywords: research gap, gap analysis, under-studied, whitespace, open problem, unanswered question, what to work on, novelty, has this been done, future work, understudied, topic selection, defensible gap, problematization
---

# Find a research gap

This skill uses `librarySearch`, which loads on demand: load it first with `ToolSearch` (`select:librarySearch`).

A gap is a **hypothesis presumed false until it survives falsification**. We never
"find" a gap and report it — we propose candidates and then try to destroy them.
You propose candidates from the library's own evidence; the `gap-critic`
subagent does the destroying; your job is to run it honestly, read what it
found, and judge what survives.

## The one rule that matters most

> **Surviving falsification proves a gap is _unanswered_. It does not prove it is
> _worth doing_.** The critic hands back survivors; a survivor is a raw material,
> not an answer. Type it and problematize it before you put it in front of the
> user — otherwise you're doing gap-spotting, which is the thing serious reviewers
> discount.

## Procedure

The corpus script is [`${CLAUDE_SKILL_DIR}/scripts/corpus.py`](./scripts/corpus.py), run from
the project folder with `Bash`. Cards live in `.multilo/corpus/cards.json` —
one per library paper, with the authors' own limitations and future work quoted
verbatim and marked `verified` when the quote was found in the paper.

1. **See what you're working with.** `python "${CLAUDE_SKILL_DIR}/scripts/corpus.py" overview` and
   `python "${CLAUDE_SKILL_DIR}/scripts/corpus.py" todo`. If the library is tiny or off-topic, say so
   now; a gap audit over three papers is not a field claim, and pretending
   otherwise is the main way this feature loses trust.
2. **Read the library into cards.** For each file `todo` lists, the
   `paper-reader` subagent returns a card: `Agent {subagent_type:
   "paper-reader", description: "Card for <file>", prompt: "<path in
   library/>"}` — several in one turn, they run in parallel. Save each reply and
   run `python "${CLAUDE_SKILL_DIR}/scripts/corpus.py" add-card "<file>" card.json`; it blanks any
   quote that is not verbatim. `python "${CLAUDE_SKILL_DIR}/scripts/corpus.py" diagnose` names PDFs
   with no text (scans). The paper-reader can still read their pages as images,
   but no quote from a scan can be verified, so a scan alone never carries a
   gap — tell the user, who may have a text PDF.
3. **Propose candidates** — 5–8, or what the user asked for, within their focus.
   Every candidate needs at least one **verified** quote from a card, with its
   paper. Where gaps come from:
   - the same limitation or future-work statement recurring across papers;
   - key findings that contradict each other (note each study's design and
     sample — they decide whether it is a real conflict);
   - methods, populations or settings the overview shows were never combined;
   - something proposed or built but never evaluated.
   No quote, no candidate.
4. **Try to destroy each one.** Hand the candidates to the critic:
   `Agent {subagent_type: "gap-critic", description: "Attack candidate gaps",
   prompt: "<each candidate: the gap, its card ids and verbatim quotes; scope:
   library only, or library and field>"}`. It searches the library and — unless
   the user wants library-only — the wider literature for work that already
   answers each, and returns per candidate `survives`, `weakened` or `refuted`,
   the counter-evidence it found, and the scope it checked.
5. **If nothing can be read, diagnose — don't improvise.** No cards, or cards
   with no findings, means the library couldn't be read, not that the field is
   exhausted. Say what is wrong in the user's terms (scanned PDFs, nothing in
   `library/` yet) and stop. Inventing a gap here is the single worst failure
   mode available to you.
6. **Judge the verdicts, don't just relay them.** Refuted: drop it, and keep
   what killed it for the report. Weakened: narrow it to what the
   counter-evidence leaves open, or report it as weak. Survives: keep it. When a
   verdict turns on one paper, `Read` that paper yourself.
7. **Type each survivor** against the taxonomy below. This turns "a gap" into a
   recognized, defensible category the user can defend to a supervisor or reviewer.
8. **Apply the problematization test** (below). Down-rank or flag survivors that
   only fill a hole.
9. **Present** with evidence and bounds (see *Presenting a gap*), and save the
   audit (see the end of that section).
10. **Hand off when they're ready.** If the user picks a gap to pursue, tell
    them they can type `/research-proposal` to turn it into a proposal (an
    optional skill: you cannot load it yourself unless they switch it on). To drill into a
    contradiction behind a gap, compare the conflicting papers yourself from
    their cards and `Read` the passages.

## Type every survivor

Name the type and the reason it exists — the reason is what makes it defensible
rather than merely unstudied.

| Type | It looks like | Why it's a gap (reason) |
|---|---|---|
| **Contradictory evidence** | Studies disagree; the debate is unresolved | Inconsistency |
| **Knowledge void** | Nobody has asked the question at all | Insufficient information |
| **Population** | Established in group A, never tested in group B | Insufficient information |
| **Methodological** | Only ever measured one way, and that way is weak | Biased information |
| **Evaluation void** | Proposed/built but never actually evaluated | Insufficient information |
| **Theory application** | A theory that has never been applied in this setting | Not the right information |
| **Practical-knowledge conflict** | What practitioners do contradicts the evidence | Inconsistency |

*(Types after Miles and Müller-Bloch & Kranz; the "reason" column after Robinson,
Saldanha & McKoy — the standard used in evidence synthesis.)*

## The problematization test

A gap can be perfectly real and still be busywork. The literature's own critique of
gap-spotting is that filling a hole leaves the assumptions of the field intact —
that's why "X has not been studied in Y" reads as weak even when it's true. So for
each survivor ask:

- Does it **challenge an assumption** the literature rests on, or just extend it?
- Does it **resolve a genuine contradiction**, or add another data point?
- Would answering it **change what someone does or believes** — or only fill a cell?

Say which. A survivor that passes is the headline; a survivor that only fills a hole
is still reportable, but label it honestly as incremental rather than dressing it up.
Being straight about this is what makes the strong ones credible.

## Scope honesty (the line you don't cross)

The critic reports the scope it checked for each candidate: `library` or `field`.

- **Ask it for library-only** when the user asks to stay inside their library or
  avoid the web. The result then honestly says the field was not checked. That
  is an instruction to the critic, not a lock: before you tell the user it
  stayed in their library, check the scope it reports for each candidate.
- **When the field wasn't checked**, the gap is confirmed *within their library
  only*. Never say it's "untried in the field", "novel", or "unstudied" — say
  "nothing in your library addresses this; the wider literature wasn't checked."
- Novelty claims must be **bounded by what was actually searched**. An unbounded
  novelty claim is the failure mode that gets a researcher embarrassed in review,
  and it's the one thing this skill exists to prevent.

## Presenting a gap

For each surviving gap:

- **The gap**, in one sentence, as a question or a claim about what's missing.
- **Type + reason** (from the table).
- **Verbatim evidence** — the verified quotes it rests on, with the source.
  Never paraphrase a quote into something stronger than the source says.
- **How we tried to kill it** — what the critic searched and what it found.
  Show the attacks that *failed*; that's the proof.
- **Problematization verdict** — assumption-challenging, contradiction-resolving,
  or incremental.
- **Bounds** — what was searched, what wasn't, and how confident that makes this.

When a gap rests on conflicting studies, show the **conflicting sentences and the
studies' characteristics** (design, sample) — not a count or a score. A tally of
"3 support / 1 contrasts" hides the thing that matters (a small study and a large
one don't cancel out), and automated contradiction labels are the least reliable
signal in the stack.

Write the audit to `.multilo/digests/gaps-<date>.md` with `Write` — every gap as
presented, plus the candidates that died and what killed them — and point the
user at it; it's the citeable artifact they can bring to a supervisor.

## When nothing survives

Say so plainly, and treat it as a real result rather than a failure: *"I proposed N
candidates and none survived — here's what killed each."* Then offer the useful next
moves: widen the focus, add papers to the library (the `find-papers` skill finds
them), or check the field if it was library-only. **Never soften a refusal into a weak gap to have something to show.** A
tool that can say no is the reason to trust it when it says yes.

## When NOT to use this skill

- Writing the **literature review / related-work** section → `literature-review`
  (it builds *toward* the gap; this skill *audits* the gap).
- A **single citation or fact lookup**, or summarizing **one** paper → just do it.
- **First-time project setup** → `research-project-setup`.
