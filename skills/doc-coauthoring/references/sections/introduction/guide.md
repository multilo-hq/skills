<!-- Was the `introduction` skill; now part of doc-coauthoring. -->
# Introduction

This skill cites through `librarySearch`, `citeSuggest`, `citeVerify` and `citeInsert`, which load on demand: load them first with `ToolSearch` (`select:librarySearch,citeSuggest,citeVerify,citeInsert`).

An introduction wins the reader's attention and the reviewer's trust in a few
paragraphs — for many venues it is the section that most decides accept vs.
reject. Write it as a **funnel**: broad context → the specific problem → your
contribution. The reliable backbone is Swales' **CARS** model — three rhetorical
moves that recur across nearly every research article, mapping onto *The Craft of
Research*'s plainer grammar of **Context → Problem → Response**:

- **Move 1 — Establish the territory.** Situate the topic: why it matters, and the
  known background the reader needs.
- **Move 2 — Establish the niche.** Open the specific problem or gap your work
  addresses. This is the short hinge the whole introduction turns on.
- **Move 3 — Occupy the niche.** State what *this* work does — its aim and
  contribution — plus (if the field expects them) questions/hypotheses and a
  roadmap.

## The one rule that matters most

> **The aim/contribution goes at or near the END of the introduction, not the
> opening.** Opening a research paper with a bare "The purpose of this paper is…"
> is rare (under ~10% of published papers) and reads as flat. Build up to it.
>
> *Genre exception:* an **argumentative / humanities essay** is the opposite —
> put a one-sentence thesis early, usually at the end of the first paragraph. Know
> which genre you're writing before you place the main claim.

## Move by move

**Open (first sentences).** Start with the *narrowest true general statement* that
points at your subfield, or a genuinely relevant hook. **Never** open with a
dictionary definition, "Since the dawn of time…", or sweeping throat-clearing —
the first sentence must do real work. For broad multidisciplinary venues, keep the
opening comprehensible to a non-specialist.

**Territory (M1).** Claim centrality ("X is a growing problem in…") and give the
background that leads *toward* your gap — nothing more. Reviewing key prior work
belongs here, but keep it light: this is not a literature review (that is a
separate section). Cut any background that doesn't build to the aim.

**The niche (M2) — the pivot.** Usually **one sentence**. Signal it with
contrastive / negative language: *however, but, despite, yet* — or a negative
subject: *little research has…, few studies…, no work has…, X remains unclear /
inadequate / inconclusive.* Gaps are overwhelmingly built on *not* and *no*.

**Justify the gap — the single biggest differentiator.** Don't just *assert* a
gap; answer **"So what?"** A gap is only a research problem when *not* filling it
has a consequence. The best-documented weakness of real introductions is claiming
a gap without explaining why closing it matters. State the specific, contestable
problem and the cost of leaving it open; mediocre introductions bury or
over-generalize the stakes.

**Occupy (M3).** Close with an explicit aim/contribution — "This paper reports…",
"The aim of this study is…", "Here we show…". Then, if the field uses them:
research questions or hypotheses (specific, and for quantitative work
falsifiable), and a short roadmap / summary of contributions.

## It's a template, not a formula

CARS describes what introductions *usually* do — not a law. Move structure,
gap-obligatoriness, citation style, and roadmap use vary by discipline,
sub-discipline, and field maturity. Adapt:

- **The gap is sometimes optional.** Many published introductions go straight from
  territory to aim. There are four ways to build a niche — counter-claiming,
  indicating a gap, raising a question, or continuing a tradition — so don't force
  a "however" gap where the field builds its niche another way (e.g. an open
  problem in mathematics).
- **Roadmap / contribution list:** expected in much of STEM and the social
  sciences; often disfavored as heavy-handed in the humanities.
- **Citations:** humanities and social sciences cite more, and integrally (author
  in the sentence); natural sciences and engineering cite less, and
  parenthetically/numerically. Match the venue.
- **Voice & hedging:** hedging is a credibility tool, not weakness — state settled
  things firmly, qualify uncertain ones. Soft fields use more self-mention and
  stance; hard sciences favor an impersonal, evidence-saturated voice.

## Length, tense, and integrity

- **Keep it short.** ~3 paragraphs and under ~10–15% of the paper is a defensible
  default; the introduction is the most length-stable section. Follow the venue's
  guidance when it exists.
- **Tense:** simple present for established knowledge and the current state;
  present perfect for prior research and the gap ("studies have shown…, yet no
  work has…").
- **Never fabricate** a citation, statistic, or prior finding. Every attributed
  claim must come from a source you actually retrieved (`librarySearch`, the
  `find-papers` skill, or `Read`), cited as in Cited writing below so it resolves
  to a real source. Distinguish what the literature says from what you infer.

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

This SKILL.md is the working doctrine. For depth on one aspect, read the file:

| Focus | Read first |
|-------|-----------|
| The CARS moves, funnel, paragraph anatomy, length | `references/sections/introduction/moves-and-structure.md` |
| Openings, hooks, first-sentence anti-patterns | `references/sections/introduction/openings.md` |
| Gap signals, the "So what?", contribution & roadmap placement | `references/sections/introduction/gap-and-contribution.md` |
| Tense, hedging, stance, citation density, discipline & genre variation | `references/sections/introduction/style-and-variation.md` |
| The sources this doctrine is grounded in | `references/sections/introduction/evidence-base.md` |

## When NOT to use this guide

- The **literature review / related-work** section → the `literature-review` skill.
  Keep prior-work mentions in the introduction light and pointed at the gap.
- A stand-alone **abstract** → `references/sections/abstract/guide.md`; first-time **project setup** → the optional `/research-project-setup` skill.

Each reference file is independent — add discipline-specific depth to the matching
file without bloating this always-loaded body. Keep SKILL.md lean.
