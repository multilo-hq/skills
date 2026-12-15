"""office_pack.py — rebuild an Office file from a folder office_unpack.py made.

    python office_pack.py DIR OUT.docx [--overwrite] [--original ORIGINAL.docx]

Puts the parts back in their original order ([Content_Types].xml first) with
their original compression, after checking every XML part is well-formed. Then
runs check_office.py on the result — structure and schema — counting only
problems the edit added (the unpacked original is the baseline unless
--original names another file). After docx_redline.py it also checks that
every text change is a tracked change by the author it used.

OUT must be a new file unless --overwrite; replace the user's original only if
they asked for that. The same script ships in the word-document, spreadsheet
and slides skills.
"""

import json
import os
import subprocess
import sys
import tempfile
import zipfile
from xml.dom import minidom  # well-formedness only; the bytes are written as they are

MANIFEST = ".office-pack.json"


def fail(msg):
    print(f"FAILED: {msg}")
    sys.exit(1)


def main(argv):
    if len(argv) < 2 or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    src, out = argv[0], argv[1]
    manifest_path = os.path.join(src, MANIFEST)
    if not os.path.exists(manifest_path):
        fail(f"{src} was not made by office_unpack.py (no {MANIFEST}).")
    manifest = json.load(open(manifest_path, encoding="utf-8"))
    ext = os.path.splitext(out)[1].lower()
    if ext != manifest["ext"]:
        fail(f"OUT should end in {manifest['ext']} (it was unpacked from one), not {ext or 'nothing'}.")
    if os.path.exists(out) and "--overwrite" not in argv:
        fail(f"{out} exists. Pass --overwrite only if the user asked to replace it; otherwise choose a new name.")

    # Every part currently in the folder: the originals in their order, then
    # anything the edit added. A part the edit deleted is left out.
    present = []
    for root, _, files in os.walk(src):
        for fn in files:
            rel = os.path.relpath(os.path.join(root, fn), src).replace(os.sep, "/")
            if rel != MANIFEST:
                present.append(rel)
    order = [e["name"] for e in manifest["entries"] if e["name"] in present]
    order += sorted(p for p in present if p not in order)
    order.sort(key=lambda n: n != "[Content_Types].xml")  # stable: only moves it first
    compress = {e["name"]: e["compress"] for e in manifest["entries"]}

    bad = []
    for name in order:
        if name.endswith((".xml", ".rels")):
            try:
                minidom.parse(os.path.join(src, name))
            except Exception as e:
                bad.append(f"{name}: {e}")
    if bad:
        fail("not well-formed XML — fix these before packing:\n  " + "\n  ".join(bad[:10]))

    fd, tmp = tempfile.mkstemp(suffix=ext, dir=os.path.dirname(os.path.abspath(out)) or ".")
    os.close(fd)
    with zipfile.ZipFile(tmp, "w") as z:
        for name in order:
            z.write(os.path.join(src, name), name, compress_type=compress.get(name, zipfile.ZIP_DEFLATED))
    os.replace(tmp, out)
    print(f"PACKED {len(order)} part(s) → {os.path.abspath(out)}", flush=True)

    original = argv[argv.index("--original") + 1] if "--original" in argv else manifest.get("source")
    check = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_office.py")
    args = [sys.executable, check, out]
    if original and os.path.exists(original) and os.path.abspath(original) != os.path.abspath(out):
        args += ["--original", original]
        # docx_redline.py records whose tracked changes it made: check that
        # every text change in the result is one of them.
        for author in manifest.get("redlineAuthors", []):
            args += ["--author", author]
    r = subprocess.run(args)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
