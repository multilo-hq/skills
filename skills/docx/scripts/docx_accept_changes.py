"""docx_accept_changes.py — accept (or reject) the tracked changes in an unpacked .docx.

    python docx_accept_changes.py DIR [--reject] [--author NAME]

DIR is the folder office_unpack.py made. Afterwards the document reads as it
would after Word's "Accept All Changes": insertions become plain text,
deletions are gone, moved text stays only where it was moved TO, formatting
changes keep the new formatting, a deleted paragraph mark joins its paragraph
to the next one (a paragraph left with nothing in it goes altogether, so no
empty line or empty bullet is left behind), and a deleted table row is
removed.

--reject is Word's "Reject All Changes": insertions are gone, deleted text
comes back, moved text stays where it was moved FROM, formatting changes go
back to the old formatting, an inserted paragraph mark is undone, an inserted
table row is removed.

--author NAME does it only for that reviewer's changes (Word's "Reviewers"
filter); the others' stay tracked.

The body, headers, footers, footnotes, endnotes and comments are all done.
Tracking itself is left as the author set it. Then: python office_pack.py DIR OUT.docx
"""

import os
import re
import sys

from office_unpack import lxml

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PARTS = re.compile(r"^(document|header\d*|footer\d*|footnotes|endnotes|comments)\.xml$")
# Elements that RECORD a property change: the current state is beside them,
# the old state inside. Accepting drops the record; rejecting puts the old
# state back. The value is what of the current properties stays (and where
# the old ones go: before those, or after them).
RECORDS = {
    "rPrChange": ((), "after"),            # in a run's or a paragraph mark's rPr (its ins/del marks stay first)
    "pPrChange": (("rPr", "sectPr"), "before"),
    "sectPrChange": (("headerReference", "footerReference"), "after"),
    "tblPrChange": ((), "before"),
    "tblPrExChange": ((), "before"),
    "trPrChange": (("ins", "del"), "before"),
    "tcPrChange": (("cellIns", "cellDel", "cellMerge"), "before"),
    "tblGridChange": ((), "before"),
}
MARKS = ("ins", "del", "moveFrom", "moveTo")  # in a paragraph mark's rPr, kept on reject
# Marks on a paragraph mark or a table row, handled with those, not as text.
MARK_HOLDERS = ("rPr", "trPr", "tcPr")
CELLS = ("cellIns", "cellDel", "cellMerge", "numberingChange")
RANGE_MARKS = ("moveFromRangeStart", "moveFromRangeEnd", "moveToRangeStart", "moveToRangeEnd",
               "customXmlInsRangeStart", "customXmlInsRangeEnd", "customXmlDelRangeStart", "customXmlDelRangeEnd",
               "customXmlMoveFromRangeStart", "customXmlMoveFromRangeEnd", "customXmlMoveToRangeStart", "customXmlMoveToRangeEnd")
# What a run can hold that a reader sees (or that must survive with the text).
CONTENT = ("t", "tab", "br", "cr", "drawing", "pict", "object", "sym", "noBreakHyphen", "softHyphen",
           "fldChar", "instrText", "footnoteReference", "endnoteReference", "commentReference", "ptab",
           "pgNum", "separator", "continuationSeparator", "footnoteRef", "endnoteRef", "annotationRef")


def q(tag):
    return f"{{{W}}}{tag}"


def local(el):
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def unwrap(el):
    """Replace an element by its children, in place."""
    parent = el.getparent()
    i = parent.index(el)
    for child in list(el):
        parent.insert(i, child)
        i += 1
    parent.remove(el)


def remove(el):
    el.getparent().remove(el)


def has_content(p):
    for r in p.iter(q("r")):
        if next(r.iterancestors(q("p")), None) is p and any(local(c) in CONTENT for c in r):
            return True
    return False


SKIP = ("bookmarkStart", "bookmarkEnd", "commentRangeStart", "commentRangeEnd", "proofErr", "permStart", "permEnd")


def next_block(p):
    nxt = p.getnext()
    while nxt is not None and local(nxt) in SKIP:
        nxt = nxt.getnext()
    return None if nxt is None or local(nxt) == "sectPr" else nxt


def join(p, n):
    """p and the paragraph after it lose the mark between them. A paragraph
    left with nothing to show just goes (its bookmarks and comment marks move
    on), so no empty line or bullet stays; otherwise the next paragraph's
    content joins it. A paragraph cannot join a table: before one, an empty
    paragraph goes and a non-empty one stays as it is."""
    nxt = next_block(p)
    if nxt is None:
        return  # the last paragraph of its container always stays
    if not has_content(p):
        markers = [c for c in p if local(c) in SKIP]
        if nxt.tag == q("p"):
            at = 1 if nxt.find(q("pPr")) is not None else 0
            for child in markers:
                nxt.insert(at, child)
                at += 1
        else:
            for child in markers:
                p.addprevious(child)
        remove(p)
    elif nxt.tag == q("p"):
        for child in list(nxt):
            if child.tag != q("pPr"):
                p.append(child)
        remove(nxt)
    else:
        return
    n["joined"] += 1


def restore(change, keep, where):
    """Put back the old properties a *Change element recorded."""
    parent = change.getparent()
    old = list(change[0]) if len(change) else []
    for c in list(parent):
        if local(c) not in keep:
            parent.remove(c)
    if where == "before":
        for i, c in enumerate(old):
            parent.insert(i, c)
    else:
        for c in old:
            parent.append(c)


def resolve(root, accepting, author=None):
    mine = (lambda el: True) if author is None else (lambda el: el.get(q("author")) == author)
    keep_tag, drop_tag = (("ins", "moveTo"), ("del", "moveFrom")) if accepting else (("del", "moveFrom"), ("ins", "moveTo"))
    n = {"inserted": 0, "deleted": 0, "moved": 0, "formatting": 0, "joined": 0, "rows": 0, "cells": 0}

    # Rows: the dropped kind of row goes; the kept kind stays, unmarked.
    for tr in list(root.iter(q("tr"))):
        trpr = tr.find(q("trPr"))
        if trpr is None:
            continue
        for m in [m for m in trpr if local(m) in ("ins", "del") and mine(m)]:
            if local(m) == drop_tag[0]:
                remove(tr)
                n["rows"] += 1
                break
            trpr.remove(m)

    # Text: the dropped kind goes with its content; the kept kind is unwrapped.
    for el in list(root.iter(*(q(t) for t in drop_tag))):
        if el.getparent() is None or local(el.getparent()) in MARK_HOLDERS or not mine(el):
            continue
        n["moved" if local(el).startswith("move") else ("deleted" if accepting else "inserted")] += 1
        remove(el)
    for el in list(root.iter(*(q(t) for t in keep_tag))):
        if el.getparent() is None or local(el.getparent()) in MARK_HOLDERS or not mine(el):
            continue
        if not local(el).startswith("move"):
            n["inserted" if accepting else "deleted"] += 1
        for t in el.iter(q("delText")):
            t.tag = q("t")
        for t in el.iter(q("delInstrText")):
            t.tag = q("instrText")
        unwrap(el)

    # Paragraph marks: a dropped ¶ joins its paragraph to the next; a kept one
    # just loses its record. Done after the text, so emptiness is known.
    for p in list(root.iter(q("p"))):
        if p.getparent() is None:
            continue
        rpr = p.find(f"{q('pPr')}/{q('rPr')}")
        if rpr is None:
            continue
        marks = [m for m in rpr if local(m) in MARKS and mine(m)]
        for m in marks:
            rpr.remove(m)
        if any(local(m) in drop_tag for m in marks):
            join(p, n)

    # Property changes.
    for name, (keep, where) in RECORDS.items():
        for el in list(root.iter(q(name))):
            if el.getparent() is None or not mine(el):
                continue
            n["formatting"] += 1
            if accepting:
                remove(el)
            else:
                restore(el, keep + (MARKS if name == "rPrChange" else ()), where)
    for name in CELLS:
        for el in list(root.iter(q(name))):
            if mine(el):
                n["cells"] += 1
                remove(el)
    if author is None:
        for name in RANGE_MARKS:
            for el in list(root.iter(q(name))):
                remove(el)
        if accepting:
            # Deleted text that survived outside a <w:del> (malformed but seen) is gone too.
            for el in list(root.iter(q("delText"), q("delInstrText"))):
                el.getparent().remove(el)
    return n


def main():
    args = sys.argv[1:]
    reject = "--reject" in args
    author = None
    if "--author" in args:
        i = args.index("--author")
        if i + 1 >= len(args):
            print(__doc__)
            sys.exit(2)
        author = args[i + 1]
        del args[i:i + 2]
    args = [a for a in args if a != "--reject"]
    if len(args) != 1 or args[0].startswith("-"):
        print(__doc__)
        sys.exit(2)
    d = args[0]
    word = os.path.join(d, "word")
    if not os.path.exists(os.path.join(word, "document.xml")):
        print(f"FAILED: {d} is not an unpacked .docx (no word/document.xml). Run office_unpack.py first.")
        sys.exit(1)
    etree = lxml()
    total = {}
    for name in sorted(os.listdir(word)):
        if not PARTS.match(name):
            continue
        path = os.path.join(word, name)
        tree = etree.parse(path, etree.XMLParser(remove_blank_text=False))
        n = resolve(tree.getroot(), not reject, author)
        if any(n.values()):
            tree.write(path, xml_declaration=True, encoding="UTF-8", standalone=True)
            for k, v in n.items():
                total[k] = total.get(k, 0) + v
    whose = f" by {author}" if author else ""
    if not any(total.values()):
        print(f"NO TRACKED CHANGES{whose}: the document had none to {'reject' if reject else 'accept'}.")
        return
    cells = total.pop("cells", 0)
    said = ", ".join(f"{v} {k}" for k, v in total.items() if v)
    print(f"{'REJECTED' if reject else 'ACCEPTED'} all tracked changes{whose} ({said}). Rebuild with office_pack.py.")
    if cells:
        print(f"  {cells} table-cell or numbering change(s) were only unmarked: check those cells in Word.")


if __name__ == "__main__":
    main()
