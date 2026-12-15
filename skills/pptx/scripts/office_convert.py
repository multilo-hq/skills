"""office_convert.py — an old or foreign office file as a modern one, with LibreOffice.

    python office_convert.py FILE.doc  [OUT.docx]     also .rtf .odt .wpd .wps .docm .dot .pages* → .docx
    python office_convert.py FILE.xls  [OUT.xlsx]     also .ods .xlsb .xlsm .csv            → .xlsx
    python office_convert.py FILE.ppt  [OUT.pptx]     also .odp .pps .pptm                  → .pptx
    python office_convert.py FILE.docx OUT.pdf        any of them → PDF
    add --overwrite to replace an existing OUT (only if the user asked)

The scripts here read and edit the modern zip formats (.docx, .xlsx, .pptx).
A .doc from 2003, an .odt from LibreOffice, an .rtf exported by some tool is
converted first — to a NEW file beside it (or OUT) — and the original stays.
Then read or edit the new one as usual. Layout usually survives; say if the
user should check something LibreOffice may not carry over (old WordArt,
macros — a .docm/.xlsm keeps its macros only as the same macro type).

Needs LibreOffice. Without it, say so: installing it (about 1 GB, from
libreoffice.org) is the user's choice.
(*.pages only when LibreOffice can open it — recent Pages files often not.)
The same script ships in the word-document, spreadsheet and slides skills.
"""

import os
import shutil
import subprocess
import sys
import tempfile

TARGET = {
    ".docx": [".doc", ".dot", ".rtf", ".odt", ".ott", ".wpd", ".wps", ".docm", ".dotx", ".pages", ".txt", ".html", ".htm"],
    ".xlsx": [".xls", ".xlt", ".ods", ".xlsb", ".xlsm", ".csv", ".numbers"],
    ".pptx": [".ppt", ".pot", ".pps", ".odp", ".pptm", ".potx", ".key"],
}
# LibreOffice's export filter for each target.
FILTER = {".docx": "docx:MS Word 2007 XML", ".xlsx": "xlsx:Calc MS Excel 2007 XML",
          ".pptx": "pptx:Impress MS PowerPoint 2007 XML", ".pdf": "pdf"}


def fail(msg, code=1):
    print(f"FAILED: {msg}")
    sys.exit(code)


def find_soffice():
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        "/usr/bin/soffice", "/usr/local/bin/soffice", "/snap/bin/libreoffice",
    ):
        if os.path.exists(candidate):
            return candidate
    return None


def main(argv):
    overwrite = "--overwrite" in argv
    argv = [a for a in argv if a != "--overwrite"]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    src = argv[0]
    if not os.path.exists(src):
        fail(f"{src} does not exist.")
    ext = os.path.splitext(src)[1].lower()
    if len(argv) > 1:
        out = argv[1]
        target = os.path.splitext(out)[1].lower()
        if target not in FILTER:
            fail(f"OUT must end in .docx, .xlsx, .pptx or .pdf, not {target or 'nothing'}.")
    else:
        target = next((t for t, srcs in TARGET.items() if ext in srcs), None)
        if not target:
            fail(f"{ext or 'a file with no extension'} is not a format this converts; give OUT with the type you want.")
        out = os.path.splitext(src)[0] + target
    if target != ".pdf" and ext not in TARGET[target] and ext != target:
        fail(f"a {ext} file cannot become a {target}.")
    if os.path.abspath(out) == os.path.abspath(src):
        fail("OUT is the same file as the input; choose a new name.")
    if os.path.exists(out) and not overwrite:
        fail(f"{out} exists. Pass --overwrite only if the user asked to replace it; otherwise choose a new name.")
    soffice = find_soffice()
    if not soffice:
        fail("LibreOffice is not installed, so this file cannot be converted here. Tell the user: they can open it "
             "in Word (or Pages/Numbers/Keynote) and save it as .docx/.xlsx/.pptx, or install LibreOffice "
             "(about 1 GB, from libreoffice.org) — their choice; do not install it yourself unless they ask.")
    with tempfile.TemporaryDirectory() as tmp:
        # A private profile: a running LibreOffice (the user's own) would
        # otherwise swallow the headless conversion and produce nothing.
        profile = "file://" + os.path.join(tmp, "profile").replace("\\", "/")
        try:
            r = subprocess.run([soffice, f"-env:UserInstallation={profile}", "--headless", "--convert-to",
                                FILTER[target], "--outdir", tmp, os.path.abspath(src)],
                               capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            fail("LibreOffice took more than 5 minutes; the file may be very large or damaged.")
        made = [f for f in os.listdir(tmp) if f.lower().endswith(target)]
        if not made:
            fail(f"LibreOffice could not convert it: {(r.stderr or r.stdout).strip()[-400:] or 'no output'}. "
                 "It may be password-protected, damaged, or a format LibreOffice cannot open.")
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        shutil.move(os.path.join(tmp, made[0]), out)
    print(f"CONVERTED {src} → {os.path.abspath(out)} (with LibreOffice; {src} is unchanged).")
    if target != ".pdf":
        check = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_office.py")
        print(f"Next: read or edit {out} as usual; python \"{check}\" \"{out}\" checks it.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
