---
name: zotero
description: "Use when the user mentions Zotero or their reference manager, or imports a .bib, .ris or CSL-JSON file ('search my Zotero', 'export my collection as BibTeX', 'import my Zotero PDFs', 'import refs.bib into my library'). Works with the Zotero desktop app on this computer; importing a file does not need Zotero."
license: Apache-2.0
allowed-tools: Read, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  default-state: user-invocable-only
  version: '1.0'
  icon: library
  keywords: zotero, reference manager, references, bibliography, bibtex, bib, ris, csl json, citations, import references, export bibtex, collection, my library
---

# Zotero and reference files

Everything goes through [`${CLAUDE_SKILL_DIR}/scripts/zotero.py`](./scripts/zotero.py), run with
`Bash` as `python "${CLAUDE_SKILL_DIR}/scripts/zotero.py" …` — that is this
skill's folder, so it works from the project folder. It
talks only to the Zotero app on this computer, through Zotero's own local API,
except `import-file`, which only reads the file and never needs Zotero.

| Task | Command |
|---|---|
| Is Zotero reachable? (first, except for `import-file`) | `python "${CLAUDE_SKILL_DIR}/scripts/zotero.py" status` |
| Collections | `python "${CLAUDE_SKILL_DIR}/scripts/zotero.py" collections` |
| Search | `python "${CLAUDE_SKILL_DIR}/scripts/zotero.py" search "QUERY" [--collection KEY] [--everything]` |
| Export | `python "${CLAUDE_SKILL_DIR}/scripts/zotero.py" export [--collection KEY] --format bibtex --out refs.bib` |
| Full text Zotero indexed | `python "${CLAUDE_SKILL_DIR}/scripts/zotero.py" fulltext ITEM_KEY --out paper.txt` |
| Into the project library | `python "${CLAUDE_SKILL_DIR}/scripts/zotero.py" import [--collection KEY \| --items K1,K2] [--pdfs] --yes` |
| A .bib / .ris / CSL-JSON file into the library | `python "${CLAUDE_SKILL_DIR}/scripts/zotero.py" import-file refs.bib --yes` |

## Rules

- **Importing a reference file needs no Zotero.** For a `.bib`, `.ris` or
  CSL-JSON file, go straight to `import-file`: do not run `status`, and do not
  tell the user to start Zotero.
- **Otherwise start with `status`.** If Zotero is not reachable, tell the user
  what it says: Zotero 7 or later must be running, with Settings → Advanced →
  "Allow other applications on this computer to communicate with Zotero" on. Do
  not try other ways in.
- **Reading is free; writing asks.** `search`, `collections`, `export` and
  `fulltext` only read. `import` writes into the project's `library/` — first
  show the user what would come across (a search, or a collection's size), ask,
  and only then pass `--yes`. `import-file` writes there too, but a user who
  named the file and asked to import it has already said yes: pass `--yes` and
  report how many references came across. If they did not name it, ask first.
- **Full text only when asked** — it can be long; use `--out` and `Read` it.
- **Exports go where the user wants them** (`--out`), usually the project
  folder — the user's Zotero is never changed.

## What an import makes

A Markdown bibliography in `library/` (`Zotero library.md`, or `--name`), which
Multilo indexes: the references show up in the library and in `librarySearch`
shortly, ready to cite. With `--pdfs`, the PDFs attached to those items are
copied into `library/` too. A `.bib`, `.ris` or CSL-JSON export from any
reference manager (EndNote, Mendeley, Papers) goes the same way with
`import-file`.
