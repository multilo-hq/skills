"""md_to_pdf.py — a Markdown document as a finished PDF, citations included.

    python md_to_pdf.py IN.md OUT.pdf [--overwrite] [--route word|html] [--reference-doc STYLE.docx]

It goes through Multilo's own Word export first (the Word skill's
word_convert.py), so citations become formatted citations and the reference
list is built, footnotes, captions and the frontmatter's page settings
(`papersize: a4`, `fontsize: 11pt`, `linestretch: 2`, `margin: 2.5cm`,
`docstyle: apa` …) apply. Then:

  - with LibreOffice installed, Word's layout → PDF (exactly what the .docx
    looks like; `--route word`);
  - without it, the document → HTML (pandoc) → laid out by PyMuPDF into
    pages with page numbers (`--route html`): no install needed. Page breaks,
    headers and footers from a Word template are not kept on this route.

Exit code 0 = done, 1 = failed (the reason is printed), 2 = bad usage.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def need(module, package=None):
    try:
        return __import__(module)
    except ImportError:
        for cmd in (["uv", "pip", "install", "--python", sys.executable, package or module],
                    [sys.executable, "-m", "pip", "install", package or module]):
            try:
                if subprocess.run(cmd, capture_output=True).returncode == 0:
                    break
            except FileNotFoundError:
                continue
        return __import__(module)


def die(msg, code=1):
    print(f"FAILED: {msg}")
    sys.exit(code)


def word_convert():
    """The Word skill's converter: beside this skill, or in the app."""
    here = Path(__file__).resolve()
    for base in (here.parents[2], Path(os.environ.get("MULTILO_APP_DIR", "")) / "src" / "builtin-skills"):
        p = base / "word-document" / "scripts" / "word_convert.py"
        if p.exists():
            return p
    return None


def find_soffice():
    for c in (shutil.which("soffice"), shutil.which("libreoffice"),
              "/Applications/LibreOffice.app/Contents/MacOS/soffice",
              r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        if c and os.path.exists(c):
            return c
    return None


def frontmatter(md_text):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", md_text, re.S)
    meta = {}
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            if v.strip():
                meta[k.strip().lower()] = v.strip().strip("'\"")
    return meta


def to_docx(src, dst, reference_doc):
    conv = word_convert()
    if conv is None:
        return "pandoc (the Word skill's converter was not found)", False
    cmd = [sys.executable, str(conv), "to-docx", str(src), str(dst), "--overwrite"]
    if reference_doc:
        cmd += ["--reference-doc", reference_doc]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dst):
        die(f"the Word export failed: {(r.stdout + r.stderr).strip()[-600:]}")
    live = "plain text" not in r.stdout
    return ("Multilo's Word export" if live else "pandoc (citations as plain text)"), True


def via_libreoffice(docx, out, soffice):
    with tempfile.TemporaryDirectory() as tmp:
        profile = "file://" + os.path.join(tmp, "profile").replace("\\", "/")
        r = subprocess.run([soffice, f"-env:UserInstallation={profile}", "--headless", "--convert-to", "pdf",
                            "--outdir", tmp, str(docx)], capture_output=True, text=True, timeout=300)
        made = Path(tmp) / (Path(docx).stem + ".pdf")
        if not made.exists():
            die(f"LibreOffice could not make the PDF: {(r.stderr or r.stdout).strip()[-400:]}")
        shutil.copyfile(made, out)


CSS = """
body {{ font-family: {family}; font-size: {size}pt; line-height: {lead}; color: #111; }}
h1 {{ font-size: {h1}pt; margin: 0 0 10pt 0; }}
h2 {{ font-size: {h2}pt; margin: 16pt 0 6pt 0; }}
h3 {{ font-size: {h3}pt; margin: 12pt 0 4pt 0; }}
h4, h5, h6 {{ font-size: {size}pt; margin: 10pt 0 4pt 0; }}
p {{ margin: 0 0 {gap}pt 0; text-align: {align}; }}
li {{ margin: 0 0 2pt 0; }}
table {{ border-collapse: collapse; margin: 6pt 0 10pt 0; }}
th {{ border-top: 1px solid #000; border-bottom: 1px solid #000; padding: 3pt 6pt; text-align: left; }}
td {{ padding: 3pt 6pt; vertical-align: top; }}
img {{ max-width: 100%; }}
code, pre {{ font-family: monospace; font-size: {small}pt; }}
blockquote {{ margin: 0 0 {gap}pt 18pt; }}
.footnotes, section.footnotes {{ font-size: {small}pt; }}
"""

PAPER = {"a4": (595.0, 842.0), "letter": (612.0, 792.0), "a5": (420.0, 595.0), "legal": (612.0, 1008.0)}


def length_pt(value, default):
    m = re.match(r"([\d.]+)\s*(cm|mm|in|pt)?", value or "")
    if not m:
        return default
    n = float(m.group(1))
    return n * {"cm": 28.3465, "mm": 2.83465, "in": 72.0, "pt": 1.0, None: 72.0}[m.group(2)]


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def math_image(tex, folder, n, size, display, serif=True):
    """An equation as a PNG (matplotlib's TeX subset); None if it cannot draw it."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        matplotlib.rcParams["mathtext.fontset"] = "stix" if serif else "dejavusans"
        fig = plt.figure(figsize=(0.01, 0.01))
        fig.text(0, 0, f"${tex}$", fontsize=size * (1.15 if display else 1.0))
        name = f"math-{n}.png"
        fig.savefig(os.path.join(folder, name), dpi=300, transparent=True, bbox_inches="tight", pad_inches=0.02)
        plt.close(fig)
        return name
    except Exception:  # noqa: BLE001 — TeX matplotlib does not know: shown as text instead
        try:
            plt.close("all")
        except Exception:  # noqa: BLE001
            pass
        return None


def polish_html(html, meta, folder, size, serif=True):
    """What the page layout cannot draw, made into what it can."""
    # Equations: MathML → a picture of the TeX pandoc keeps beside it.
    count = [0]
    def equation(m):
        block = m.group(0)
        tex_m = re.search(r'<annotation encoding="application/x-tex">(.*?)</annotation>', block, re.S)
        if not tex_m:
            return ""
        tex = (tex_m.group(1).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").strip())
        display = 'display="block"' in block
        count[0] += 1
        name = math_image(tex.replace("\n", " "), folder, count[0], size, display, serif)
        if name is None:
            inner = f'<code>{esc(tex)}</code>'
        else:
            from PIL import Image
            w, h = Image.open(os.path.join(folder, name)).size
            inner = f'<img src="{name}" width="{w * 72 / 300:.1f}" height="{h * 72 / 300:.1f}"/>'
        return f'<p style="text-align:center">{inner}</p>' if display else inner
    html = re.sub(r"<math\b.*?</math>", equation, html, flags=re.S)
    # Footnote back-links: an arrow glyph the built-in fonts do not have.
    html = re.sub(r'<a [^>]*class="footnote-back"[^>]*>.*?</a>', "", html)
    head = ""
    if meta.get("title"):
        head += f'<h1 style="text-align:center;margin-bottom:4pt">{esc(meta["title"])}</h1>'
    for key in ("subtitle", "author", "date"):
        if meta.get(key):
            head += f'<p style="text-align:center;margin:0 0 4pt 0">{esc(meta[key])}</p>'
    return (head + ('<p style="margin-bottom:14pt"></p>' if head else "")) + html


def via_html(src_for_html, out, meta):
    pymupdf = need("pymupdf")
    pypandoc = need("pypandoc", "pypandoc_binary")
    with tempfile.TemporaryDirectory() as tmp:
        # Run from the temp folder, so the figures pandoc extracts land there
        # with paths relative to it — the folder the page layout reads from.
        here, src_abs = os.getcwd(), os.path.abspath(src_for_html)
        os.chdir(tmp)
        try:
            html = pypandoc.convert_file(src_abs, "html", extra_args=["--extract-media=.", "--wrap=none"])
        finally:
            os.chdir(here)
        size = length_pt(meta.get("fontsize"), 11.0)
        serif = not re.search(r"(?i)arial|helvetica|calibri|sans", meta.get("mainfont", ""))
        html = polish_html(html, meta, tmp, size, serif)
        lead = {"double": 2.0, "onehalf": 1.5}.get(meta.get("linestretch", ""), None)
        if lead is None:
            try:
                lead = float(meta.get("linestretch", 1.35))
            except ValueError:
                lead = 1.35
        family = "sans-serif" if re.search(r"(?i)arial|helvetica|calibri|sans", meta.get("mainfont", "")) else "serif"
        css = CSS.format(family=family, size=size, lead=lead, gap=size * 0.6, small=size * 0.85,
                         h1=size * 1.6, h2=size * 1.3, h3=size * 1.1,
                         align="justify" if meta.get("align") == "justify" else "left")
        w, h = PAPER.get(meta.get("papersize", "letter").lower(), PAPER["letter"])
        if meta.get("orientation", "").lower() == "landscape":
            w, h = h, w
        margin = length_pt(meta.get("margin"), 72.0)
        story = pymupdf.Story(html=html, user_css=css, archive=tmp)
        writer = pymupdf.DocumentWriter(str(out))
        page_rect = pymupdf.Rect(0, 0, w, h)
        body = page_rect + (margin, margin, -margin, -margin)
        more = 1
        while more:
            dev = writer.begin_page(page_rect)
            more, _ = story.place(body)
            story.draw(dev)
            writer.end_page()
        writer.close()
    doc = pymupdf.open(str(out))
    for i, page in enumerate(doc, start=1):  # page numbers, centred in the bottom margin
        label = str(i)
        x = (w - pymupdf.get_text_length(label, fontname="tiro", fontsize=size * 0.85)) / 2
        page.insert_text((x, h - margin / 2), label, fontname="tiro", fontsize=size * 0.85, color=(0.25, 0.25, 0.25))
    if meta.get("title"):
        doc.set_metadata({"title": meta["title"], "author": meta.get("author", ""), "creator": "Multilo"})
    tmp_out = str(out) + ".tmp"
    doc.save(tmp_out, garbage=3, deflate=True)
    doc.close()
    os.replace(tmp_out, out)


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    opt = lambda name: argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None  # noqa: E731
    if len(args) < 2:
        print(__doc__)
        return 2
    src, out = Path(args[0]), Path(args[1])
    for v in (opt("--route"), opt("--reference-doc")):
        if v in args:
            args.remove(v)
    if not src.exists():
        die(f"{src} does not exist.")
    if out.suffix.lower() != ".pdf":
        die("the output must end in .pdf.", 2)
    if out.exists() and "--overwrite" not in argv:
        die(f"{out} exists — pass --overwrite only if the user asked to replace it.")
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = frontmatter(src.read_text(encoding="utf-8", errors="replace"))
    route = opt("--route") or ("word" if find_soffice() else "html")
    if route == "word" and not find_soffice():
        die("--route word needs LibreOffice, which is not installed; leave --route out.")
    with tempfile.TemporaryDirectory() as tmp:
        docx = Path(tmp) / (src.stem + ".docx")
        how, ok = to_docx(src, docx, opt("--reference-doc"))
        if route == "word":
            via_libreoffice(docx, out, find_soffice())
            layout = "Word's layout, by LibreOffice"
        else:
            via_html(docx if ok else src, out, meta)
            layout = "laid out by PyMuPDF (no Word template headers/footers or page breaks)"
    pymupdf = need("pymupdf")
    pages = len(pymupdf.open(str(out)))
    print(f"OK: {out} — {pages} page(s); text and citations via {how}; {layout}. "
          f"Render it (pdf_tools.py render) and LOOK before saying it is done.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
