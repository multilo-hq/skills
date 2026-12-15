---
name: research-project-setup
description: "Use when the user is STARTING a new paper, thesis, review, grant proposal or report and wants it set up ('start a new paper', 'set up my thesis', 'configure this project for IEEE'): research config, venue preset and the section skeleton. Not for writing one section."
license: Apache-2.0
allowed-tools: Read, Write, Edit, Glob
metadata:
  default-state: user-invocable-only
  version: '2.0'
  icon: folder-plus
  keywords: new project, start paper, set up thesis, dissertation, literature review, survey, grant proposal, technical report, venue, journal, IEEE, Nature, ACM, output style, scaffold, project setup
---

# Research project setup

Get a new research deliverable set up the way a careful researcher would: the
project's voice + integrity rules in place, the output styled for the target
venue, a section skeleton laid out, and the right skills pointed to. This is
configuration, not code scaffolding — Multilo projects are created blank, so adapt
to what's already here rather than imposing a rigid template.

## When to use
- The user is beginning a paper, thesis, literature review, grant, or report
- They name a target venue ("set this up for IEEE / Nature / a thesis")
- They say "set up my project" / "help me start"

## When NOT to use
- Writing or revising one section of an existing draft → use the matching writing
  skill (`literature-review`, `results-table`, etc.)
- Adding a single source, or general Q&A → no setup needed

## Step 1 — Determine the deliverable

Ask only if it's unclear; otherwise infer from what the user said and proceed.
Pick the matching section below. The deliverable decides the **output-style preset**
and the **section skeleton**.

## Step 2 — Shared setup (every deliverable)

1. **Scaffold the research config.** For each of the three starters in
   [`./templates/`](./templates/) — `voice.md`, `integrity.md`,
   `output-style.md` — check whether `.multilo/<file>` already exists in the
   project; only if it does not, `Read` the template and `Write` it there. Never
   overwrite an existing one. Integrity rules apply even if untouched.
2. **Set the venue preset.** Edit `.multilo/output-style.md` and uncomment the
   `preset:` line to the value in the deliverable section below. Valid presets:
   `nature`, `ieee`, `acm`, `thesis`, `grant`, `review`, `plain`.
3. **Capture the author's voice (optional but high-value).** If the user has prior
   writing, the `voice` skill builds `voice.md` from it so drafts sound like them.
   Otherwise tell them to fill in `voice.md` (especially the sample).
4. **Project-wide rules (optional).** If the user states must-follow conventions
   (terminology, citation style quirks, things to never do), write them to
   `.multilo/AGENTS.md` so they apply to all AI work here.

Then lay out the skeleton (Step 3) and tell the user which skills to use (Step 4).

## Step 3 — Section skeletons by deliverable

Create the headings in the draft document (open or create it first, then use the
editor write tools). Keep it a skeleton — empty sections with a one-line note,
not generated prose. The user fills it, or invokes a writing skill per section.

### Empirical paper (journal / conference)
- **Preset:** `ieee` (engineering/CS conference/journal), `nature` (science
  journal), or `acm` (ACM venue). Ask which venue if unsure.
- **Skeleton (IMRaD):** Abstract · Introduction · Related Work · Methods ·
  Results · Discussion · Conclusion · References.

### Thesis / dissertation
- **Preset:** `thesis`.
- **Skeleton:** Abstract · Introduction · Literature Review · Methodology ·
  Results (often per study/chapter) · Discussion · Conclusion · References ·
  Appendices. Long-form — consider one document per chapter.

### Literature review / survey
- **Preset:** `review`.
- **Skeleton:** Abstract · Introduction (scope + questions) · Methods (search
  strategy, for systematic reviews) · Thematic sections (by idea, not by paper) ·
  Synthesis / Open problems · Conclusion · References.

### Grant proposal
- **Preset:** `grant`.
- **Skeleton:** Specific Aims / Summary · Background & Significance · Innovation ·
  Approach / Methods · Feasibility & Preliminary Data · Timeline · Broader
  Impacts · Budget Justification · References.

### Technical report
- **Preset:** `plain` (or the sponsor's style if specified).
- **Skeleton:** Executive Summary · Introduction · Methods/Approach · Findings ·
  Recommendations · Conclusion · Appendices · References.

## Step 4 — Point to the right skills

After setup, tell the user which built-in skills to lean on while writing — they
load on demand via `Skill`:
- `literature-review` — the literature review / related work / background: full
  method (scope, search, screen, appraise, synthesize, structure)
- `results-table` — summary/results tables from data
- `figure-from-data` — figures/charts from CSV/Excel
- `reviewer-response` — point-by-point reply to peer review (later stage)

## Folder organization

Multilo projects already provide sensible folders (Library, Drafts, Results,
References, Figures, …). Use them — add the sources to the Library, keep drafts in
Drafts, generated figures/tables with Results. Don't invent a parallel structure;
adapt to what the project already has.

## Notes
- Idempotent and non-destructive: existing config files are never overwritten,
  and the skeleton adds headings without deleting the user's content.
- Don't generate full prose during setup — lay the structure, then let the user
  (or a per-section writing skill) fill it.
