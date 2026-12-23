"""office_unpack.py — open an Office file as editable XML.

    python office_unpack.py FILE [DIR] [--overwrite] [--no-merge-runs]

A .docx/.xlsx/.pptx is a zip of XML. This extracts it to DIR (default
.multilo/office/<name>/ under the current folder — inside the project, so Read
and Edit can reach it), prints where each part of the document lives, and
records how to put it back together. Then:

    1. Find the text:  Grep for a phrase in DIR (word/document.xml, ppt/slides/slideN.xml,
                       xl/sharedStrings.xml …), Read around it.
    2. Change it with Edit — exact strings, in place. Do not reformat or pretty-print.
    3. python office_pack.py DIR OUT.docx   (rebuilds the file and checks it)

Word splits one visible phrase across many <w:r> runs (spell-check marks,
revision ids), so a phrase you can see is often not one string in the XML.
Unless --no-merge-runs, adjacent runs with identical formatting are merged and
spell-check marks dropped — the text and its look are unchanged.

"""

import json
import os
import re
import stat
import sys
import zipfile

MANIFEST = ".office-pack.json"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
# Word parts whose text is runs: the body, headers, footers, notes, comments.
WORD_TEXT_PARTS = re.compile(r"word/(document|header\d*|footer\d*|footnotes|endnotes|comments)\.xml$")


def fail(msg):
    print(f"FAILED: {msg}")
    sys.exit(1)


def lxml():
    try:
        from lxml import etree
        return etree
    except ImportError:
        import subprocess
        # By full path: Windows would run a project's own uv.exe first.
        uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
                   for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
        for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, "lxml"],
                    [sys.executable, "-I", "-m", "pip", "install", "lxml"],
                    [sys.executable, "-I", "-m", "ensurepip"],
                    [sys.executable, "-I", "-m", "pip", "install", "lxml"]):
            try:
                if subprocess.run(cmd, capture_output=True).returncode == 0:
                    break
            except FileNotFoundError:
                continue
        from lxml import etree
        return etree


def merge_runs(etree, raw):
    """Merge adjacent <w:r> runs whose formatting is identical and that hold
    only text; drop <w:proofErr> spell/grammar marks and the rsid revision
    attributes that make otherwise-identical runs differ. Returns new bytes, or
    None when nothing changed."""
    root = etree.fromstring(raw)
    changed = False
    for el in list(root.iter(f"{{{W}}}proofErr")):
        el.getparent().remove(el)
        changed = True
    for r in root.iter(f"{{{W}}}r"):
        for a in [a for a in r.attrib if a.startswith(f"{{{W}}}rsid")]:
            del r.attrib[a]
            changed = True

    def text_only(run):
        kids = [k for k in run if isinstance(k.tag, str)]
        return all(k.tag in (f"{{{W}}}rPr", f"{{{W}}}t") for k in kids) and any(k.tag == f"{{{W}}}t" for k in kids)

    def fmt(run):
        rpr = run.find(f"{{{W}}}rPr")
        return b"" if rpr is None else etree.tostring(rpr)

    for parent in root.iter():
        if not isinstance(parent.tag, str):
            continue
        kids = list(parent)
        i = 0
        while i < len(kids) - 1:
            a, b = kids[i], kids[i + 1]
            if (a.tag == b.tag == f"{{{W}}}r" and not attr_differs(a, b) and text_only(a) and text_only(b)
                    and fmt(a) == fmt(b) and (a.tail or "").strip() == ""):
                ta = [k for k in a if k.tag == f"{{{W}}}t"]
                tb = [k for k in b if k.tag == f"{{{W}}}t"]
                text = "".join(t.text or "" for t in ta + tb)
                ta[0].text = text
                for t in ta[1:]:
                    a.remove(t)
                if text != text.strip():
                    ta[0].set(f"{{{XML_NS}}}space", "preserve")
                parent.remove(b)
                kids.pop(i + 1)
                changed = True
                continue
            i += 1
    if not changed:
        return None
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def attr_differs(a, b):
    return dict(a.attrib) != dict(b.attrib)


def describe(dir_, ext):
    """Where things are, so the next step is a Grep, not a hunt."""
    lines = []
    if ext.startswith(".doc"):
        lines.append("  word/document.xml — the body (paragraphs <w:p>, runs <w:r>, text <w:t>, tables <w:tbl>)")
        names = sorted(os.listdir(os.path.join(dir_, "word")))
        for kind in ("header", "footer"):
            found = [n for n in names if re.match(kind + r"\d*\.xml$", n)]
            if found:
                lines.append(f"  {len(found)} {kind}(s): word/{found[0]}" + (f" … word/{found[-1]}" if len(found) > 1 else ""))
        for fn in ("footnotes.xml", "endnotes.xml", "comments.xml"):
            if fn in names:
                lines.append(f"  word/{fn}")
        lines.append("  word/styles.xml — paragraph and character styles; word/numbering.xml — list numbering")
    elif ext.startswith(".xls"):
        lines.append("  xl/workbook.xml — the sheets, in order; xl/_rels/workbook.xml.rels maps each to its file")
        wb = open(os.path.join(dir_, "xl", "workbook.xml"), encoding="utf-8").read()
        rels = open(os.path.join(dir_, "xl", "_rels", "workbook.xml.rels"), encoding="utf-8").read()
        targets = dict(re.findall(r'Id="([^"]+)"[^>]*Target="([^"]+)"', rels))
        targets.update({k: v for v, k in re.findall(r'Target="([^"]+)"[^>]*Id="([^"]+)"', rels)})
        for name, rid in re.findall(r'<(?:\w+:)?sheet\b[^>]*name="([^"]+)"[^>]*r:id="([^"]+)"', wb):
            lines.append(f"  sheet \"{name}\" → xl/{targets.get(rid, '?').lstrip('/').replace('xl/', '')}")
        if os.path.exists(os.path.join(dir_, "xl", "sharedStrings.xml")):
            lines.append("  xl/sharedStrings.xml — the text of text cells (a cell <c t=\"s\"><v>N</v></c> is entry N)")
        lines.append("  For values and formulas, openpyxl is usually simpler than XML — see the skill.")
    elif ext.startswith(".pp") or ext == ".potx":
        pres = open(os.path.join(dir_, "ppt", "presentation.xml"), encoding="utf-8").read()
        rels = open(os.path.join(dir_, "ppt", "_rels", "presentation.xml.rels"), encoding="utf-8").read()
        targets = {}
        for m in re.finditer(r"<Relationship\b[^>]*>", rels):
            tag = m.group(0)
            i, t = re.search(r'Id="([^"]+)"', tag), re.search(r'Target="([^"]+)"', tag)
            if i and t:
                targets[i.group(1)] = t.group(1)
        lines.append("  Slides in show order (ppt/presentation.xml <p:sldIdLst> sets the order):")
        for n, rid in enumerate(re.findall(r'<p:sldId\b[^>]*r:id="([^"]+)"', pres), 1):
            part = "ppt/" + targets.get(rid, "?").lstrip("/").replace("ppt/", "")
            title = ""
            try:
                xml = open(os.path.join(dir_, part), encoding="utf-8").read()
                title = " ".join(re.findall(r"<a:t>([^<]*)</a:t>", xml)[:6])[:80]
            except OSError:
                pass
            lines.append(f"    {n}. {part}  {title}")
    return lines


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    src = argv[0]
    rest = [a for a in argv[1:] if not a.startswith("--")]
    if not os.path.exists(src):
        fail(f"{src} does not exist.")
    ext = os.path.splitext(src)[1].lower()
    if ext not in (".docx", ".docm", ".dotx", ".xlsx", ".xlsm", ".xltx", ".pptx", ".pptm", ".potx"):
        fail(f"{ext or 'no extension'} is not a Word, Excel or PowerPoint file.")
    if not zipfile.is_zipfile(src):
        fail(f"{src} is not a zip — not a real Office file.")
    stem = re.sub(r"[^\w.-]+", "_", os.path.splitext(os.path.basename(src))[0]) + ext.replace(".", "_")
    dest = rest[0] if rest else os.path.join(".multilo", "office", stem)
    if os.path.exists(dest) and os.listdir(dest) and "--overwrite" not in argv:
        fail(f"{dest} already holds an unpacked file (maybe edits in progress). Pack it, "
             "or pass --overwrite to start over from the original.")
    os.makedirs(dest, exist_ok=True)
    real = os.path.realpath(dest)
    entries, skipped = [], []
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            name = info.filename
            mode = info.external_attr >> 16
            # A file from someone else is untrusted: no symlinks, nothing that
            # lands outside DIR.
            target = os.path.realpath(os.path.join(dest, name))
            if stat.S_ISLNK(mode) or name.startswith("/") or not (target == real or target.startswith(real + os.sep)):
                skipped.append(name)
                continue
            if name.endswith("/"):
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as f:
                f.write(z.read(info))
            entries.append({"name": name, "compress": info.compress_type})
    merged = 0
    if ext.startswith(".doc") and "--no-merge-runs" not in argv:
        etree = lxml()
        for e in entries:
            if WORD_TEXT_PARTS.match(e["name"]):
                p = os.path.join(dest, e["name"])
                out = merge_runs(etree, open(p, "rb").read())
                if out is not None:
                    open(p, "wb").write(out)
                    merged += 1
    with open(os.path.join(dest, MANIFEST), "w", encoding="utf-8") as f:
        json.dump({"source": os.path.abspath(src), "ext": ext, "entries": entries}, f, indent=1)
    print(f"UNPACKED {src} → {os.path.abspath(dest)} ({len(entries)} part(s)"
          + (f"; runs merged in {merged} part(s)" if merged else "") + ").")
    if skipped:
        print(f"  skipped {len(skipped)} unsafe entr(y/ies) (symlink or outside the folder): {', '.join(skipped[:5])}")
    for line in describe(dest, ext):
        print(line)
    pack = json.dumps(os.path.join(os.path.dirname(os.path.abspath(__file__)), "office_pack.py"))
    print(f"Next: Grep for the text in {dest}, change it with Edit (exact strings, no reformatting), then\n"
          f"      python {pack} {json.dumps(dest)} OUT{ext}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
