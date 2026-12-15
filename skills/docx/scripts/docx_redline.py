"""docx_redline.py — change an unpacked .docx as tracked changes (Word's Track Changes).

    python docx_redline.py DIR --find "old wording" --replace "new wording" [--author NAME] [--occurrence N]
    python docx_redline.py DIR --delete-paragraph "text in that paragraph" [--author NAME]
    python docx_redline.py DIR --insert-paragraph "New text." --after "text in the paragraph before"
                               [--before "…" instead of --after] [--style Heading2]
    python docx_redline.py DIR --edits edits.json [--author NAME]
    add --track-on to any of these to switch Track Changes on in the document, so
    what the user changes next in Word is tracked too.

DIR is the folder office_unpack.py made. Each change shows in Word as a
tracked insertion or deletion under NAME, ready for the user to accept or
reject one by one.

--find/--replace compares the two word by word and marks only the words that
differ: "results show" → "results clearly show" is one tracked insertion,
not a deleted sentence and a new one. --find must be within one paragraph
(it may span bold, italic, links); an empty --replace deletes it. The search
covers the body, then footnotes, endnotes, headers and footers; curly and
straight quotes match each other. --occurrence N picks the Nth match.

--edits takes a JSON list, applied in order, all or nothing:
    [{"find": "…", "replace": "…"},
     {"delete_paragraph": "…"},
     {"insert_paragraph": "…", "after": "…", "style": "Heading2"},
     {"find": "…", "replace": "…", "occurrence": 2}]

Then: python office_pack.py DIR OUT.docx — it rebuilds the file and checks
that every text change is a tracked change by NAME.
"""

import argparse
import copy
import datetime
import difflib
import json
import os
import re
import sys

from office_unpack import lxml, MANIFEST

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
# Where text the user sees can live, searched in this order.
PART_ORDER = (r"document", r"footnotes", r"endnotes", r"header\d*", r"footer\d*")
TRACKED = ("ins", "del", "moveFrom", "moveTo")
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', " ": " "})
# A word keeps its inner punctuation (1.5, e.g, don't); a trailing full stop is its own token.
TOKEN = re.compile(r"\s+|\w(?:[\w'’.,-]*\w)?|[^\w\s]")


class Refused(Exception):
    pass


def q(tag):
    return f"{{{W}}}{tag}"


def local(el):
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


class Doc:
    """The unpacked package: its text parts, and the ids and stamp new changes take."""

    def __init__(self, etree, folder, author):
        self.etree, self.author = etree, author
        self.word = os.path.join(folder, "word")
        names = os.listdir(self.word)
        self.parts = []
        for pattern in PART_ORDER:
            for name in sorted(n for n in names if re.fullmatch(pattern + r"\.xml", n)):
                path = os.path.join(self.word, name)
                self.parts.append([name, path, etree.parse(path, etree.XMLParser(remove_blank_text=False)), False])
        ids = [int(v) for _, _, tree, _ in self.parts for el in tree.iter() for v in [el.get(q("id"), "")] if v.isdigit()]
        comments = os.path.join(self.word, "comments.xml")
        if os.path.exists(comments):
            ids += [int(v) for v in re.findall(r'w:id="(\d+)"', open(comments, encoding="utf-8").read())]
        self.next_id = max(ids, default=0) + 1
        self.date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def mark(self, tag):
        el = self.etree.Element(q(tag))
        el.set(q("id"), str(self.next_id))
        el.set(q("author"), self.author)
        el.set(q("date"), self.date)
        self.next_id += 1
        return el

    def paragraphs(self):
        for part in self.parts:
            for p in part[2].getroot().iter(q("p")):
                yield part, p

    def save(self):
        for name, path, tree, dirty in self.parts:
            if dirty:
                tree.write(path, xml_declaration=True, encoding="UTF-8", standalone=True)


# ── A paragraph as text ─────────────────────────────────────────────────────

def tracked_by(el):
    """The tracked-change wrapper around a run, if any."""
    for a in el.iterancestors():
        if local(a) in TRACKED:
            return a
        if a.tag == q("p"):
            return None
    return None


def own_runs(p):
    """Runs that belong to this paragraph (not to a text box nested in it)."""
    return [r for r in p.iter(q("r")) if next(r.iterancestors(q("p")), None) is p]


def atomize(etree, run):
    """One content element per run, so text can be cut at any character."""
    rpr = run.find(q("rPr"))
    content = [c for c in run if c is not rpr]
    if len(content) <= 1:
        return [run]
    out = []
    for c in content:
        r = etree.Element(q("r"))
        for k, v in run.attrib.items():
            r.set(k, v)
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        r.append(c)
        out.append(r)
    for r in reversed(out):
        run.addnext(r)
    run.getparent().remove(run)
    return out


def run_str(run):
    s = ""
    for c in run:
        tag = local(c)
        if tag == "t":
            s += c.text or ""
        elif tag == "tab":
            s += "\t"
        elif tag in ("br", "cr"):
            s += "\n"
        elif tag == "noBreakHyphen":
            s += "‑"
    return s


def layout(etree, p):
    """[(run, start, end)] for the visible runs of a paragraph, atomized."""
    runs = []
    for r in own_runs(p):
        w = tracked_by(r)
        if w is not None and local(w) in ("del", "moveFrom"):
            continue  # deleted text is not part of what the reader sees
        runs.extend(atomize(etree, r))
    out, pos = [], 0
    for r in runs:
        s = run_str(r)
        out.append((r, pos, pos + len(s)))
        pos += len(s)
    return out


def text_of(lay):
    return "".join(run_str(r) for r, _, _ in lay)


def split_at(etree, lay, offset):
    """Cut the run that `offset` falls strictly inside, so a run starts there."""
    for r, s, e in lay:
        if s < offset < e:
            t = r.find(q("t"))
            right = copy.deepcopy(r)
            text, at = t.text, offset - s
            t.text = text[:at]
            right.find(q("t")).text = text[at:]
            for node in (t, right.find(q("t"))):
                if node.text != node.text.strip():
                    node.set(f"{{{XML_NS}}}space", "preserve")
            r.addnext(right)
            return True
    return False


# ── Finding ─────────────────────────────────────────────────────────────────

def find(doc, needle, occurrence):
    """(part, paragraph, start) of the Nth place `needle` appears."""
    if "\n" in needle.strip("\n"):
        raise Refused("the text spans paragraphs; make one edit per paragraph "
                      "(or delete_paragraph / insert_paragraph for whole ones)")
    want = needle.translate(QUOTES)
    seen = 0
    for part, p in doc.paragraphs():
        hay = text_of(layout(doc.etree, p)).translate(QUOTES)
        start = hay.find(want)
        while start >= 0:
            seen += 1
            if seen == occurrence:
                return part, p, start
            start = hay.find(want, start + 1)
    if seen:
        raise Refused(f"it appears {seen} time(s), not {occurrence}")
    raise Refused("it is not in the document's text (body, footnotes, endnotes, headers, footers). "
                  "Copy it from read_office.py's output or Grep the unpacked XML")


def runs_between(lay, a, b):
    """Runs inside [a, b). An empty run (a picture, a footnote mark) counts
    only strictly inside, so one sitting at either edge is left alone."""
    return [r for r, s, e in lay if (s < e and a <= s and e <= b) or (s == e and a < s < b)]


def check_untracked(runs):
    for r in runs:
        w = tracked_by(r)
        if w is not None:
            raise Refused(f"it overlaps a tracked change by {w.get(q('author')) or 'someone'}; "
                          "accept or reject that first, or pick text outside it")


def fields(lay):
    """Each complex field in the paragraph (a citation, a cross-reference, a
    page number): (all its runs, the runs of the result the reader sees)."""
    out, stack = [], []
    for r, s, e in lay:
        kinds = [fc.get(q("fldCharType")) for fc in r.iter(q("fldChar"))]
        for f in stack:
            f[0].append(r)
            if f[2] and "end" not in kinds:
                f[1].append(r)
        if "begin" in kinds:
            stack.append([[r], [], False])
        if "separate" in kinds and stack:
            stack[-1][2] = True
        if "end" in kinds and stack:
            f = stack.pop()
            out.append((f[0], [x for x in f[1] if run_str(x)]))
    return out


def whole_fields(lay, gone):
    """Deleting all of a field's visible text deletes the field itself (else
    Word would bring the text back when it updates the field); deleting part
    of it is refused."""
    gone = set(gone)
    for runs, shown in fields(lay):
        if gone.isdisjoint(runs):
            continue
        if shown and set(shown) <= gone:
            gone.update(runs)
        else:
            raise Refused("it cuts through a field (a citation, cross-reference or page number); "
                          "include the field's whole text or leave it out")
    return [r for r, _, _ in lay if r in gone]


def outside_fields(lay, run, side):
    """New text next to a field goes outside it, not into its result."""
    for runs, _ in fields(lay):
        if run in runs:
            return runs[-1] if side == "after" else runs[0]
    return run


# ── Marking ─────────────────────────────────────────────────────────────────

def wrap_deleted(doc, runs):
    """Put runs inside <w:del>, one wrapper per stretch of neighbouring runs."""
    groups = []
    for r in runs:
        if groups and groups[-1][-1].getnext() is r:
            groups[-1].append(r)
        else:
            groups.append([r])
    last = None
    for g in groups:
        d = doc.mark("del")
        g[0].addprevious(d)
        for r in g:
            d.append(r)
            for t in r.findall(q("t")):
                t.tag = q("delText")
            for t in r.findall(q("instrText")):
                t.tag = q("delInstrText")
        last = d
    return last


def new_run(etree, like, text):
    r = etree.Element(q("r"))
    rpr = like.find(q("rPr")) if like is not None else None
    if rpr is not None:
        rpr = copy.deepcopy(rpr)
        for ch in rpr.findall(q("rPrChange")):
            rpr.remove(ch)
        r.append(rpr)
    for i, line in enumerate(text.split("\n")):
        if i:
            etree.SubElement(r, q("br"))
        for j, piece in enumerate(line.split("\t")):
            if j:
                etree.SubElement(r, q("tab"))
            if piece:
                t = etree.SubElement(r, q("t"))
                t.text = piece
                if piece != piece.strip():
                    t.set(f"{{{XML_NS}}}space", "preserve")
    return r


def tokens(s):
    return [(m.group(), m.start()) for m in TOKEN.finditer(s)]


def changes(old, new):
    """Word-level differences: [(start, end) in old, replacement text]."""
    a, b = tokens(old), tokens(new)
    sm = difflib.SequenceMatcher(None, [t.translate(QUOTES) for t, _ in a], [t.translate(QUOTES) for t, _ in b], autojunk=False)
    ops = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal" and len(ops) >= 2 and ops[-2][0] == "chg" and not "".join(t for t, _ in a[ops[-1][1]:ops[-1][2]]).strip():
            # Two changes with only a space between them read better as one.
            ops.pop()
            ops[-1][2], ops[-1][4] = i2, j2
        else:
            ops.append(["eq" if tag == "equal" else "chg", i1, i2, j1, j2])
    at = lambda i: a[i][1] if i < len(a) else len(old)
    return [(at(i1), at(i2), "".join(t for t, _ in b[j1:j2])) for kind, i1, i2, j1, j2 in ops if kind == "chg"]


def replace(doc, part, p, at, old_len, new):
    lay = layout(doc.etree, p)
    old = text_of(lay)[at:at + old_len]
    diffs = changes(old, new)
    if not diffs:
        raise Refused("the replacement is the same as the text")
    check_untracked(runs_between(lay, at, at + old_len))
    for s, e, _ in diffs:
        for cut in (at + s, at + e):
            split_at(doc.etree, layout(doc.etree, p), cut)
    lay = layout(doc.etree, p)
    for s, e, _ in diffs:
        whole_fields(lay, runs_between(lay, at + s, at + e))
    n_del = n_ins = 0
    for s, e, text in reversed(diffs):  # from the end, so earlier offsets hold
        lay = layout(doc.etree, p)
        gone = whole_fields(lay, runs_between(lay, at + s, at + e))
        before = [outside_fields(lay, r, "after") for r, rs, re_ in lay if re_ == at + s and rs < re_]
        after = [outside_fields(lay, r, "before") for r, rs, re_ in lay if rs == at + s and rs < re_]
        like = gone[0] if gone else (before[-1] if before else (after[0] if after else None))
        anchor = wrap_deleted(doc, gone) if gone else None
        n_del += bool(gone)
        if text:
            ins = doc.mark("ins")
            ins.append(new_run(doc.etree, like, text))
            if anchor is not None:
                anchor.addnext(ins)
            elif before:
                before[-1].addnext(ins)
            elif after:
                after[0].addprevious(ins)
            else:
                ppr = p.find(q("pPr"))
                (ppr.addnext(ins) if ppr is not None else p.insert(0, ins))
            n_ins += 1
    part[3] = True
    return n_del, n_ins


# ── Whole paragraphs ────────────────────────────────────────────────────────

SKIPPABLE = ("bookmarkStart", "bookmarkEnd", "commentRangeStart", "commentRangeEnd", "permStart", "permEnd",
             "proofErr", "moveFromRangeStart", "moveFromRangeEnd", "moveToRangeStart", "moveToRangeEnd")


def sibling_p(p, step):
    el = p.getnext() if step > 0 else p.getprevious()
    while el is not None and local(el) in SKIPPABLE:
        el = el.getnext() if step > 0 else el.getprevious()
    return el if el is not None and el.tag == q("p") else None


def ends_a_container(p):
    """The last paragraph of the document, a cell, a footnote…: nothing
    follows it, so it has no ¶ of its own to add or take away."""
    el = p.getnext()
    while el is not None and local(el) in SKIPPABLE:
        el = el.getnext()
    return el is None or local(el) == "sectPr"


def mark_paragraph(doc, p, tag):
    """Mark a paragraph's own end (its ¶) as inserted or deleted."""
    ppr = p.find(q("pPr"))
    if ppr is None:
        ppr = doc.etree.Element(q("pPr"))
        p.insert(0, ppr)
    rpr = ppr.find(q("rPr"))
    if rpr is None:
        rpr = doc.etree.Element(q("rPr"))
        later = [c for c in ppr if local(c) in ("sectPr", "pPrChange")]
        (later[0].addprevious(rpr) if later else ppr.append(rpr))
    rpr.insert(0, doc.mark(tag))


def delete_paragraph(doc, part, p):
    runs = [r for r, s, e in layout(doc.etree, p)]
    check_untracked(runs)
    if not runs:
        raise Refused("that paragraph has no visible text left to delete")
    wrap_deleted(doc, runs)
    # Its ¶ goes too, so accepting leaves no empty line. The last paragraph of
    # a cell or the document has no ¶ of its own to lose: the one before goes.
    if not ends_a_container(p):
        mark_paragraph(doc, p, "del")
    elif sibling_p(p, -1) is not None:
        mark_paragraph(doc, sibling_p(p, -1), "del")
    part[3] = True


def insert_paragraph(doc, part, p, text, where, style):
    ppr = p.find(q("pPr"))
    first = next((r for r, s, e in layout(doc.etree, p) if e > s), None)
    made = []
    for chunk in [c.strip() for c in re.split(r"\n\s*\n", text) if c.strip()]:
        np = doc.etree.Element(q("p"))
        if ppr is not None:
            nppr = copy.deepcopy(ppr)
            for c in list(nppr):
                if local(c) in ("sectPr", "pPrChange"):
                    nppr.remove(c)
            r = nppr.find(q("rPr"))
            for m in (list(r) if r is not None else []):
                if local(m) in TRACKED:
                    r.remove(m)
            np.append(nppr)
        if style:
            nppr = np.find(q("pPr"))
            if nppr is None:
                nppr = doc.etree.SubElement(np, q("pPr"))
            for c in nppr.findall(q("numPr")) + nppr.findall(q("pStyle")):
                nppr.remove(c)
            ps = doc.etree.Element(q("pStyle"))
            ps.set(q("val"), style)
            nppr.insert(0, ps)
        ins = doc.mark("ins")
        ins.append(new_run(doc.etree, None if style else first, chunk))
        np.append(ins)
        made.append(np)
    if not made:
        raise Refused("the new paragraph has no text")
    anchor = p
    if where == "after":
        for np in made:
            anchor.addnext(np)
            anchor = np
    else:
        for np in made:
            p.addprevious(np)
    # Each new paragraph's ¶ is new — except the last paragraph of a cell or
    # the document, whose ¶ was there before: the one before it is the new one.
    for np in made:
        if not ends_a_container(np):
            mark_paragraph(doc, np, "ins")
        elif sibling_p(np, -1) is not None:
            mark_paragraph(doc, sibling_p(np, -1), "ins")
    part[3] = True
    return len(made)


# ── Settings ────────────────────────────────────────────────────────────────

# CT_Settings children that come before <w:trackRevisions>, in schema order.
BEFORE_TRACK = ("writeProtection", "view", "zoom", "removePersonalInformation", "removeDateAndTime",
                "doNotDisplayPageBoundaries", "displayBackgroundShape", "printPostScriptOverText",
                "printFractionalCharacterWidth", "printFormsData", "embedTrueTypeFonts", "embedSystemFonts",
                "saveSubsetFonts", "saveFormsData", "mirrorMargins", "alignBordersAndEdges",
                "bordersDoNotSurroundHeader", "bordersDoNotSurroundFooter", "gutterAtTop", "hideSpellingErrors",
                "hideGrammaticalErrors", "activeWritingStyle", "proofState", "formsDesign", "attachedTemplate",
                "linkStyles", "stylePaneFormatFilter", "stylePaneSortMethod", "documentType", "mailMerge",
                "revisionView")


def track_revisions(etree, word, turn_on):
    """Whether Track Changes is on; switches it on when asked."""
    path = os.path.join(word, "settings.xml")
    if not os.path.exists(path):
        return False
    tree = etree.parse(path, etree.XMLParser(remove_blank_text=False))
    root = tree.getroot()
    if root.find(q("trackRevisions")) is not None:
        return True
    if not turn_on:
        return False
    el = etree.Element(q("trackRevisions"))
    before = [c for c in root if local(c) in BEFORE_TRACK]
    (before[-1].addnext(el) if before else root.insert(0, el))
    tree.write(path, xml_declaration=True, encoding="UTF-8", standalone=True)
    return True


# ── Main ────────────────────────────────────────────────────────────────────

def short(s, n=50):
    s = s.replace("\n", " ")
    return f'"{s}"' if len(s) <= n else f'"{s[:n - 1]}…"'


def apply(doc, edit):
    n = int(edit.get("occurrence", 1))
    if "find" in edit:
        if "replace" not in edit:
            raise Refused('a "find" needs a "replace" (empty to delete)')
        if not edit["find"]:
            raise Refused('"find" is empty')
        part, p, at = find(doc, edit["find"], n)
        d, i = replace(doc, part, p, at, len(edit["find"]), edit["replace"] or "")
        what = f"{short(edit['find'])} → {short(edit['replace'])}" if edit["replace"] else f"deleted {short(edit['find'])}"
        return f"{what}: {d} deletion(s), {i} insertion(s) ({part[0]})"
    if "delete_paragraph" in edit:
        part, p, _ = find(doc, edit["delete_paragraph"], n)
        delete_paragraph(doc, part, p)
        return f"deleted the paragraph with {short(edit['delete_paragraph'])} ({part[0]})"
    if "insert_paragraph" in edit:
        where = "after" if edit.get("after") else "before" if edit.get("before") else None
        if not where:
            raise Refused('"insert_paragraph" needs "after" or "before" (text in the paragraph next to it)')
        part, p, _ = find(doc, edit[where], n)
        k = insert_paragraph(doc, part, p, edit["insert_paragraph"], where, edit.get("style"))
        return f"inserted {k} paragraph(s) {where} the one with {short(edit[where])} ({part[0]})"
    raise Refused('each edit needs "find"+"replace", "delete_paragraph" or "insert_paragraph"')


def main():
    ap = argparse.ArgumentParser(description="Change an unpacked .docx as tracked changes.")
    ap.add_argument("dir")
    ap.add_argument("--find")
    ap.add_argument("--replace")
    ap.add_argument("--delete-paragraph")
    ap.add_argument("--insert-paragraph")
    ap.add_argument("--after")
    ap.add_argument("--before")
    ap.add_argument("--style")
    ap.add_argument("--occurrence", type=int, default=1)
    ap.add_argument("--edits", help="a JSON file: a list of edits, applied in order, all or nothing")
    ap.add_argument("--author", default="Multilo")
    ap.add_argument("--track-on", action="store_true")
    a = ap.parse_args()

    if not os.path.exists(os.path.join(a.dir, "word", "document.xml")):
        print(f"FAILED: {a.dir} is not an unpacked .docx (no word/document.xml). Run office_unpack.py first.")
        sys.exit(1)
    if a.edits:
        try:
            edits = json.load(open(a.edits, encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"FAILED: cannot read {a.edits} as JSON ({e}).")
            sys.exit(1)
        if not isinstance(edits, list) or not all(isinstance(e, dict) for e in edits):
            print("FAILED: --edits must be a JSON list of objects.")
            sys.exit(1)
    elif a.find is not None:
        edits = [{"find": a.find, "replace": a.replace, "occurrence": a.occurrence}]
    elif a.delete_paragraph:
        edits = [{"delete_paragraph": a.delete_paragraph, "occurrence": a.occurrence}]
    elif a.insert_paragraph:
        edits = [{"insert_paragraph": a.insert_paragraph, "after": a.after, "before": a.before,
                  "style": a.style, "occurrence": a.occurrence}]
    else:
        edits = []
    if a.find is not None and a.replace is None:
        print('FAILED: --find needs --replace (--replace "" deletes the text).')
        sys.exit(1)

    etree = lxml()
    word = os.path.join(a.dir, "word")
    if not edits:
        if a.track_on:
            track_revisions(etree, word, True)
            print("TRACK CHANGES is on in the document. Rebuild with office_pack.py.")
            return
        print(__doc__)
        sys.exit(2)

    doc = Doc(etree, a.dir, a.author)
    done, refused = [], []
    for i, edit in enumerate(edits, 1):
        try:
            done.append(f"  {i}. {apply(doc, edit)}")
        except Refused as e:
            refused.append(f"  {i}. {short(next((str(edit[k]) for k in ('find', 'delete_paragraph', 'insert_paragraph') if k in edit), str(edit)))}: {e}")
    if refused:
        # All or nothing: nothing is written, so fixing the refused edits and
        # running the same list again does not apply the others twice.
        print(f"FAILED: {len(refused)} of {len(edits)} edit(s) could not be made; nothing was changed.\n" + "\n".join(refused))
        sys.exit(1)
    doc.save()

    # office_pack.py checks the rebuilt file against these authors: every
    # text change must be one of their tracked changes.
    mpath = os.path.join(a.dir, MANIFEST)
    if os.path.exists(mpath):
        manifest = json.load(open(mpath, encoding="utf-8"))
        authors = manifest.get("redlineAuthors", [])
        if a.author not in authors:
            manifest["redlineAuthors"] = authors + [a.author]
            json.dump(manifest, open(mpath, "w", encoding="utf-8"), indent=1)

    on = track_revisions(etree, word, a.track_on)
    print(f"TRACKED {len(edits)} edit(s) as changes by {a.author}:\n" + "\n".join(done))
    if not on:
        print("Track Changes is off in this document: these show as tracked changes, but what the user types "
              "next in Word will not be tracked. Add --track-on if they want it on.")
    print("Rebuild with office_pack.py (it checks every text change is tracked).")


if __name__ == "__main__":
    main()
