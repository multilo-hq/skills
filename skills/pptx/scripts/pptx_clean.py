"""pptx_clean.py — remove what an edited deck no longer uses.

    python pptx_clean.py DIR [--dry-run]

DIR is the folder office_unpack.py made. Removing a slide from the show (its
<p:sldId> in ppt/presentation.xml) leaves the slide file, its notes, and any
images, charts or media only it used still inside the file. This removes them:

  1. a slide not in the show loses its relationship in presentation.xml.rels;
  2. then every part nothing reaches any more — followed from the package root
     through every relationship — is deleted, with its own relationships and
     its [Content_Types].xml entry.

Nothing a remaining slide, layout, master, theme or property part points to
is touched. --dry-run lists what would go. Then: python office_pack.py DIR OUT.pptx
"""

import argparse
import os
import sys

from office_unpack import lxml

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"


def rels_of(part):
    d, f = os.path.split(part)
    return f"{d}/_rels/{f}.rels" if d else f"_rels/{f}.rels"


def resolve(part, target):
    if target.startswith("/"):
        return target.lstrip("/")
    return os.path.normpath(os.path.join(os.path.dirname(part), target)).replace("\\", "/")


def main():
    ap = argparse.ArgumentParser(description="Remove parts an edited .pptx no longer uses.")
    ap.add_argument("dir")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    etree = lxml()
    root = a.dir
    p = lambda part: os.path.join(root, *part.split("/"))  # noqa: E731
    parse = lambda part: etree.parse(p(part), etree.XMLParser(remove_blank_text=False))  # noqa: E731
    if not os.path.exists(p("ppt/presentation.xml")):
        print(f"FAILED: {root} is not an unpacked .pptx (no ppt/presentation.xml). Run office_unpack.py first.")
        sys.exit(1)

    # 1. Slides that are not in the show lose their relationship.
    pres = parse("ppt/presentation.xml")
    lst = pres.getroot().find(f"{{{P}}}sldIdLst")
    shown = {s.get(f"{{{R}}}id") for s in (lst if lst is not None else [])}
    prels_part = "ppt/_rels/presentation.xml.rels"
    prels = parse(prels_part)
    dropped_slides = []
    for r in list(prels.getroot()):
        if r.get("Type", "").endswith("/slide") and r.get("Id") not in shown:
            dropped_slides.append(resolve("ppt/presentation.xml", r.get("Target")))
            prels.getroot().remove(r)

    # 2. Everything still reachable from the package root.
    reach, todo = set(), ["_rels/.rels"]
    removed_rels = {prels_part: prels}

    def rels_tree(rp):
        return removed_rels[rp] if rp in removed_rels else parse(rp)

    reach.add("[Content_Types].xml")
    seen_rels = set()
    while todo:
        rp = todo.pop()
        if rp in seen_rels or not os.path.exists(p(rp)):
            continue
        seen_rels.add(rp)
        owner = "" if rp == "_rels/.rels" else rp.replace("/_rels/", "/")[: -len(".rels")]
        for r in rels_tree(rp).getroot():
            if r.get("TargetMode") == "External":
                continue
            tp = resolve(owner, r.get("Target")) if owner else r.get("Target").lstrip("/")
            if tp in reach:
                continue
            reach.add(tp)
            todo.append(rels_of(tp))
    all_parts = []
    for d, _, files in os.walk(root):
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), root).replace("\\", "/")
            if rel.startswith(".") or "/_rels/" in f"/{rel}" or rel == ".office-pack.json":
                continue
            all_parts.append(rel)
    gone = sorted(x for x in all_parts if x not in reach)
    if not gone and not dropped_slides:
        print("CLEAN: nothing unused in this deck.")
        return
    for g in gone:
        print(f"  {'would remove' if a.dry_run else 'removed'} {g}")
    if a.dry_run:
        print(f"DRY RUN: {len(gone)} unused part(s) would be removed.")
        return
    ct = parse("[Content_Types].xml")
    for g in gone:
        os.remove(p(g))
        if os.path.exists(p(rels_of(g))):
            os.remove(p(rels_of(g)))
        for o in list(ct.getroot()):
            if o.get("PartName") == f"/{g}":
                ct.getroot().remove(o)
    for part, tree in (("[Content_Types].xml", ct), (prels_part, prels)):
        tree.write(p(part), xml_declaration=True, encoding="UTF-8", standalone=True)
    print(f"CLEANED: removed {len(gone)} unused part(s) ({len(dropped_slides)} slide(s) no longer in the show). "
          "Rebuild with office_pack.py.")


if __name__ == "__main__":
    main()
