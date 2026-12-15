"""docx_stats.py — what a .docx holds, and what changed between two of them.

Used by the docx skill's word_convert.py (when an export replaces an earlier
one) and by check_office.py --compare. Standard library only.

    stats(path)                -> {"paragraphs", "words", "headings", "heading_texts",
                                   "images", "tables", "text_hash"}
    compare_lines(before, after) -> (identical_text: bool, lines: [str])
    changed_paragraphs(before, after, limit) -> ["was: … / now: …", …]

An export made from a .md that never received the chat's revisions looks like
a fresh file but holds the old text; a before/after count makes "nothing
changed" impossible to miss. When only formatting was asked for, the words
should not move; changed_paragraphs names any paragraph that did.
"""

import difflib

import hashlib
import re
import zipfile
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _text(el):
    return "".join(t.text or "" for t in el.iter(W + "t"))


def stats(path):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    body = root.find(W + "body")
    paragraphs, words, headings, heading_texts, all_text = 0, 0, 0, [], []
    for p in (body.iter(W + "p") if body is not None else []):
        t = _text(p).strip()
        if not t:
            continue
        paragraphs += 1
        words += len(t.split())
        all_text.append(t)
        style = p.find(f"{W}pPr/{W}pStyle")
        sid = (style.get(W + "val") if style is not None else "") or ""
        if re.match(r"^(Heading|Title)", sid, re.I) or re.match(r"^berschrift", sid):
            headings += 1
            heading_texts.append(t[:80])
    images = sum(1 for el in root.iter() if el.tag.endswith("}blip"))
    tables = sum(1 for _ in root.iter(W + "tbl"))
    norm = re.sub(r"\s+", " ", " ".join(all_text)).strip()
    return {
        "paragraphs": paragraphs, "words": words, "headings": headings,
        "heading_texts": heading_texts, "images": images, "tables": tables,
        "text_hash": hashlib.sha256(norm.encode("utf-8")).hexdigest(),
        "texts": [re.sub(r"\s+", " ", t) for t in all_text],
    }


def compare_lines(before, after):
    """(identical text?, human lines). Counts that moved are listed with their
    change; headings that appeared or went are named."""
    identical = before["text_hash"] == after["text_hash"]
    lines = []
    for key, label in (("words", "words"), ("paragraphs", "paragraphs"), ("headings", "headings"),
                       ("images", "images"), ("tables", "tables")):
        b, a = before[key], after[key]
        if a != b:
            lines.append(f"{label} {b:,} → {a:,} ({a - b:+,})")
    added = [h for h in after["heading_texts"] if h not in before["heading_texts"]]
    gone = [h for h in before["heading_texts"] if h not in after["heading_texts"]]
    if added:
        lines.append("new headings: " + "; ".join(added[:8]))
    if gone:
        lines.append("headings gone: " + "; ".join(gone[:8]))
    if not identical and not lines:
        lines.append("same counts, text changed")
    return identical, lines


def _clip(t, n=90):
    return t if len(t) <= n else t[:n - 1] + "…"


def changed_paragraphs(before, after, limit=5):
    """The paragraphs whose text differs, as short "was / now" lines."""
    a, b = before.get("texts") or [], after.get("texts") or []
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        was, now = " ".join(a[i1:i2]), " ".join(b[j1:j2])
        if op == "delete":
            out.append(f'removed: "{_clip(was)}"')
        elif op == "insert":
            out.append(f'added: "{_clip(now)}"')
        else:
            out.append(f'was: "{_clip(was)}" / now: "{_clip(now)}"')
        if len(out) >= limit:
            break
    return out
