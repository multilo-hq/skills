# Writing a whole review: a chapter of the length asked for

Read this when the user wants a whole literature review, chapter or review
article ("write my literature review", "a 20-page review on X", "2,500 words
on previous studies and the gap"), not one paragraph or a revision.

A single reply is a few pages at most. So a whole review is written **into a
file, one section per step**, against a word target that is checked as you
go. The length comes from the work, not from one long answer. Never paste the
review into the chat.

## 1. Settle the brief from what the user wrote

Take what the user already said: length ("20 pages" ≈ 6,000 words at about
300 words a page; "2,500 words"), topic, papers, citation style, sections, and
any required format.

- **Length not given:** use 3,000 words for a thesis or article chapter, or
  1,500 for a section of a paper. Say so in one line ("I'll aim for about
  3,000 words; tell me if you need more") and start. Don't ask.
- **Citation style not given:** use the document's or project's style, else
  the one their field uses most (numbered for medicine and engineering, APA
  for the social sciences). Say which.
- **Ask with `AskUserQuestion` only when something important can't be
  inferred.** The usual case: there are no papers in the library, the request
  names none, and it is unclear whether to search for new ones. One question,
  never a form.

## 2. Papers first

- **The user's papers:** `librarySearch`, then the corpus cards ("The corpus"
  in SKILL.md). Card every paper the review will lean on, so each section is
  written from the cards rather than by re-reading every PDF.
- **Finding new papers:** use the `find-papers` skill. Save each one to the
  library with its `download` command, then check that the files are really in
  `library/`. Never say papers were saved without having seen them there.
- **A paper with no free copy (paywalled):** keep it. `literature.py fetch`
  gives its record and abstract. You may cite it for what the abstract states
  and nothing more: no numbers, methods or details the abstract does not give.
  Note it as "abstract only" and write mainly from the full texts you have.
- **A topic with very few papers:** say how many you found and write the
  review the evidence supports. Never pad with invented or unread sources.

## 3. Outline with word targets

From the cards, find the themes (`references/synthesis.md`), then write the
skeleton into a new, named Markdown draft in the project's Drafts folder (or
wherever the user's documents live). Never put it into `$activeFile` or an
unsaved "untitled" tab: it has no file on disk, so the work is lost if the tab
is closed. Use `Write`, one heading per section, with the word
targets in the front matter, keyed by the exact heading text:

    ---
    targets:
      Introduction: 350
      <Theme 1, named as an idea>: 700
      ...
      Gaps and directions: 400
      Conclusion: 250
    ---
    # Literature review: <topic>
    ## Introduction
    ## <Theme 1, named as an idea>
    ...
    ## Gaps and directions
    ## Conclusion
    ## References

The targets add up to the whole length. Give the themes the most words, and
keep the introduction and conclusion short. The editor and the exported
document don't show the front matter. Never put targets in the body as HTML
comments: the editor shows those as code.

## 4. One section per step

Write one section, then stop and check it before the next:

1. Write the section under its heading with `Edit`: synthesis by theme, every
   claim cited through the Cited writing steps in SKILL.md.
2. Count the words:
   `python "${CLAUDE_SKILL_DIR}/scripts/wordcount.py" DRAFT.md`. It reports
   each section against its target and `next`, the first section still under
   90% of its target.
3. Carry on with `next`. When a section comes out short, add substance (a
   contrasting study, a method comparison, what the evidence leaves open), not
   filler.

Tell the user in one line per section where you are ("Theme 2 of 4 done, about
1,700 of 3,000 words").

## 5. Finish

- When `wordcount.py` says `"done": true`, read the whole draft once for flow,
  repetition and contradictions, and fix what you find.
- A review written as an article with an Abstract: the Abstract summarises the
  review and cites nothing; `wordcount.py`'s `abstractCitations` must be empty.
- The reference list comes from `citeInsert`, in the document's style. Never
  type one by hand.
- **Word file:** if the user asked for Word (or the project's documents are
  Word), convert the finished draft with the `docx` skill.
- **Reply:** a short summary, the real word count, how many sources it cites,
  and the file. End with the file's path on its own line so it shows as a file
  card. Then list the papers you could only use abstracts for, with their DOI
  links. "Download these through your library and add them to library/, and I'll
  use the full texts" is the next step to offer.

## If it stops partway

The draft is saved after every section. When the user says "continue" (or the
run stopped for credits), run `wordcount.py`: `next` is where to pick up.
Never start over.
