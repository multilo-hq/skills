"""word_convert.py — Word <-> Markdown, keeping citations live.

    python word_convert.py to-md   IN.docx OUT.md   [--overwrite]   (OUT "-" prints it)
    python word_convert.py to-docx IN.md   OUT.docx [--overwrite | --replace] [--reference-doc STYLE.docx] [--format-only]

--replace: export again over a .docx made earlier in this conversation (the
same name each round, so the file the user has open is the one that changes).
Never the user's own original: a .md made by to-md names it (sourceFile), and
that file is refused. When a file is replaced, what changed is printed — and
"IDENTICAL TEXT" when nothing did, which means the revisions are not in the .md.

A .md made by to-md is also compared with the user's original: words,
headings, pictures, and which paragraphs differ. --format-only (the user asked
only to format, lay out or apply a style) fails when any word, heading or
picture differs from the original: TEXT CHANGED / PICTURES DROPPED.

Uses Multilo's own converters, the ones its menus use: citations stay
Zotero/Mendeley citation fields in both directions, Word comments come across,
figures are saved beside the Markdown (OUT.assets/), and a References section
stays a managed reference list. When those are not available (the Word
support pack is not installed, or this runs outside Multilo) it falls back to
pandoc and says so — then citations are plain text.

--reference-doc takes the look of a Word template — a journal's, a
university's, the original of a document being rewritten: its styles, page
size and margins, headers and footers. Multilo's converter does it, so
citations stay live; without it, pandoc does (citations as plain text).
"""

import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docx_stats import changed_paragraphs, compare_lines, stats  # noqa: E402


def need(module, package=None):
    try:
        return __import__(module)
    except ImportError:
        # uv first, then pip — bootstrapping
        # pip itself if this environment was made without it.
        # By full path: Windows would run a project's own uv.exe first.
        uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
                   for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
        for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, package or module],
                    [sys.executable, "-I", "-m", "pip", "install", package or module],
                    [sys.executable, "-I", "-m", "ensurepip"],
                    [sys.executable, "-I", "-m", "pip", "install", package or module]):
            try:
                if subprocess.run(cmd, capture_output=True).returncode == 0:
                    break
            except FileNotFoundError:
                continue
        return __import__(module)


def first_error(text):
    """The line that says what went wrong. A Node failure prints it first
    ("Error: Cannot find module …") and a require stack after it, so the tail
    of stderr is only the stack."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    line = next((l for l in lines if "Error" in l.split(":")[0]), lines[0] if lines else "no output")
    return line[:300]


def multilo(verb, src, dst, overwrite, reference_doc=None):
    """Run Multilo's converter. Returns (result dict, None) or (None, why not)."""
    node, app = os.environ.get("MULTILO_NODE"), os.environ.get("MULTILO_APP_DIR")
    if not node or not app:
        return None, "Multilo's converter is not reachable from here (not run inside Multilo)"
    cli = os.path.join(app, "src", "main", "office-cli.js")
    env = dict(os.environ, ELECTRON_RUN_AS_NODE="1")  # this child only
    args = [node, cli, verb, src, dst] + (["--overwrite"] if overwrite else [])
    if reference_doc:
        args += ["--reference-doc", os.path.abspath(reference_doc)]
    try:
        r = subprocess.run(args, capture_output=True, text=True, env=env, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"Multilo's converter did not run ({e})"
    line = next((l for l in reversed(r.stdout.splitlines()) if l.startswith("{")), "")
    try:
        result = json.loads(line)
    except ValueError:
        return None, f"Multilo's converter failed: {first_error(r.stderr or r.stdout)}"
    if not result.get("ok"):
        return None, result.get("error", "Multilo's converter failed")
    return result, None


def pandoc(verb, src, dst, reference_doc=None, name_source=True):
    pypandoc = need("pypandoc", "pypandoc_binary")
    if verb == "to-md":
        media = os.path.splitext(dst)[0] + ".assets"
        # --standalone keeps the document's Title (and Subtitle/Author/Date):
        # pandoc reads them as metadata, which a non-standalone Markdown writer
        # drops. Standalone writes them as YAML front matter, and to-docx
        # turns that back into a Title paragraph.
        text = pypandoc.convert_file(src, "gfm", extra_args=[
            "--standalone", "--track-changes=all", "--wrap=none", f"--extract-media={media}"])
        # One kind of line end: pandoc's text has CRLF on Windows, which the
        # front-matter test and the text-mode write both need as "\n".
        text = text.replace("\r\n", "\n")
        # A picture with a caption comes out as raw <figure><img> HTML: make
        # it ![caption](file). (Raw HTML stays
        # for tracked changes and comments.)
        text = re.sub(r'<figure>\s*<img src="([^"]+)"(?: alt="([^"]*)")?[^>]*/?>\s*'
                      r'(?:<figcaption[^>]*>.*?</figcaption>\s*)?</figure>',
                      lambda m: f"![{m.group(2) or ''}]({m.group(1)})", text, flags=re.S)
        # sourceFile names the original, as Multilo's converter does, so
        # to-docx compares with it and never --replace-s it.
        # (Not when the text is only being read: to-md … -.)
        line = "sourceFile: " + json.dumps(os.path.basename(src))
        if not name_source:
            pass
        elif text.startswith("---\n"):
            text = "---\n" + line + "\n" + text[4:]
        else:
            text = "---\n" + line + "\n---\n\n" + text
        with open(dst, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        extra = ["--standalone"] + ([f"--reference-doc={reference_doc}"] if reference_doc else [])
        pypandoc.convert_file(src, "docx", outputfile=dst, extra_args=extra)


def source_original(md_path):
    """The Word file a .md was made from (to-md writes `sourceFile:` in its
    frontmatter), as a full path beside the .md, or None."""
    try:
        with open(md_path, encoding="utf-8") as f:
            head = f.read(4000)
    except OSError:
        return None
    m = re.match(r"^---\n(.*?)\n---", head, re.S)
    if not m:
        return None
    name = re.search(r"^sourceFile:\s*[\"']?([^\"'\n]+)", m.group(1), re.M)
    if not name:
        return None
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(md_path)), name.group(1).strip()))


def main(argv):
    if len(argv) < 3 or argv[0] not in ("to-md", "to-docx"):
        print(__doc__)
        return 2
    verb, src, dst = argv[0], argv[1], argv[2]
    overwrite = "--overwrite" in argv
    replace = "--replace" in argv
    format_only = "--format-only" in argv
    reference_doc = argv[argv.index("--reference-doc") + 1] if "--reference-doc" in argv else None
    if not os.path.exists(src):
        print(f"FAILED: {src} does not exist.")
        return 1
    want = (".docx",) if verb == "to-md" else (".md",)
    if not src.lower().endswith(want):
        print(f"FAILED: {verb} takes a {want[0]} file, not {src}.")
        return 1
    to_stdout = verb == "to-md" and dst == "-"
    tmp = tempfile.mkdtemp(prefix="multilo-word-") if to_stdout else None
    out = os.path.join(tmp, "document.md") if to_stdout else dst
    if verb == "to-docx" and not out.lower().endswith(".docx"):
        print("FAILED: the output must end in .docx")
        return 1
    original = source_original(src) if verb == "to-docx" else None
    if verb == "to-docx" and replace and original and os.path.abspath(out) == original:
        print(f"FAILED: {out} is the user's original (the .md was made from it). Export to the "
              "-revised file this conversation made, or a new name; replace the original only "
              "if the user asked, with --overwrite.")
        return 1
    if not to_stdout and os.path.exists(out) and not (overwrite or replace):
        print(f"FAILED: {out} exists. If this conversation made it, export again with --replace "
              "(the user's open copy then updates). Pass --overwrite only if the user asked to "
              "replace their own file; otherwise choose a new name.")
        return 1
    before = None
    if verb == "to-docx" and os.path.exists(out):
        try:
            before = stats(out)
        except Exception:
            before = None

    if reference_doc and not os.path.exists(reference_doc):
        print(f"FAILED: the template {reference_doc} does not exist.")
        return 1
    result, why = multilo(verb, src, out, overwrite or replace or to_stdout, reference_doc)
    how = "Multilo's converter"
    if result is None:
        try:
            pandoc(verb, src, out, reference_doc, name_source=not to_stdout)
        except Exception as e:
            print(f"FAILED: {why}; pandoc also failed: {str(e)[:400]}")
            return 1
        how = f"pandoc ({why}; citations are plain text, not citation fields)"
        result = {"output": out}

    if to_stdout:
        with open(out, encoding="utf-8") as f:
            sys.stdout.write(f.read())
        figures = result.get("figures")
        if figures:
            sys.stderr.write(f"\n[{figures} figure(s) saved under {tmp}; read with {how}]\n")
        return 0
    details = []
    for key, label in (("references", "reference(s)"), ("citationsLinked", "citation(s) linked"),
                       ("comments", "comment(s)"), ("figures", "figure(s)")):
        if result.get(key):
            details.append(f"{result[key]} {label}")
    print(f"CONVERTED with {how}: {src} → {os.path.abspath(out)}"
          + (f" — {', '.join(details)}" if details else "") + ".")
    # mammoth names every Word style it has no mapping for; that is noise.
    warnings = [w if isinstance(w, str) else (w.get("message") if isinstance(w, dict) else str(w))
                for w in (result.get("warnings") or [])]
    warnings = [w for w in warnings if w and not w.startswith("Unrecognised")]
    for w in warnings[:5]:
        print(f"  warning: {w}")
    template = result.get("template")
    if template:
        print(f"  template {os.path.basename(template['path'])}: " + ", ".join(template.get("applied") or []) + ".")
    if verb == "to-docx":
        try:
            after = stats(out)
        except Exception:
            after = None
        if after:
            heads = after["heading_texts"]
            print(f"  contains: {after['words']:,} words, {after['headings']} headings, "
                  f"{after['images']} images, {after['tables']} tables"
                  + (f"; headings: {'; '.join(heads[:12])}" + (" …" if len(heads) > 12 else "") if heads else "") + ".")
        if before and after:
            identical, lines = compare_lines(before, after)
            if identical:
                print("IDENTICAL TEXT: this file has exactly the text of the one it replaced. The "
                      "revisions are not in the .md — apply them to the .md (Edit), check them with "
                      "Grep, and export again. Do not tell the user the file is updated.")
            else:
                print("  changed from the previous file: " + "; ".join(lines) + ".")
        failed = False
        if after and original and os.path.exists(original) and os.path.abspath(out) != original:
            try:
                orig = stats(original)
            except Exception:
                orig = None
            if orig:
                name = os.path.basename(original)
                same, lines = compare_lines(orig, after)
                if same and not lines:
                    print(f"  compared with the original {name}: the same text, headings and pictures.")
                else:
                    print(f"  compared with the original {name}: " + ("same text; " if same else "") + "; ".join(lines) + ".")
                    for line in ([] if same else changed_paragraphs(orig, after)):
                        print(f"    {line}")
                if after["images"] < orig["images"]:
                    print(f"PICTURES DROPPED: the original has {orig['images']}, this file {after['images']}. "
                          "Put the missing ![…](….assets/…) lines back in the .md and export again.")
                    failed = format_only
                if format_only and not (same and orig["headings"] == after["headings"]):
                    print("TEXT CHANGED: you were asked only to format, and the words or headings differ "
                          "from the original (above). Put the user's own text back in the .md (Edit) and "
                          "export again; do not tell the user it is only formatted.")
                    failed = True
        elif format_only and after:
            print("  (--format-only: no original to compare with — this .md was not made by to-md.)")
        check = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_office.py")
        print(f"Next: python {json.dumps(check)} {json.dumps(os.path.abspath(out))} (and --render to look at it).")
        if failed:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
