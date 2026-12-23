"""pptx_thumbnail.py — a deck at a glance: every slide, small, numbered, in one image.

    python pptx_thumbnail.py DECK.pptx [--out grid.png] [--cols 4] [--width 360]
    python pptx_thumbnail.py DECK.pdf  [...]   (a PDF export of the deck works too)

`Read` the image it prints to see the whole deck at once — the order, a slide
that is empty or crowded, one that does not match the rest — before opening
single slides with `check_office.py --render`. A .pptx is rendered with
LibreOffice (as check_office.py --render does); if it is not installed, say the
deck was not looked at, or export a PDF and pass that. Decks over 40 slides go
in several images.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

import check_office

PER_IMAGE = 40


def fail(msg):
    print(f"FAILED: {msg}")
    sys.exit(1)


def pil():
    try:
        from PIL import Image, ImageDraw
        return Image, ImageDraw
    except ImportError:
        # By full path: Windows would run a project's own uv.exe first.
        uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
                   for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
        for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, "pillow"],
                    [sys.executable, "-I", "-m", "pip", "install", "pillow"]):
            try:
                if subprocess.run(cmd, capture_output=True).returncode == 0:
                    break
            except FileNotFoundError:
                continue
        from PIL import Image, ImageDraw
        return Image, ImageDraw


def to_pdf(deck, tmp):
    if deck.lower().endswith(".pdf"):
        return deck
    soffice = check_office.find_soffice()
    if not soffice:
        print("THUMBNAILS UNAVAILABLE: LibreOffice is not installed, so the deck cannot be rendered here. "
              "Tell the user the slides were not looked at, or pass a PDF export of the deck instead. "
              "Installing LibreOffice (about 1 GB) is the user's choice: do not install it yourself unless they ask.")
        sys.exit(0)
    profile = "file://" + os.path.join(tmp, "profile").replace("\\", "/")
    r = subprocess.run([soffice, f"-env:UserInstallation={profile}", "--headless",
                        "--convert-to", "pdf", "--outdir", tmp, deck], capture_output=True, text=True, timeout=300)
    pdfs = [f for f in os.listdir(tmp) if f.lower().endswith(".pdf")]
    if not pdfs:
        fail(f"LibreOffice could not open it: {(r.stderr or r.stdout).strip()[-400:]}")
    return os.path.join(tmp, pdfs[0])


def main():
    ap = argparse.ArgumentParser(description="A numbered grid of every slide in a deck.")
    ap.add_argument("deck")
    ap.add_argument("--out", default=None)
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--width", type=int, default=360, help="width of one slide in the grid, px")
    a = ap.parse_args()
    if not os.path.exists(a.deck):
        fail(f"no file {a.deck}")
    Image, ImageDraw = pil()
    pymupdf = check_office.load_pymupdf()
    if pymupdf is None:
        fail("PyMuPDF could not be installed, so pages cannot be drawn.")
    stem = os.path.splitext(a.deck)[0]
    out = a.out or f"{stem}-thumbnails.png"
    with tempfile.TemporaryDirectory() as tmp:
        doc = pymupdf.open(to_pdf(a.deck, tmp))
        thumbs = []
        for page in doc:
            zoom = a.width / max(page.rect.width, 1)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
            thumbs.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
    if not thumbs:
        fail("the deck has no slides to show")
    pad, label = 12, 22
    cell_w = a.width
    cell_h = max(t.height for t in thumbs)
    made = []
    for start in range(0, len(thumbs), PER_IMAGE):
        chunk = thumbs[start:start + PER_IMAGE]
        cols = max(1, min(a.cols, len(chunk)))
        rows = (len(chunk) + cols - 1) // cols
        grid = Image.new("RGB", (pad + cols * (cell_w + pad), pad + rows * (cell_h + label + pad)), "white")
        draw = ImageDraw.Draw(grid)
        for i, t in enumerate(chunk):
            x = pad + (i % cols) * (cell_w + pad)
            y = pad + (i // cols) * (cell_h + label + pad)
            draw.text((x, y), f"{start + i + 1}", fill=(60, 60, 60))
            grid.paste(t, (x, y + label))
            draw.rectangle([x - 1, y + label - 1, x + t.width, y + label + t.height], outline=(190, 190, 190))
        path = out if len(thumbs) <= PER_IMAGE else f"{os.path.splitext(out)[0]}-{start // PER_IMAGE + 1}.png"
        grid.save(path)
        made.append(path)
    print(f"THUMBNAILS of {len(thumbs)} slide(s). LOOK at them with `Read`:")
    for m in made:
        print(f"  {m}")


if __name__ == "__main__":
    main()
