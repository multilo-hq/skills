#!/usr/bin/env python3
"""Real figures from the papers in the project library.

Multilo extracts each library PDF's figures in the background into
`<project>/.multilo/figures/`:

    index.json              {"sources": {"<library name>": {"key": "<folder>", ...}}}
    excluded.json           names the user excluded from AI (never shown)
    <folder>/manifest.json  {"figures": [{"number", "kind", "caption", "page",
                              "text", "data", "digest", "file", "panels": [...]}]}
    <folder>/<image files>

Commands:
    figures.py list [--source NAME] [--json] [--project DIR]
    figures.py add --source NAME --number N [--panel L] --doc DOC.md [--project DIR]

`add` copies the image into the document's `<doc>.assets/` folder (as the
app's own image import does) and prints the Markdown to put where the figure
belongs, with a numbered caption. It never edits the document.
"""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote, unquote


def fail(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        fail(f"Could not read {path}: {e}")


def fig_dir(project):
    return os.path.join(project, ".multilo", "figures")


def load_figures(project, source=None):
    """[(source, entry_folder, figure_dict)] in library-name, then figure order."""
    root = fig_dir(project)
    index = load_json(os.path.join(root, "index.json"))
    if not index or not isinstance(index.get("sources"), dict):
        fail("No figure index in this project yet. Multilo extracts figures from the "
             "library's PDFs in the background (see its status in the library), so it "
             "may still be building — or the library has no PDFs. Say so to the user; "
             "do not invent a figure.")
    if not index["sources"]:
        fail("The figure index is empty: the library has no PDFs with figures, or its "
             "papers are excluded from AI. Say so to the user; do not invent a figure.")
    excluded = set(map(str, load_json(os.path.join(root, "excluded.json")) or []))
    names = sorted(index["sources"])
    if source:
        if source in excluded or source not in index["sources"]:
            known = ", ".join(n for n in names if n not in excluded) or "none"
            fail(f'No figures indexed for "{source}". Library papers with figures: {known}.')
        names = [source]
    out = []
    for name in names:
        if name in excluded:
            continue
        key = str(index["sources"][name].get("key") or "")
        if not key or "/" in key or "\\" in key or key.startswith("."):
            continue
        manifest = load_json(os.path.join(root, key, "manifest.json")) or {}
        figs = manifest.get("figures") or []
        for f in sorted(figs, key=lambda x: (int(x.get("number") or 0), str(x.get("file") or ""))):
            out.append((name, os.path.join(root, key), f))
    return out


def card(name, f, folder=None):
    """A figure as text. With `folder`, also the image files' paths: a script
    that builds something else from the figures (a Word file of them) reads
    them where they are, instead of `add`-ing them into a document."""
    out = {
        "source": name,
        "number": f.get("number"),
        "kind": f.get("kind"),
        "page": f.get("page"),
        "caption": f.get("caption") or "",
        "digest": (f.get("digest") or {}).get("summary") if isinstance(f.get("digest"), dict) else f.get("digest"),
        "data": f.get("data"),
        "panels": [{"label": p.get("label"), "caption": p.get("caption") or ""} for p in (f.get("panels") or [])],
    }
    if folder:
        out["image"] = os.path.join(folder, str(f.get("file") or ""))
        for p, src in zip(out["panels"], f.get("panels") or []):
            p["image"] = os.path.join(folder, str(src.get("file") or ""))
    return out


def cmd_list(a):
    figs = load_figures(figure_home(a.project), a.source)
    cards = [card(n, f, d if a.json else None) for n, d, f in figs]
    if a.json:
        print(json.dumps({"figures": cards, "count": len(cards)}, ensure_ascii=False, indent=1))
        return
    if not cards:
        print("The figure index has no figures" + (f" for {a.source}." if a.source else "."))
        return
    print(f"{len(cards)} figure{'s' if len(cards) != 1 else ''} from the library:\n")
    for c in cards:
        head = f'{c["source"]} — Figure {c["number"]}'
        bits = [b for b in (c["kind"], f'p. {c["page"]}' if c["page"] else None) if b]
        print(head + (f' ({", ".join(bits)})' if bits else "") + ":")
        print("  " + (caption_text(c["caption"]) if c["caption"].strip() else "(no caption)"))
        if c["digest"]:
            print("  looks like: " + " ".join(str(c["digest"]).split()))
        if c["panels"]:
            print("  panels: " + ", ".join(str(p["label"]) for p in c["panels"]))
        if c["data"]:
            print("  chart data: extracted (see --json)")
    print('\nAdd one with: figures.py add --source NAME --number N [--panel L] --doc DOC.md')


def next_figure_number(md):
    """One past the highest "Figure N" already in the document (caption or alt)."""
    nums = [int(m) for m in re.findall(r"(?:^|\n|!\[)\s*[*_]{0,2}\s*Figure\s+(\d+)\b", md, flags=re.I)]
    return (max(nums) if nums else 0) + 1


# A period after these is not the end of a sentence.
_ABBREV = re.compile(r"(?:\bet al|\b(?:fig|figs|eq|eqs|ref|refs|vs|ca|approx|cf|resp|no|sp|spp|st|dr|e\.g|i\.e)|\b[A-Z])$", re.I)
# A sentence that is still part of the legend, not the paper's body text.
_LEGEND = re.compile(r"^(?:\(?[a-z]\)|\([A-Z]\)|[A-Z]\)|panel|inset|error bars?|bars? (?:show|represent|indicate)|"
                     r"data (?:are|show)|values (?:are|show)|scale bar|n\s*=|mean|means|symbols?|lines? (?:show|represent)|"
                     r"dashed|solid|asterisks?|\*|different letters|source:|adapted|reproduced|modified from)", re.I)


def figure_sentences(text):
    """The caption's own sentence(s): the first sentence, plus what follows it
    only while that is still legend (panel labels, error bars, n = …). The
    extractor reads lines until a paragraph gap, so a caption can run on into
    the paper's body text."""
    out, start, i = [], 0, 0
    while i < len(text):
        ch = text[i]
        if ch in ".!?" and (i + 1 == len(text) or text[i + 1] == " "):
            head = text[start:i]
            if not (ch == "." and (_ABBREV.search(head) or re.search(r"\d$", head) and i + 2 < len(text) and text[i + 2].isdigit())):
                sentence = text[start:i + 1].strip()
                if out and not _LEGEND.match(sentence):
                    break
                out.append(sentence)
                start = i + 1
        i += 1
    else:
        tail = text[start:].strip()
        if tail and (not out or _LEGEND.match(tail)):
            out.append(tail)
    return " ".join(out).strip()


def caption_text(caption):
    c = " ".join(str(caption or "").split())
    c = re.sub(r"^\**\s*(?:fig(?:ure)?|table)\.?\s*\d*[a-z]?\s*[:.\-–|]?\s*", "", c, flags=re.I).strip() or c
    c = figure_sentences(c) or c
    if len(c) > 400:
        c = c[:400].rsplit(" ", 1)[0] + "…"
    if not c:
        return "Figure from the source paper."
    return c if re.search(r"[.!?…]$", c) else c + "."


def same_bytes(a, b):
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def cmd_add(a):
    doc = os.path.abspath(os.path.join(a.project, a.doc)) if not os.path.isabs(a.doc) else a.doc
    if not re.search(r"\.(?:scholar\.)?md$", doc, flags=re.I):
        fail("The document must be a Markdown (.md) file: it keeps its images in a <doc>.assets/ folder.")
    if not os.path.isfile(doc):
        fail(f"{a.doc} is not on disk. Save the document first, then add the figure.")
    figs = load_figures(figure_home(a.project), a.source)
    want = str(a.number).strip()
    match = [(n, d, f) for n, d, f in figs if str(f.get("number")) == want]
    if not match:
        fail(f"No Figure {want} in {a.source}. Run `figures.py list --source \"{a.source}\"` to see its figures.")
    name, folder, f = match[0]
    file, caption = f.get("file"), f.get("caption")
    if a.panel:
        p = next((p for p in (f.get("panels") or []) if str(p.get("label", "")).lower() == a.panel.lower()), None)
        if not p:
            labels = ", ".join(str(p.get("label")) for p in (f.get("panels") or [])) or "none"
            fail(f'Figure {want} has no panel "{a.panel}" (panels: {labels}).')
        file, caption = p.get("file"), p.get("caption") or caption
    src = os.path.join(folder, str(file or ""))
    if not file or not os.path.isfile(src):
        fail("That figure has no image file on disk yet; the figure index may still be building.")

    with open(doc, encoding="utf-8") as fh:
        md = fh.read()
    doc_dir = os.path.dirname(doc)
    stem = re.sub(r"\.(?:scholar\.)?md$", "", os.path.basename(doc), flags=re.I)
    assets_name = stem + ".assets"
    assets = os.path.join(doc_dir, assets_name)

    # Already in the document? (a link to an asset with the same bytes)
    for link in re.findall(r"!\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?", md):
        target = os.path.join(doc_dir, unquote(link))
        if os.path.isfile(target) and same_bytes(target, src):
            print(f"Figure {want}{' panel ' + a.panel if a.panel else ''} of {name} is already in the document "
                  f"({link}). Do not add it again; refer to it in the text instead.")
            return

    os.makedirs(assets, exist_ok=True)
    ext = (os.path.splitext(src)[1] or ".png").lower()
    base = re.sub(r"[^A-Za-z0-9._-]", "_", f"{os.path.splitext(os.path.basename(name))[0]}-fig{want}{a.panel or ''}")[:60] or "figure"
    n, fname = 0, base + ext
    while os.path.exists(os.path.join(assets, fname)):
        n += 1
        fname = f"{base}-{n}{ext}"
    shutil.copyfile(src, os.path.join(assets, fname))

    rel = "/".join(quote(s) for s in (assets_name, fname))
    num = next_figure_number(md)
    alt = f"Figure {want}{a.panel or ''} from {name}".replace("[", "(").replace("]", ")")
    print(f"Copied Figure {want}{' panel ' + a.panel if a.panel else ''} of {name} to "
          f"{os.path.relpath(os.path.join(assets, fname), a.project)}.")
    print("Add this with Edit in the section the figure illustrates (not at the end of the document), "
          "then cite the source paper in the caption or the text:\n")
    print(f"![{alt}]({rel})")
    print(f"*Figure {num}: {caption_text(caption)}*")


def figure_home(project):
    """Where the figure index lives: the project itself or, in a git worktree
    with no index of its own, the project the worktree was made from (the
    library and its figures stay there; documents are the worktree's)."""
    if os.path.isfile(os.path.join(fig_dir(project), "index.json")):
        return project
    git = Path(project) / ".git"
    if git.is_file():
        try:
            line = git.read_text(encoding="utf-8").strip()
            gitdir = Path(line.split(":", 1)[1].strip()) if line.startswith("gitdir:") else None
            if gitdir and gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
                root = str(gitdir.parent.parent.parent)
                if os.path.isfile(os.path.join(fig_dir(root), "index.json")):
                    return root
        except (OSError, IndexError):
            pass
    return project


def main():
    ap = argparse.ArgumentParser(description="Real figures from the project library's papers.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("list", "add"):
        p = sub.add_parser(name)
        p.add_argument("--project", default=os.getcwd(), help="the project folder (default: the current folder)")
        p.add_argument("--source", help="a library file name, as `list` shows it")
    sub.choices["list"].add_argument("--json", action="store_true")
    add = sub.choices["add"]
    add.add_argument("--number", required=True)
    add.add_argument("--panel")
    add.add_argument("--doc", required=True, help="the Markdown document (absolute or project-relative)")
    a = ap.parse_args()
    a.project = os.path.abspath(a.project)
    if a.cmd == "add" and not a.source:
        fail("--source is required: the library file name the figure is from.")
    (cmd_list if a.cmd == "list" else cmd_add)(a)


if __name__ == "__main__":
    main()
