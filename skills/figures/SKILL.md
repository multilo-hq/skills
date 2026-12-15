---
name: figures
description: "Use when the user wants a REAL figure from one of their library papers in a document ('add Figure 3 from Smith 2022', 'which figures do my papers have?'): lists the extracted figures and copies one in with a numbered caption. Not for a chart made from data."
license: Apache-2.0
allowed-tools: Read, Edit, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  default-state: user-invocable-only
  version: '1.0'
  icon: images
  keywords: figure, figures, library figure, insert figure, paper figure, diagram, chart from paper, panel, caption, reproduce figure
---

# Figures from the library

Multilo extracts the figures of every PDF in the project library in the
background. One script reads that index:
[`${CLAUDE_SKILL_DIR}/scripts/figures.py`](./scripts/figures.py), run with `Bash`.

| Task | Command |
|---|---|
| See what figures exist | `python "${CLAUDE_SKILL_DIR}/scripts/figures.py" list --project "${CLAUDE_PROJECT_DIR}" [--source "paper.pdf"] [--json]` |
| Copy one into a document | `python "${CLAUDE_SKILL_DIR}/scripts/figures.py" add --project "${CLAUDE_PROJECT_DIR}" --source "paper.pdf" --number 3 [--panel b] --doc "Drafts/chapter.md"` |

## Procedure

1. **List first.** Run `list` (with `--source` when the user named the paper)
   and pick the figure from its caption, type and page. Never guess a figure
   number, and never invent one: if nothing fits, say so.
2. **Add it.** Run `add` with the document's path (the open document's path is
   in the context). It copies the image into `<doc>.assets/` and prints two
   lines: the image link and a numbered `*Figure N: …*` caption.
3. **Place it with `Edit`** in the section the figure illustrates — read the
   outline, not the end of the document — and keep both lines together.
4. **Credit the source.** Say which paper it is from in the caption or the
   sentence that introduces it, and cite the paper where the text discusses
   it: `citeInsert {source: "<library file name>", anchor}`, so the citation
   carries the library's record of the paper, not one read off the figure.

To build something else from the figures (a Word file of them, a slide),
use `list --json`: each figure carries its `image` path. Do not `add` a
figure to a document just to get its file.

If `add` says the figure is already in the document, do not add it again.
If there is no figure index yet, tell the user the library's figures are
still being extracted (or that the library has no PDFs).
