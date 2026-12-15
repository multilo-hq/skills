# Phase 2 — Build the search

The goal is a search that finds the *relevant* literature without drowning in
noise, and — for systematic reviews — one someone else could reproduce. A weak
search is the most common hidden failure: an incomplete search from poor keywords
produces **search bias** and a review that misses the very work it should engage.

## From question to search terms

1. **Break the question into concepts** (usually 2–4). For "transformer models
   for clinical note summarization," the concepts are {transformers} AND
   {clinical notes} AND {summarization}.
2. **List synonyms and variants per concept** — the literature won't all use the
   user's words. transformers → "attention model", BERT, GPT, "large language
   model", LLM. Include British/American spellings, plurals, acronyms + expansions.
3. **Add subject headings** where the database has them (MeSH in PubMed, thesaurus
   terms elsewhere) — they catch papers regardless of author wording.

## Combine with Boolean operators

- **OR** *within* a concept — widen: `(transformer OR BERT OR "large language model")`
- **AND** *between* concepts — narrow: `(transformers) AND (clinical notes) AND (summarization)`
- **NOT** to exclude — use sparingly; it silently drops relevant papers.
- **Phrase quotes** `"clinical note"` for exact phrases; **truncation** `summar*`
  to catch summary/summarize/summarization.

Build the full string as: `(concept1 synonyms) AND (concept2 synonyms) AND …`.

## Search breadth, not one database

- **Use several databases** — each indexes different venues and has its own
  thesaurus, so a strategy must be adapted per database, not copy-pasted. In
  Multilo, the `find-papers` skill queries real indexed sources (OpenAlex,
  Crossref, PubMed, arXiv); supplement with the
  domain's major databases (PubMed, IEEE Xplore, ACM DL, Scopus, Web of Science,
  Google Scholar as a cross-check).
- **Snowball / citation-chain** from the strongest hits — this catches what
  keywords miss:
  - *Backward* — mine the reference lists of key papers for earlier foundational work.
  - *Forward* — find papers that *cite* a key paper for newer developments.
  - Seminal papers and recent reviews are the best snowball seeds.
  - Run it with the `find-papers` skill: `literature.py references 'DOI'` for
    backward snowballing (what a seed builds on) and `literature.py citations
    'DOI' --sort recent` for forward snowballing (later work citing it). Screen
    each list like a database search and record the seed DOIs in the search log.
  - Before the synthesis, run `literature.py retractions --file <the review's
    references or .bib>` and drop or flag any retracted source.

## It's iterative

Expect several rounds. Run the search, scan the top results: too many irrelevant
hits → tighten (more AND, fewer synonyms); too few → loosen (more OR, broader
terms, another database). Stop when new searches mostly return papers you've
already seen (saturation).

## Record it (mandatory for systematic; good practice always)

Log, per database: the exact search string, the date, and the number of hits.
For systematic reviews this becomes the Methods section and feeds the PRISMA
identification count. Even for narrative reviews, a saved record lets you re-run
and defend coverage later.

## Never fabricate

The `find-papers` skill returns real indexed papers — use it to *verify* every source exists.
Do not invent plausible-looking titles, authors, or DOIs to fill a perceived gap.
A real gap in the literature is a finding; a fabricated citation is misconduct.
