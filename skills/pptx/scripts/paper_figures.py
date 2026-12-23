#!/usr/bin/env python3
"""A paper's own figures, as image files with their numbers and captions, for
slides. Works on ONE paper, when it is asked for, so nothing runs in the
background.

    python paper_figures.py --pdf paper.pdf [--id DOI|arXiv:ID] [--out DIR]
    python paper_figures.py --id arXiv:1706.03762 [--out DIR]

Where the figures come from, best first:
  1. arXiv's HTML page (arxiv.org/html/ID): the authors' own image files and
     their exact captions. Used when the paper has an arXiv id (given with
     --id, or printed on the PDF's first page).
  2. The PDF: each "Figure N" / "Fig. N" caption, and the pictures and
     drawings above it, cut out of the page at 200 dpi.
PubMed Central and publisher pages answer scripts with a bot check, so they
are not asked: get the PDF (the find-papers skill's `download`) and use --pdf.

Writes DIR/fig-N.png (or the source's own format) and DIR/figures.json:
[{number, caption, image, page, source, url}]. Prints one line per figure.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import html as htmllib

UA = "Multilo (mailto:support@multilo.com)"
TIMEOUT = 20
MAX_FIGURES = 40
MAX_IMAGE_BYTES = 15 << 20
MAX_PAGE_BYTES = 8 << 20
DPI = 200
CAPTION = re.compile(r"^\s*(?:Figure|Fig\.?|FIGURE|FIG\.?)\s*(\d{1,3})\s*[.:|\-–—]?\s*(.*)", re.S)
ARXIV_ID = re.compile(r"(?:arXiv:\s*)?(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?", re.I)


def fail(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


def web_path(p):
    """The path as a deck writes it: forward slashes. On Windows os.path.join
    gives `figs\\fig-1.png`, which a Markdown or HTML image link does not read
    as a folder; `/` works there and in open() on every OS."""
    return p.replace(os.sep, "/") if os.sep != "/" else p


def get(url, limit):
    host = urllib.parse.urlparse(url).hostname or ""
    if host != "arxiv.org" and not host.endswith(".arxiv.org"):
        raise ValueError(f"not an arXiv address: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        final = r.geturl()
        if (urllib.parse.urlparse(final).hostname or "").split(".")[-2:] != ["arxiv", "org"]:
            raise ValueError(f"arXiv redirected away: {final}")
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError(f"over {limit >> 20} MB: {url}")
        return final, (r.headers.get("Content-Type") or ""), data


def text_of(fragment):
    # MathML carries its TeX twice (alttext, annotation): keep it once.
    s = re.sub(r'<math\b[^>]*\balttext="([^"]*)"[^>]*>.*?</math>', r" \1 ", fragment, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", htmllib.unescape(s)).strip()


# ── arXiv HTML ──────────────────────────────────────────────────────────────

def arxiv_id_of(raw):
    m = ARXIV_ID.search(raw or "")
    return (m.group(1) + (m.group(2) or "")) if m else ""


MISSING_HTML = set()   # figure numbers arXiv's HTML has a caption but no image for
MISSED_PDF = {}        # figure number → page: a caption with no picture found above it


def top_level_figures(page):
    """The inside of each outermost <figure class="ltx_figure …">: a figure's
    own sub-figures (a, b, …) stay inside it. Tables (ltx_table) are not figures."""
    out, depth, start, keep = [], 0, 0, False
    for m in re.finditer(r"<figure\b([^>]*)>|</figure>", page):
        if m.group(0).startswith("</"):
            depth = max(0, depth - 1)
            if depth == 0 and keep:
                out.append(page[start:m.start()])
            continue
        if depth == 0:
            cls = re.search(r'class="([^"]*)"', m.group(1) or "")
            keep = bool(cls and "ltx_figure" in cls.group(1).split())
            start = m.end()
        depth += 1
    return out


def from_arxiv(aid, out):
    try:
        base, kind, body = get(f"https://arxiv.org/html/{aid}", MAX_PAGE_BYTES)
    except (urllib.error.URLError, ValueError, TimeoutError, OSError) as e:
        print(f"arXiv HTML: none ({e})")
        return []
    if "html" not in kind:
        print("arXiv HTML: none (this paper has no HTML version)")
        return []
    page = body.decode("utf-8", "replace")
    figs = []
    for block in top_level_figures(page):
        cap = re.findall(r"<figcaption\b[^>]*>(.*?)</figcaption>", block, re.S)
        if not cap:
            continue
        caption = text_of(cap[-1])
        cm = CAPTION.match(caption)
        if not cm:
            continue
        number = int(cm.group(1))
        if any(f["number"] == number for f in figs):
            continue
        srcs = re.findall(r'<img\b[^>]*\bsrc="([^"]+)"', block)
        if not srcs:
            MISSING_HTML.add(number)  # arXiv could not convert it: the PDF has it
            continue
        figs.append({"number": number, "caption": cm.group(2).strip(), "srcs": srcs})
        if len(figs) >= MAX_FIGURES:
            break
    done = []
    for f in figs:
        images = []
        for i, src in enumerate(f["srcs"]):
            url = urllib.parse.urljoin(base if base.endswith("/") else base.rsplit("/", 1)[0] + "/", src)
            try:
                _, _, data = get(url, MAX_IMAGE_BYTES)
            except (urllib.error.URLError, ValueError, TimeoutError, OSError) as e:
                print(f"  Figure {f['number']}: image not fetched ({e})")
                continue
            ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower() or ".png"
            if ext not in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"):
                ext = ".png"
            suffix = "" if len(f["srcs"]) == 1 else chr(ord("a") + i) if i < 26 else str(i)
            path = os.path.join(out, f"fig-{f['number']}{suffix}{ext}")
            with open(path, "wb") as fh:
                fh.write(data)
            images.append(web_path(path))
        if images:
            done.append({"number": f["number"], "caption": f["caption"], "image": images[0],
                         "panels": images if len(images) > 1 else None, "page": None,
                         "source": "arXiv HTML", "url": base})
    return done


# ── PDF ─────────────────────────────────────────────────────────────────────

def load_pymupdf():
    """PyMuPDF, installed on first use as the pdf skill's scripts do."""
    try:
        import pymupdf
        return pymupdf
    except ImportError:
        pass
    import subprocess
    # By full path: Windows would run a project's own uv.exe first.
    uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
               for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
    for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, "pymupdf"],
                [sys.executable, "-I", "-m", "pip", "install", "pymupdf"]):
        try:
            if subprocess.run(cmd, capture_output=True).returncode == 0:
                break
        except FileNotFoundError:
            continue
    try:
        import pymupdf
        return pymupdf
    except ImportError:
        fail("PyMuPDF could not be installed (pip install pymupdf).")


def first_page_ids(pdf):
    pymupdf = load_pymupdf()
    with pymupdf.open(pdf) as doc:
        meta = " ".join(str(v) for v in (doc.metadata or {}).values() if v)
        first = doc[0].get_text() if len(doc) else ""
    m = re.search(r"arXiv:\s*(\d{4}\.\d{4,5}(?:v\d+)?)", meta + " " + first)
    return m.group(1) if m else ""


def from_pdf(pdf, out, only=None):
    pymupdf = load_pymupdf()
    found = []
    seen = set()
    with pymupdf.open(pdf) as doc:
        for pno, page in enumerate(doc):
            pr = page.rect
            blocks = [b for b in page.get_text("blocks") if b[6] == 0]
            graphics = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
            graphics += [pymupdf.Rect(d["rect"]) for d in page.get_drawings()
                         if d["rect"].width > 3 and d["rect"].height > 3
                         and d["rect"].width < pr.width * 0.98]
            graphics = [g & pr for g in graphics if not (g & pr).is_empty]
            for b in blocks:
                text = re.sub(r"\s+", " ", b[4]).strip()
                cm = CAPTION.match(text)
                if not cm:
                    continue
                number = int(cm.group(1))
                if number in seen or (only is not None and number not in only):
                    continue  # a later "Fig. 3" is a mention in the text, not the caption
                cap = pymupdf.Rect(b[:4])
                # The picture sits above its caption, in the caption's column.
                above = [g for g in graphics if g.y1 <= cap.y0 + 4 and g.x1 > cap.x0 - 20 and g.x0 < cap.x1 + 20]
                above.sort(key=lambda g: -g.y1)
                if not above or cap.y0 - above[0].y1 > 60:
                    MISSED_PDF.setdefault(number, pno + 1)
                    continue
                box = pymupdf.Rect(above[0])
                for g in above[1:]:
                    if box.y0 - g.y1 < 30:
                        box |= g
                # Labels drawn as text (axis ticks, panel letters) inside the figure.
                for t in blocks:
                    tr = pymupdf.Rect(t[:4])
                    if tr.y1 <= cap.y0 and (tr & (box + (-8, -8, 8, 8))) == tr:
                        box |= tr
                box = (box + (-4, -4, 4, 4)) & pr
                # A heading or paragraph the box cuts through at its top is not the figure's.
                for t in blocks:
                    tr = pymupdf.Rect(t[:4])
                    if tr.y0 < box.y0 + 1 and box.y0 < tr.y1 < box.y1 and tr.x0 < box.x1 and tr.x1 > box.x0 \
                            and not CAPTION.match(t[4]) and (tr & box) != tr:
                        box.y0 = tr.y1 + 1
                # Small figures beside the text count.
                if box.width < 72 or box.height < 54:
                    MISSED_PDF.setdefault(number, pno + 1)
                    continue
                pix = page.get_pixmap(clip=box, dpi=DPI)
                path = os.path.join(out, f"fig-{number}.png")
                pix.save(path)
                seen.add(number)
                found.append({"number": number, "caption": re.sub(r"(\w)- (\w)", r"\1\2", cm.group(2).strip()), "image": web_path(path),
                              "panels": None, "page": pno + 1, "source": "PDF crop", "url": None})
                if len(found) >= MAX_FIGURES:
                    break
            if len(found) >= MAX_FIGURES:
                break
    for n in seen:
        MISSED_PDF.pop(n, None)
    found.sort(key=lambda f: f["number"])
    return found


def main(argv):
    opts = {"--pdf": "", "--id": "", "--out": ""}
    it = iter(argv)
    for a in it:
        if a in opts:
            opts[a] = next(it, "")
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            fail(f"unknown argument {a!r}\n{__doc__}")
    pdf, raw, out = opts["--pdf"], opts["--id"], opts["--out"]
    if not pdf and not raw:
        fail("give --pdf FILE and/or --id DOI_OR_ARXIV_ID")
    if pdf and not os.path.isfile(pdf):
        fail(f"no such PDF: {pdf}")
    stem = os.path.splitext(os.path.basename(pdf))[0] if pdf else re.sub(r"[^\w.-]+", "_", raw)
    out = out or os.path.join("figures", stem)
    os.makedirs(out, exist_ok=True)

    aid = arxiv_id_of(raw) if raw and ("arxiv" in raw.lower() or re.match(r"^\d{4}\.\d{4,5}", raw)) else ""
    if not aid and raw.lower().startswith("10.48550/arxiv."):
        aid = raw.split("arxiv.", 1)[1]
    if not aid and pdf:
        aid = first_page_ids(pdf)
    figs = from_arxiv(aid, out) if aid else []
    missing = sorted(MISSING_HTML)
    if pdf and (not figs or missing):
        have = {f["number"] for f in figs}
        figs += [f for f in from_pdf(pdf, out, only=set(missing) if figs else None) if f["number"] not in have]
        figs.sort(key=lambda f: f["number"])
    elif missing:
        print(f"Figures {', '.join(map(str, missing))} have no image on arXiv's HTML page: "
              "run again with --pdf to cut them from the PDF.")
    if not figs:
        if not pdf:
            print("NO FIGURES: no arXiv HTML for this paper. Download its PDF "
                  "(find-papers skill: download ID) and run again with --pdf.")
        else:
            print("NO FIGURES found: no 'Figure N' captions with a picture above them. "
                  "Render the pages (pdf skill: pdf_tools.py render) and look.")
        return 1
    with open(os.path.join(out, "figures.json"), "w", encoding="utf-8") as fh:
        json.dump(figs, fh, ensure_ascii=False, indent=1)
    sources = sorted({f["source"] for f in figs})
    print(f"{len(figs)} figures ({' + '.join(sources)}) → {web_path(out)}/ (list in figures.json)")
    for f in figs:
        where = f" p.{f['page']}" if f["page"] else ""
        extra = f" (+{len(f['panels']) - 1} panels)" if f["panels"] else ""
        print(f"  Figure {f['number']}{where} [{f['source']}]: {f['image']}{extra} — {f['caption'][:140]}")
    got = {f["number"] for f in figs}
    for n, p in sorted(MISSED_PDF.items()):
        if n not in got:
            print(f"  Figure {n} p.{p}: NOT CUT OUT (no picture found above its caption) — "
                  f"render page {p} (pdf skill) and look; do not leave it out silently.")
    print("Look at each image before using it (Read it): a PDF crop can miss a label or take in text.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
