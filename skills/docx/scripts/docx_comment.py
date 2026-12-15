"""docx_comment.py — add a Word comment (or a reply) to an unpacked .docx.

    python docx_comment.py DIR --anchor "text in the document" --text "The comment."
           [--author NAME] [--initials AB] [--reply-to ID] [--occurrence N]
    python docx_comment.py DIR --list            every comment: id, author, thread, text it is on
    python docx_comment.py DIR --resolve ID      mark a comment's thread resolved (Word's "Resolve")
    python docx_comment.py DIR --delete ID       delete a comment and its replies

DIR is the folder office_unpack.py made. The comment is anchored to the first
(or the Nth) place `--anchor` appears in word/document.xml — the phrase may
span several runs of one paragraph — and Word's linked comment parts are all
kept in step:

    word/document.xml              commentRangeStart / commentRangeEnd / commentReference
    word/comments.xml              the comment itself (author, date, text)
    word/commentsExtended.xml      its paragraph id, done state, reply parent
    word/commentsIds.xml           its durable id
    word/commentsExtensible.xml    its UTC date
    word/_rels/document.xml.rels   and [Content_Types].xml for any part it creates

A reply (`--reply-to ID`, the id printed for the comment it answers) is placed
on the same text as its parent and linked to it, so Word shows it as a thread.
Then: python office_pack.py DIR OUT.docx (rebuilds and checks the file).
"""

import argparse
import datetime
import os
import random
import sys

from office_unpack import lxml

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
W15 = "http://schemas.microsoft.com/office/word/2012/wordml"
W16CID = "http://schemas.microsoft.com/office/word/2016/wordml/cid"
W16CEX = "http://schemas.microsoft.com/office/word/2018/wordml/cex"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
XML_NS = "http://www.w3.org/XML/1998/namespace"

PARTS = {
    # file: (root tag, relationship type, content type)
    "comments.xml": (f"{{{W}}}comments", f"{R}/comments",
                     "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"),
    "commentsExtended.xml": (f"{{{W15}}}commentsEx", "http://schemas.microsoft.com/office/2011/relationships/commentsExtended",
                             "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtended+xml"),
    "commentsIds.xml": (f"{{{W16CID}}}commentsIds", "http://schemas.microsoft.com/office/2016/09/relationships/commentsIds",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsIds+xml"),
    "commentsExtensible.xml": (f"{{{W16CEX}}}commentsExtensible", "http://schemas.microsoft.com/office/2018/08/relationships/commentsExtensible",
                               "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtensible+xml"),
}
NSMAP = {"w": W, "r": R, "w14": W14, "w15": W15, "w16cid": W16CID, "w16cex": W16CEX, "mc": MC}


def fail(msg):
    print(f"FAILED: {msg}")
    sys.exit(1)


def q(ns, tag):
    return f"{{{ns}}}{tag}"


def load(etree, path):
    return etree.parse(path, etree.XMLParser(remove_blank_text=False))


def save(tree, path):
    tree.write(path, xml_declaration=True, encoding="UTF-8", standalone=True)


def hex_id(limit):
    """Word's 8-hex-digit ids (paraId < 0x80000000, durableId < 0x7FFFFFFF)."""
    return f"{random.randint(1, limit - 1):08X}"


IGNORABLE = ("w14", "w15", "w16cid", "w16cex")


def declare_word_ns(etree, tree):
    """An existing part (pandoc writes a bare comments.xml) may not declare the
    Word 2010+ namespaces the comment's w14:paraId / w14:textId use, nor list
    them as ignorable: Office and the schema check then reject the file. Give
    its root the declarations and the mc:Ignorable a new part gets."""
    root = tree.getroot()
    ign = set((root.get(q(MC, "Ignorable")) or "").split())
    if all(root.nsmap.get(p) == NSMAP[p] for p in IGNORABLE + ("mc",)) and set(IGNORABLE) <= ign:
        return tree
    nsmap = dict(root.nsmap)
    for p in IGNORABLE + ("mc",):
        nsmap.setdefault(p, NSMAP[p])
    new = etree.Element(root.tag, nsmap=nsmap, attrib=dict(root.attrib))
    new.text = root.text
    for child in list(root):
        new.append(child)
    new.set(q(MC, "Ignorable"), " ".join(sorted(ign | set(IGNORABLE))))
    return etree.ElementTree(new)


def ensure_part(etree, word_dir, name):
    """Open word/<name>, creating it — and its relationship and content type — if absent."""
    path = os.path.join(word_dir, name)
    if os.path.exists(path):
        return declare_word_ns(etree, load(etree, path)), path
    root_tag, rel_type, content_type = PARTS[name]
    root = etree.Element(root_tag, nsmap=NSMAP)
    root.set(q(MC, "Ignorable"), "w14 w15 w16cid w16cex")
    tree = etree.ElementTree(root)
    save(tree, path)
    pkg = os.path.dirname(word_dir)
    rels_path = os.path.join(word_dir, "_rels", "document.xml.rels")
    rels = load(etree, rels_path)
    used = {r.get("Id") for r in rels.getroot()}
    n = 1
    while f"rId{n}" in used:
        n += 1
    rel = etree.SubElement(rels.getroot(), q(PR, "Relationship"))
    rel.set("Id", f"rId{n}")
    rel.set("Type", rel_type)
    rel.set("Target", name)
    save(rels, rels_path)
    ct_path = os.path.join(pkg, "[Content_Types].xml")
    ct = load(etree, ct_path)
    if not any(o.get("PartName") == f"/word/{name}" for o in ct.getroot()):
        o = etree.SubElement(ct.getroot(), q(CT, "Override"))
        o.set("PartName", f"/word/{name}")
        o.set("ContentType", content_type)
        save(ct, ct_path)
    return load(etree, path), path


def run_text(etree, run):
    return "".join(t.text or "" for t in run.iter(q(W, "t")))


def split_run(etree, run, at):
    """Split a text run at character `at`: returns (left, right), both copies of
    the run's formatting. `at` must fall inside its only <w:t>."""
    text = run_text(etree, run)
    if at <= 0 or at >= len(text):
        return (None, run) if at <= 0 else (run, None)
    if len(list(run.iter(q(W, "t")))) != 1:
        fail("the anchor starts or ends inside a run with more than one text piece; pick a slightly different --anchor")
    right = etree.fromstring(etree.tostring(run))
    for node, part in ((run, text[:at]), (right, text[at:])):
        t = next(node.iter(q(W, "t")))
        t.text = part
        if part != part.strip():
            t.set(q(XML_NS, "space"), "preserve")
    run.addnext(right)
    return run, right


def find_anchor(etree, body, anchor, occurrence):
    """The runs that hold the Nth occurrence of `anchor` in one paragraph, split
    so the first and last start and end exactly at it."""
    seen = 0
    for p in body.iter(q(W, "p")):
        runs = [r for r in p.iter(q(W, "r")) if r.find(q(W, "t")) is not None and r.getparent().tag != q(W, "del")]
        texts = [run_text(etree, r) for r in runs]
        full = "".join(texts)
        start = -1
        while True:
            start = full.find(anchor, start + 1)
            if start < 0:
                break
            seen += 1
            if seen < occurrence:
                continue
            end = start + len(anchor)
            pos = 0
            first = last = None
            for r, t in zip(runs, texts):
                r_start, r_end = pos, pos + len(t)
                if first is None and r_start <= start < r_end:
                    first = (r, start - r_start)
                if r_start < end <= r_end:
                    last = (r, end - r_start)
                pos = r_end
            if first[0] is last[0]:
                run, a = first
                _, mid = split_run(etree, run, a)
                mid, _ = split_run(etree, mid, last[1] - a)
                return mid, mid
            _, head = split_run(etree, first[0], first[1])
            tail, _ = split_run(etree, last[0], last[1])
            return head, tail
    return None, None


# ── Listing, resolving, deleting ────────────────────────────────────────────

def comment_records(etree, word):
    """[{id, author, date, text, para, parent, done, on}] in comments.xml order."""
    path = os.path.join(word, "comments.xml")
    if not os.path.exists(path):
        return []
    ext = {}
    ext_path = os.path.join(word, "commentsExtended.xml")
    if os.path.exists(ext_path):
        for ce in load(etree, ext_path).getroot().iter(q(W15, "commentEx")):
            ext[ce.get(q(W15, "paraId"))] = ce
    out = []
    for c in load(etree, path).getroot().iter(q(W, "comment")):
        paras = list(c.iter(q(W, "p")))
        para = paras[-1].get(q(W14, "paraId")) if paras else None
        ce = ext.get(para)
        out.append({
            "id": c.get(q(W, "id")), "author": c.get(q(W, "author")) or "", "date": c.get(q(W, "date")) or "",
            "text": " ".join("".join(t.text or "" for t in p.iter(q(W, "t"))) for p in paras).strip(),
            "para": para, "parent_para": ce.get(q(W15, "paraIdParent")) if ce is not None else None,
            "done": ce is not None and ce.get(q(W15, "done")) == "1",
        })
    by_para = {r["para"]: r["id"] for r in out}
    for r in out:
        r["parent"] = by_para.get(r["parent_para"])
    # The text each one is on.
    on, active = {}, []
    for el in load(etree, os.path.join(word, "document.xml")).getroot().iter():
        if el.tag == q(W, "commentRangeStart"):
            active.append(el.get(q(W, "id")))
        elif el.tag == q(W, "commentRangeEnd") and el.get(q(W, "id")) in active:
            active.remove(el.get(q(W, "id")))
        elif el.tag == q(W, "t"):
            for i in active:
                on[i] = on.get(i, "") + (el.text or "")
    for r in out:
        r["on"] = on.get(r["id"], "")
    return out


def list_comments(etree, word):
    recs = comment_records(etree, word)
    if not recs:
        print("NO COMMENTS in this document.")
        return
    for r in recs:
        if r["parent"] is not None:
            continue
        thread = [r] + [x for x in recs if x["parent"] == r["id"]]
        state = " — RESOLVED" if r["done"] else ""
        on = r["on"] if len(r["on"]) <= 80 else r["on"][:79] + "…"
        print(f'[{r["id"]}] on "{on}"{state}')
        for x in thread:
            lead = "    " if x is r else "    ↳ "
            print(f'{lead}{x["author"]} ({x["date"][:10]}), id {x["id"]}: {x["text"]}')
    print("Reply with --reply-to ID (the thread's first id); --resolve ID; --delete ID.")


def resolve_comment(etree, word, cid):
    recs = comment_records(etree, word)
    rec = next((r for r in recs if r["id"] == str(cid)), None)
    if rec is None:
        fail(f"there is no comment {cid}")
    if rec["parent"] is not None:
        rec = next(r for r in recs if r["id"] == rec["parent"])  # a thread resolves at its first comment
    if not rec["para"]:
        fail(f"comment {rec['id']} has no paragraph id, so Word cannot mark it resolved")
    ext, ext_path = ensure_part(etree, word, "commentsExtended.xml")
    ce = next((c for c in ext.getroot().iter(q(W15, "commentEx")) if c.get(q(W15, "paraId")) == rec["para"]), None)
    if ce is None:
        ce = etree.SubElement(ext.getroot(), q(W15, "commentEx"))
        ce.set(q(W15, "paraId"), rec["para"])
    ce.set(q(W15, "done"), "1")
    save(ext, ext_path)
    print(f'RESOLVED comment {rec["id"]} by {rec["author"]} ("{rec["text"][:60]}"). Rebuild with office_pack.py.')


def delete_comment(etree, word, cid):
    recs = comment_records(etree, word)
    rec = next((r for r in recs if r["id"] == str(cid)), None)
    if rec is None:
        fail(f"there is no comment {cid}")
    gone = {rec["id"]} | {r["id"] for r in recs if r["parent"] == rec["id"]}
    paras = {r["para"] for r in recs if r["id"] in gone and r["para"]}
    doc_path = os.path.join(word, "document.xml")
    doc = load(etree, doc_path)
    for tag in ("commentRangeStart", "commentRangeEnd"):
        for el in list(doc.getroot().iter(q(W, tag))):
            if el.get(q(W, "id")) in gone:
                el.getparent().remove(el)
    for ref in list(doc.getroot().iter(q(W, "commentReference"))):
        if ref.get(q(W, "id")) in gone:
            run = ref.getparent()
            run.getparent().remove(run)
    save(doc, doc_path)
    comments_path = os.path.join(word, "comments.xml")
    comments = load(etree, comments_path)
    for c in list(comments.getroot().iter(q(W, "comment"))):
        if c.get(q(W, "id")) in gone:
            c.getparent().remove(c)
    save(comments, comments_path)
    durable = set()
    for name, tag, key in (("commentsExtended.xml", q(W15, "commentEx"), q(W15, "paraId")),
                           ("commentsIds.xml", q(W16CID, "commentId"), q(W16CID, "paraId"))):
        path = os.path.join(word, name)
        if not os.path.exists(path):
            continue
        tree = load(etree, path)
        for el in list(tree.getroot().iter(tag)):
            if el.get(key) in paras:
                if name == "commentsIds.xml":
                    durable.add(el.get(q(W16CID, "durableId")))
                el.getparent().remove(el)
        save(tree, path)
    path = os.path.join(word, "commentsExtensible.xml")
    if os.path.exists(path):
        tree = load(etree, path)
        for el in list(tree.getroot().iter(q(W16CEX, "commentExtensible"))):
            if el.get(q(W16CEX, "durableId")) in durable:
                el.getparent().remove(el)
        save(tree, path)
    replies = len(gone) - 1
    print(f'DELETED comment {rec["id"]} by {rec["author"]}' + (f" and {replies} repl{'y' if replies == 1 else 'ies'}" if replies else "")
          + ". Rebuild with office_pack.py.")


def main():
    ap = argparse.ArgumentParser(description="Add, reply to, list, resolve or delete comments in an unpacked .docx.")
    ap.add_argument("dir")
    ap.add_argument("--anchor", help="text in the document the comment is on (required unless --reply-to)")
    ap.add_argument("--text")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--resolve", type=int)
    ap.add_argument("--delete", type=int)
    ap.add_argument("--author", default="Multilo")
    ap.add_argument("--initials", default="")
    ap.add_argument("--reply-to", type=int, default=None)
    ap.add_argument("--occurrence", type=int, default=1)
    a = ap.parse_args()

    etree = lxml()
    word = os.path.join(a.dir, "word")
    doc_path = os.path.join(word, "document.xml")
    if not os.path.exists(doc_path):
        fail(f"{a.dir} is not an unpacked .docx (no word/document.xml). Run office_unpack.py first.")
    if a.list:
        return list_comments(etree, word)
    if a.resolve is not None:
        return resolve_comment(etree, word, a.resolve)
    if a.delete is not None:
        return delete_comment(etree, word, a.delete)
    if not a.text:
        fail("--text is required (the comment), or use --list / --resolve ID / --delete ID")
    doc = load(etree, doc_path)
    comments, comments_path = ensure_part(etree, word, "comments.xml")
    ids = [int(c.get(q(W, "id"))) for c in comments.getroot().iter(q(W, "comment")) if c.get(q(W, "id"), "").isdigit()]
    cid = max(ids, default=-1) + 1
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    para_id = hex_id(0x80000000)
    durable = hex_id(0x7FFFFFFF)

    # ── Where it goes ───────────────────────────────────────────────────────
    parent_para = None
    if a.reply_to is not None:
        parent = next((c for c in comments.getroot().iter(q(W, "comment")) if c.get(q(W, "id")) == str(a.reply_to)), None)
        if parent is None:
            fail(f"there is no comment {a.reply_to} to reply to")
        last_p = list(parent.iter(q(W, "p")))[-1]
        parent_para = last_p.get(q(W14, "paraId"))
        start = next((s for s in doc.getroot().iter(q(W, "commentRangeStart")) if s.get(q(W, "id")) == str(a.reply_to)), None)
        end = next((e for e in doc.getroot().iter(q(W, "commentRangeEnd")) if e.get(q(W, "id")) == str(a.reply_to)), None)
        if start is None or end is None:
            fail(f"comment {a.reply_to} has no range in the document to reply on")
        s = etree.Element(q(W, "commentRangeStart")); s.set(q(W, "id"), str(cid)); start.addnext(s)
        e = etree.Element(q(W, "commentRangeEnd")); e.set(q(W, "id"), str(cid)); end.addnext(e)
        after = e
    else:
        if not a.anchor:
            fail("--anchor is required (the text the comment is on)")
        first, last = find_anchor(etree, doc.getroot(), a.anchor, a.occurrence)
        if first is None:
            fail(f'"{a.anchor}" is not in word/document.xml (occurrence {a.occurrence}). Grep the text first.')
        s = etree.Element(q(W, "commentRangeStart")); s.set(q(W, "id"), str(cid)); first.addprevious(s)
        e = etree.Element(q(W, "commentRangeEnd")); e.set(q(W, "id"), str(cid)); last.addnext(e)
        after = e
    ref_run = etree.Element(q(W, "r"))
    rpr = etree.SubElement(ref_run, q(W, "rPr"))
    etree.SubElement(rpr, q(W, "rStyle")).set(q(W, "val"), "CommentReference")
    etree.SubElement(ref_run, q(W, "commentReference")).set(q(W, "id"), str(cid))
    after.addnext(ref_run)
    save(doc, doc_path)

    # ── The comment and its bookkeeping ─────────────────────────────────────
    c = etree.SubElement(comments.getroot(), q(W, "comment"))
    c.set(q(W, "id"), str(cid))
    c.set(q(W, "author"), a.author)
    c.set(q(W, "date"), now)
    c.set(q(W, "initials"), a.initials or "".join(w[0] for w in a.author.split()[:3]).upper())
    p = etree.SubElement(c, q(W, "p"))
    p.set(q(W14, "paraId"), para_id)
    p.set(q(W14, "textId"), "77777777")
    ppr = etree.SubElement(p, q(W, "pPr"))
    etree.SubElement(ppr, q(W, "pStyle")).set(q(W, "val"), "CommentText")
    r1 = etree.SubElement(p, q(W, "r"))
    etree.SubElement(etree.SubElement(r1, q(W, "rPr")), q(W, "rStyle")).set(q(W, "val"), "CommentReference")
    etree.SubElement(r1, q(W, "annotationRef"))
    r2 = etree.SubElement(p, q(W, "r"))
    t = etree.SubElement(r2, q(W, "t"))
    t.text = a.text
    t.set(q(XML_NS, "space"), "preserve")
    save(comments, comments_path)

    ext, ext_path = ensure_part(etree, word, "commentsExtended.xml")
    ce = etree.SubElement(ext.getroot(), q(W15, "commentEx"))
    ce.set(q(W15, "paraId"), para_id)
    if parent_para:
        ce.set(q(W15, "paraIdParent"), parent_para)
    ce.set(q(W15, "done"), "0")
    save(ext, ext_path)

    cids, cids_path = ensure_part(etree, word, "commentsIds.xml")
    ci = etree.SubElement(cids.getroot(), q(W16CID, "commentId"))
    ci.set(q(W16CID, "paraId"), para_id)
    ci.set(q(W16CID, "durableId"), durable)
    save(cids, cids_path)

    cex, cex_path = ensure_part(etree, word, "commentsExtensible.xml")
    cx = etree.SubElement(cex.getroot(), q(W16CEX, "commentExtensible"))
    cx.set(q(W16CEX, "durableId"), durable)
    cx.set(q(W16CEX, "dateUtc"), now)
    save(cex, cex_path)

    what = f"reply to comment {a.reply_to}" if a.reply_to is not None else f'comment on "{a.anchor}"'
    print(f"ADDED {what} as comment {cid} by {a.author}. Rebuild with office_pack.py.")


if __name__ == "__main__":
    main()
