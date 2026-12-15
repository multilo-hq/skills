# Searching and importing

A systematic search has to be repeatable. Save exactly what was run, where and
when, and bring in every result rather than the top of a ranked list.

## Build the query

1. Split the question into concept blocks (population, intervention, outcome).
   Leave out any concept abstracts rarely mention.
2. Within a block, join synonyms, spellings and subject headings with OR. Join
   blocks with AND. In PubMed, add MeSH alongside free text, for example
   `"Memory"[Mesh] OR memor*[tiab]`.
3. Test the query against papers the researcher already knows should be found.
   If it misses one, find out why and widen it.
4. Show the researcher the final query before running it.

## What each source can do

| Source | How | Notes |
|---|---|---|
| PubMed | `review.py search pubmed "QUERY"` | Full syntax, every page, reported total |
| Europe PMC | `review.py search europepmc "QUERY"` | No key. PubMed plus preprints, Agricola, patents and full-text matches in open-access papers. Field syntax: `TITLE_ABS:`, `TITLE:`, `MESH:`, `AUTH:`; years come from `--from`/`--to`. Overlaps PubMed heavily: `dedupe` removes the shared records by PMID and DOI |
| OpenAlex | `review.py search openalex "QUERY"` | Searches title and abstract; supports Boolean words in capitals; no subject headings, no truncation. Runs on Multilo's access while the researcher is signed in (a few credits, charged at cost); the researcher's own `OPENALEX_API_KEY` is used instead when set. With neither it stops and says OpenAlex was not searched |
| Scopus, Embase, Web of Science, CINAHL, PsycINFO, IEEE, ACM | Researcher exports RIS, nbib or CSV, then `review.py import` | These need the researcher's own access |
| ClinicalTrials.gov, other registers | Researcher exports, then `import … --kind register` | |
| Citation searching, websites | `import … --kind other` | Shown in the diagram's second column; assessed directly |

Do not use the `find-papers` skill's `search` command for the review's search: it
returns a capped, ranked sample, which is right for finding a few papers and wrong
here. Full texts come from `review.py run` (in the background), which uses the
same downloader for every report at once. Use the find-papers skill's `download`
only for a single paper the researcher asks about.

`review.py translate --to europepmc|openalex "PUBMED QUERY"` gives the PubMed
query in that database's syntax and lists every change (a MeSH heading searched as
words, a date tag moved to `--from`/`--to`, truncation removed). It never searches:
the researcher approves the translated query first, and the approved one is what
`search` records.

A review resting on PubMed, Europe PMC and OpenAlex alone is thin for most journals. Tell the
researcher which databases their field expects, and name any that were not
searched in the write-up.

## Importing

Pass the query and the total the database showed, so the script can catch a
partial export:

```bash
python3 review.py import scopus.ris --source Scopus --query "TITLE-ABS-KEY(...)" --reported 412 --date 2026-11-05
```

Run `dedupe` after the last import. It removes records with the same DOI, PMID or
title and year, and records why. It never removes near matches: it lists them in
`systematic-review/possible-duplicates.json` for the researcher.

A search too large to pull (over 20,000 results) is refused. Narrow the query.
