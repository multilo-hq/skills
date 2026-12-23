# pdf_tools.py — everyday PDF work, one subcommand each. Run with `Bash`.
#
#   python pdf_tools.py info FILE.pdf                       pages, size, metadata, fields, first text
#   python pdf_tools.py text IN.pdf [OUT.txt] [--pages 1-3] [--layout] [--box x0,top,x1,bottom]
#   python pdf_tools.py metadata IN.pdf OUT.pdf [--title T] [--author A] [--subject S] [--keywords K]
#   python pdf_tools.py merge OUT.pdf IN1.pdf IN2.pdf[:1-3,5] …   (a file's pages after a colon)
#   python pdf_tools.py split IN.pdf OUT_DIR [--ranges 1-3,4,5-9 | --every 5]
#   python pdf_tools.py extract IN.pdf OUT.pdf --pages 2-5,8      (also reorders: --pages 3,1,2)
#   python pdf_tools.py delete IN.pdf OUT.pdf --pages 4,7-8
#   python pdf_tools.py rotate IN.pdf OUT.pdf --degrees 90 [--pages 1,3]
#   python pdf_tools.py crop IN.pdf OUT.pdf (--box x0,top,x1,bottom | --margins top,right,bottom,left) [--pages 1-2]
#   python pdf_tools.py fields IN.pdf                       list form fields: name, type, page, box, allowed values
#   python pdf_tools.py fill IN.pdf OUT.pdf VALUES.json     fill form fields (values checked first)
#   python pdf_tools.py tables IN.pdf [--pages 1-2] [--csv OUT_DIR] [--xlsx OUT.xlsx]
#   python pdf_tools.py annotations IN.pdf [OUT.md] [--pages 1-9]  comments and highlights, with the marked text
#   python pdf_tools.py render IN.pdf [OUT_DIR] [--pages 1-3] [--dpi 80] [--box x0,top,x1,bottom]
#                                                           pages → PNG to LOOK at (a temp folder by default)
#   python pdf_tools.py structure IN.pdf [--pages 1]        a FLAT form's labels, lines, boxes with positions
#   python pdf_tools.py overlay IN.pdf OUT.pdf FIELDS.json  write text onto a flat form at those positions
#   python pdf_tools.py watermark IN.pdf OUT.pdf --text "DRAFT" [--pages 1-3]
#   python pdf_tools.py stamp IN.pdf OUT.pdf STAMP.pdf [--pages 1-3] [--stamp-page 1] [--under]
#   python pdf_tools.py encrypt IN.pdf OUT.pdf [--password PW] [--owner-password PW2] [--no-print] [--no-copy] [--no-modify]
#   python pdf_tools.py decrypt IN.pdf OUT.pdf --password PW
#   python pdf_tools.py compress IN.pdf OUT.pdf [--image-dpi 150]
#   python pdf_tools.py repair IN.pdf OUT.pdf
#   python pdf_tools.py images IN.pdf OUT_DIR [--pages 2-4]  embedded images, as files
#   python pdf_tools.py ocr IN.pdf OUT.pdf [--pages 1-5] [--lang eng] [--engine tesseract|rapidocr] [--force]
#                                                           a scan → a searchable PDF (text layer added)
#
# Positions (--box, `structure`, `fields`, `overlay`) are PDF points (1/72 inch)
# from the page's TOP-left corner, as [x0, top, x1, bottom].
# Libraries install themselves on first use into the Python running this
# (pypdf, pdfplumber, PyMuPDF, openpyxl). Pages are numbered from 1, as a reader sees them.
# Exit code 0 = done, 1 = failed (the reason is printed), 2 = bad usage.

import json
import os
import re
import subprocess
import sys
import tempfile


def need(module, package=None):
    """Import `module`, installing `package` (default: module) on first use."""
    try:
        return __import__(module)
    except ImportError:
        pkg = package or module
        # By full path: Windows would run a project's own uv.exe first.
        uv = next((os.path.join(d, f) for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)
                   for f in ("uv.exe", "uv") if os.path.isfile(os.path.join(d, f))), "uv-not-found")
        for cmd in ([uv, "--no-config", "pip", "install", "--python", sys.executable, pkg],
                    [sys.executable, "-I", "-m", "pip", "install", pkg]):
            try:
                if subprocess.run(cmd, capture_output=True).returncode == 0:
                    break
            except FileNotFoundError:
                continue
        return __import__(module)


def die(msg, code=1):
    print(f"FAILED: {msg}")
    sys.exit(code)


def parse_pages(spec, count):
    """'1-3,5' → [0,1,2,4] (0-based), checked against the page count."""
    if not spec:
        return list(range(count))
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        a, _, b = part.partition("-")
        try:
            start, end = int(a), int(b or a)
        except ValueError:
            die(f"page range {part!r} is not page numbers (like 3, 2-5 or 1-3,7).", 2)
        if start < 1 or end > count or start > end:
            die(f"page range {part!r} is outside 1–{count}.")
        out.extend(range(start - 1, end))
    return out


def opt(args, name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


# Options that take a value: what follows them is not a file argument.
VALUED = {"--pages", "--ranges", "--every", "--degrees", "--text", "--password", "--owner-password",
          "--lang", "--engine", "--dpi", "--box", "--margins", "--csv", "--xlsx", "--title", "--author",
          "--subject", "--keywords", "--stamp-page", "--image-dpi"}


def positionals(args):
    """The file arguments, in order: every word that is not an option or an option's value."""
    out, skip = [], False
    for x in args:
        if skip:
            skip = False
        elif x in VALUED:
            skip = True
        elif not x.startswith("--"):
            out.append(x)
    return out


def parse_box(spec, what="--box"):
    """'x0,top,x1,bottom' → four floats (points from the page's top-left)."""
    if not spec:
        return None
    try:
        box = [float(v) for v in spec.split(",")]
    except ValueError:
        box = []
    if len(box) != 4 or box[0] >= box[2] or box[1] >= box[3]:
        die(f"{what} must be x0,top,x1,bottom in points with x0<x1 and top<bottom (got {spec!r}).", 2)
    return box


def int_opt(args, name, default=None, minimum=1):
    raw = opt(args, name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = minimum - 1
    if value < minimum:
        die(f"{name} must be a whole number of at least {minimum} (got {raw!r}).", 2)
    return value


def size_text(n):
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{max(1, round(n / 1024))} KB"


def reader(path):
    pypdf = need("pypdf")
    INPUTS.append(path)
    if not os.path.exists(path):
        die(f"{path} does not exist.")
    try:
        r = pypdf.PdfReader(path)
    except Exception as e:  # noqa: BLE001 — any parse failure means "not a usable PDF"
        die(f"{path} is not a readable PDF ({e}).")
    if r.is_encrypted:
        try:
            ok = r.decrypt("")
        except Exception:  # noqa: BLE001
            ok = 0
        if not ok:  # 0 = the empty password did not open it
            die(f"{path} is password-protected; ask the user for the password, "
                "then `decrypt` it to a copy.")
    return r


INPUTS = []  # every file this run reads; an output may never be one of them


def same_file(a, b):
    try:
        return os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b)
    except OSError:
        return False


def check_out(out):
    """Refuse to write over a file this run reads: the original is the user's."""
    for src in INPUTS:
        if same_file(out, src):
            die(f"{out} is the file being read — write a NEW file (the original stays as it is; "
                "if the user asked to replace it, write a new one, check it, then move it over).", 2)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)


def atomic(out, fill):
    """Write through a temp file in the same folder, then move it into place:
    a failure part-way never leaves half a file under the real name."""
    check_out(out)
    fd, tmp = tempfile.mkstemp(prefix=".partial-", suffix=os.path.splitext(out)[1], dir=os.path.dirname(os.path.abspath(out)))
    os.close(fd)
    try:
        fill(tmp)
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def write(writer, out):
    def fill(tmp):
        with open(tmp, "wb") as f:
            writer.write(f)
    atomic(out, fill)


def save_doc(doc, out, **kw):
    atomic(out, lambda tmp: doc.save(tmp, **kw))


def write_text(out, text):
    def fill(tmp):
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
    atomic(out, fill)


def cmd_info(a):
    r = reader(a[0])
    fields = r.get_fields() or {}
    text = "".join((p.extract_text() or "") for p in r.pages[:3]).strip()
    meta = r.metadata or {}
    box = r.pages[0].mediabox if r.pages else None
    size = f", {float(box.width):.0f}×{float(box.height):.0f} pt" if box is not None else ""
    print(f"OK: {a[0]} — {len(r.pages)} page(s){size}, {len(fields)} form field(s), {size_text(os.path.getsize(a[0]))}.")
    for key in ("/Title", "/Author", "/Subject", "/Keywords", "/Creator", "/Producer", "/CreationDate", "/ModDate"):
        if meta.get(key):
            print(f"  {key[1:].lower()}: {meta.get(key)}")
    if not text:
        print("  NOTE: no extractable text on the first pages — likely a scan. `Read` shows its pages as images "
              "(up to 5 per call: pages \"1-5\", then \"6-10\"); `ocr` makes it searchable.")
    else:
        print(f"  | {text[:300].replace(chr(10), ' ')}")


def cmd_text(a):
    """The text of chosen pages (or of one area of each), to a file or printed."""
    files = positionals(a)
    src, out = files[0], (files[1] if len(files) > 1 else None)
    reader(src)  # a clear message for a missing, broken or protected file
    box = parse_box(opt(a, "--box"))
    layout = "--layout" in a
    if box and layout:
        die("--box and --layout do not go together: --box gives an area's text in reading order.", 2)
    parts, empty = [], []
    if box:
        # The area as `render` shows the page (crop and turn applied).
        pymupdf, doc = open_doc(src)
        pages = parse_pages(opt(a, "--pages"), len(doc))
        for i in pages:
            pg = doc[i]
            clip = pymupdf.Rect(*box) & pg.rect
            if clip.is_empty:
                die(f"--box {box} is outside page {i + 1} ({pg.rect.width:.0f}×{pg.rect.height:.0f} pt).", 2)
            own = clip * pg.derotation_matrix
            own.normalize()
            t = pg.get_text("text", clip=own, sort=True).rstrip()
            parts.append(f"--- Page {i + 1} ---\n{t}")
    else:
        pdfplumber = need("pdfplumber")
        with pdfplumber.open(src) as pdf:
            pages = parse_pages(opt(a, "--pages"), len(pdf.pages))
            for i in pages:
                t = (pdf.pages[i].extract_text(layout=layout) or "").rstrip()
                if not t.strip():
                    empty.append(i + 1)
                parts.append(f"--- Page {i + 1} ---\n{t}")
    body = "\n\n".join(parts) + "\n"
    note = (f"NOTE: no text on page(s) {empty[:30]} — a scan or a picture; `ocr` it first, or `Read` the pages as images."
            if empty else "")
    if out:
        write_text(out, body)
        print(f"OK: text of {len(pages)} page(s), {len(body)} characters → {out}.")
    else:
        limit = 20000
        print(body[:limit] + (f"\n… ({len(body) - limit} more characters: give an OUT.txt to save all of it)" if len(body) > limit else ""))
    if note:
        print(note)


def cmd_metadata(a):
    """Set the document properties a viewer shows (title, author …); the rest are kept."""
    pypdf = need("pypdf")
    files = positionals(a)
    new = {f"/{k.capitalize()}": opt(a, f"--{k}") for k in ("title", "author", "subject", "keywords")}
    new = {k: v for k, v in new.items() if v is not None}
    if not new:
        die("give at least one of --title, --author, --subject, --keywords.", 2)
    r = reader(files[0])
    w = pypdf.PdfWriter(clone_from=r)
    kept = {k: v for k, v in (r.metadata or {}).items() if isinstance(k, str)}
    w.add_metadata({**kept, **new})
    write(w, files[1])
    print(f"OK: set {', '.join(k[1:].lower() for k in new)} → {files[1]}.")


def merge_source(arg):
    """'paper.pdf:1-3,5' → ('paper.pdf', '1-3,5'); a plain path → (path, None).
    Only a colon followed by page numbers counts (C:\\ on Windows does not)."""
    head, sep, tail = arg.rpartition(":")
    if sep and head and tail and all(c.isdigit() or c in ",- " for c in tail) and not os.path.exists(arg):
        return head, tail
    return arg, None


def cmd_merge(a):
    files = positionals(a)
    if len(files) < 3:
        die("merge needs OUT.pdf and at least two inputs.", 2)
    pypdf = need("pypdf")
    w = pypdf.PdfWriter()
    for src in files[1:]:
        path, spec = merge_source(src)
        r = reader(path)
        # append (not page by page) keeps each file's bookmarks and links.
        w.append(r, pages=parse_pages(spec, len(r.pages)))
    write(w, files[0])
    print(f"OK: merged {len(files) - 1} files → {files[0]} ({len(w.pages)} pages).")


def cmd_split(a):
    pypdf = need("pypdf")
    files = positionals(a)
    r = reader(files[0])
    out_dir = files[1]
    if os.path.exists(out_dir) and not os.path.isdir(out_dir):
        die(f"{out_dir} is a file; split writes into a FOLDER (give a new folder name).", 2)
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(files[0]))[0]
    n = len(r.pages)
    every = int_opt(a, "--every")
    if every:
        ranges = [f"{s + 1}-{min(s + every, n)}" if every > 1 else str(s + 1) for s in range(0, n, every)]
    else:
        ranges = (opt(a, "--ranges") or ",".join(str(i + 1) for i in range(n))).split(",")
    made = []
    for rng in ranges:
        w = pypdf.PdfWriter()
        for i in parse_pages(rng, n):
            w.add_page(r.pages[i])
        out = os.path.join(out_dir, f"{stem}-p{rng.strip()}.pdf")
        write(w, out)
        made.append(out)
    print(f"OK: {len(made)} file(s) in {out_dir}:")
    for m in made[:50]:
        print(f"  {m}")


def cmd_extract(a):
    pypdf = need("pypdf")
    files = positionals(a)
    r = reader(files[0])
    w = pypdf.PdfWriter()
    for i in parse_pages(opt(a, "--pages"), len(r.pages)):  # in the order given: 3,1,2 reorders
        w.add_page(r.pages[i])
    write(w, files[1])
    print(f"OK: {len(w.pages)} page(s) → {files[1]}.")


def cmd_delete(a):
    pypdf = need("pypdf")
    files = positionals(a)
    if not opt(a, "--pages"):
        die("--pages is required: the pages to take out.", 2)
    r = reader(files[0])
    drop = set(parse_pages(opt(a, "--pages"), len(r.pages)))
    keep = [i for i in range(len(r.pages)) if i not in drop]
    if not keep:
        die("that would leave no pages.", 2)
    w = pypdf.PdfWriter()
    w.append(r, pages=keep)
    write(w, files[1])
    print(f"OK: removed {len(drop)} page(s), {len(keep)} left → {files[1]}.")


def cmd_rotate(a):
    pypdf = need("pypdf")
    r = reader(a[0])
    deg = int(opt(a, "--degrees", "90"))
    if deg % 90:
        die("--degrees must be a multiple of 90.", 2)
    chosen = set(parse_pages(opt(a, "--pages"), len(r.pages)))
    w = pypdf.PdfWriter()
    for i, page in enumerate(r.pages):
        if i in chosen:
            page.rotate(deg)
        w.add_page(page)
    write(w, a[1])
    print(f"OK: rotated {len(chosen)} page(s) by {deg}° → {a[1]}.")


def cmd_crop(a):
    """Trim pages to a box or by margins, both as the page is SHOWN (its current
    crop and turn applied — the numbers `render` gives). Nothing is deleted:
    the cut-off part is only no longer shown or printed."""
    files = positionals(a)
    box = parse_box(opt(a, "--box"))
    margins = opt(a, "--margins")
    if bool(box) == bool(margins):
        die("give either --box x0,top,x1,bottom or --margins top,right,bottom,left (points).", 2)
    if margins:
        try:
            m = [float(v) for v in margins.split(",")]
        except ValueError:
            m = []
        if len(m) != 4 or min(m) < 0:
            die("--margins must be four numbers of points: top,right,bottom,left.", 2)
    pymupdf, doc = open_doc(files[0])
    pages = parse_pages(opt(a, "--pages"), len(doc))
    for i in pages:
        pg = doc[i]
        shown = pg.rect  # the visible page, turned as a reader sees it, origin 0,0
        want = pymupdf.Rect(*box) if box else pymupdf.Rect(m[3], m[0], shown.width - m[1], shown.height - m[2])
        if want.is_empty or not shown.contains(want):
            die(f"page {i + 1}: {[round(v, 1) for v in want]} is not inside the page as shown "
                f"({shown.width:.0f}×{shown.height:.0f} pt). Nothing written.")
        # Shown space → the page's own (unturned) space → the MediaBox space
        # set_cropbox takes (its top-left at 0,0).
        own = want * pg.derotation_matrix
        own.normalize()
        pos = pg.cropbox_position
        target = own + (pos.x, pos.y, pos.x, pos.y)
        pg.set_cropbox(target)
    save_doc(doc, files[1], garbage=3, deflate=True)
    print(f"OK: cropped {len(pages)} page(s) → {files[1]}. Render it and look: nothing needed was cut off.")


def shown_box(page, rect):
    """A rectangle in the page's own space → [x0, top, x1, bottom] as the page
    is shown (its crop and /Rotate applied): the numbers `render` images use."""
    r = rect * page.rotation_matrix
    r.normalize()
    return [round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)]


def form_fields(path):
    """Every field, as a person filling the form sees it: its full name
    (parent.child for nested fields), type, page, box as shown, current value,
    and the values it accepts."""
    pymupdf, doc = open_doc(path)
    kinds = {pymupdf.PDF_WIDGET_TYPE_TEXT: "text", pymupdf.PDF_WIDGET_TYPE_CHECKBOX: "checkbox",
             pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON: "radio", pymupdf.PDF_WIDGET_TYPE_COMBOBOX: "choice",
             pymupdf.PDF_WIDGET_TYPE_LISTBOX: "choice", pymupdf.PDF_WIDGET_TYPE_SIGNATURE: "signature"}
    found = {}
    for page in doc:
        for w in page.widgets() or []:
            kind = kinds.get(w.field_type)
            name = w.field_name
            if not kind or not name:
                continue  # a push button holds no value
            box = shown_box(page, w.rect)
            pno = page.number + 1
            if kind == "radio":
                f = found.setdefault(name, {"name": name, "type": "radio", "page": pno, "options": []})
                on = "/" + str(w.on_state())
                f["options"].append({"value": on, "page": pno, "box": box})
                if w.field_value not in (False, None, "", "Off"):
                    f["value"] = on
                continue
            f = found.setdefault(name, {"name": name, "type": kind, "page": pno, "box": box})
            if kind == "checkbox":
                f["on"], f["off"] = "/" + str(w.on_state() or "Yes"), "/Off"
                f["value"] = f["on"] if w.field_value not in (False, None, "", "Off") else "/Off"
            elif kind == "choice":
                f["options"] = [{"value": str(o[0]), "text": str(o[1])} if isinstance(o, (list, tuple)) else {"value": str(o), "text": str(o)}
                                for o in (w.choice_values or [])]
                if w.field_value not in (None, ""):
                    f["value"] = str(w.field_value)
            elif w.field_value not in (None, ""):
                f["value"] = str(w.field_value)
    return doc, sorted(found.values(), key=lambda f: (
        f["page"], (f.get("box") or f["options"][0]["box"])[1], (f.get("box") or f["options"][0]["box"])[0]))


def cmd_fields(a):
    _, fields = form_fields(a[0])
    if not fields:
        print("No fillable form fields. For a flat form: `structure` gives the positions of its "
              "labels, lines and boxes; write them to a fields JSON and run `overlay`.")
        return
    print(f"{len(fields)} field(s), in reading order; boxes are points from the page's top-left as `render` shows it. "
          f"`render` the pages and match each box to its label to know what a field is for. "
          f"Fill with: python \"{os.path.abspath(__file__)}\" fill IN OUT values.json")
    for f in fields:
        line = f"  {f['name']!r}: {f['type']}, page {f['page']}" + (f", box {f['box']}" if f.get("box") else "")
        if f["type"] == "checkbox":
            line += f" — true ticks it ({f['on']!r}), false clears it"
        elif f["type"] == "radio":
            line += " — one of: " + ", ".join(f"{o['value']!r} (page {o['page']}, box {o['box']})" for o in f["options"])
        elif f["type"] == "choice" and f["options"]:
            line += " — one of: " + ", ".join(repr(o["value"]) + (f" ({o['text']!r})" if o["text"] != o["value"] else "") for o in f["options"])
        elif f["type"] == "signature":
            line += " — signing is the user's to do; leave it empty"
        if f.get("value") not in (None, "", "/Off"):
            line += f", now {f['value']!r}"
        print(line)


def _checked_value(f, v):
    """The value to store, or None when the field does not accept `v`."""
    if f["type"] == "checkbox":
        if v is True or v in (f["on"], f["on"].lstrip("/")):
            return True
        if v is False or v in (f["off"], "Off", "", None):
            return False
        return None
    if f["type"] == "radio":
        for o in f["options"]:
            if v in (o["value"], o["value"].lstrip("/")):
                return o["value"]
        return None
    if f["type"] == "choice":
        for o in f["options"]:
            if v in (o["value"], o["text"]):
                return o["value"]
        return None if f["options"] else str(v)
    if f["type"] == "signature":
        return None
    return "" if v is None else str(v)


UNICODE_FRAME = re.compile(r"1 0 0 -1 -?0 (?P<h>[\d.]+) cm\s+q\s+(?P<clip>[\d.]+ [\d.]+ [\d.]+ [\d.]+) re\s+W n")
RUN_POS = re.compile(r"((?:1|\.\d+|0\.\d+) 0 0 -(?:1|\.\d+|0\.\d+) [\d.]+ )([\d.]+)( Tm)")  # 1 0 0 -1, or squeezed (.99999997)


def fix_unicode_appearance(doc, w):
    """PyMuPDF 1.x draws a one-line value with letters outside Latin-1 in its
    own coordinate frame (y down) with the baseline past the field's bottom
    (21.6 in a 20 pt field) and a clip below the field: a reader sees the top
    of the letters or nothing. Put every run's baseline (a mixed value has one
    run per font) where it puts Latin text — half the height plus 0.3 × the
    size, from the top — and clip to the field."""
    if w.field_flags & 4096:  # a multi-line text area lays out lines itself
        return
    ap = doc.xref_get_key(w.xref, "AP/N")
    if ap[0] != "xref":
        return
    xref = int(ap[1].split()[0])
    stream = doc.xref_stream(xref).decode("latin-1")
    m = UNICODE_FRAME.search(stream)
    if not m:
        return  # another layout (PyMuPDF 2.x): left as it is, the check below judges it
    h = float(m["h"])
    sizes = [float(x) for x in re.findall(r"/\S+ ([\d.]+) Tf", stream[m.end():])]
    if not sizes:
        return
    size = max(sizes)
    ys = [float(y) for _, y, _ in RUN_POS.findall(stream[m.end():])]
    if not ys or len(set(ys)) > 1:
        return  # wrapped onto several lines: left alone, the check below reports it
    if all(y <= h - 1 and y - 0.7 * size >= 1 for y in ys):
        return  # already inside
    baseline = f"{h / 2 + 0.3 * size:g}"
    body = RUN_POS.sub(lambda r: r.group(1) + baseline + r.group(3), stream[m.end():])
    fixed = stream[:m.start("clip")] + f"1 1 {float(w.rect.width) - 2:g} {h - 2:g}" + stream[m.end("clip"):m.end()] + body
    doc.update_stream(xref, fixed.encode("latin-1"))


def cmd_fill(a):
    pymupdf = load_pymupdf()
    INPUTS.append(a[2])
    with open(a[2], encoding="utf-8") as fh:
        values = json.load(fh)
    if not isinstance(values, dict):
        die("VALUES.json must be one object: {\"exact field name\": value, …}.", 2)
    doc, fields = form_fields(a[0])
    by_name = {f["name"]: f for f in fields}
    problems, ready = [], {}
    for name, v in values.items():
        f = by_name.get(name)
        if not f:
            problems.append(f"{name!r}: no such field — run `fields` and use the exact name")
            continue
        ok = _checked_value(f, v)
        if ok is None:
            allowed = {"checkbox": lambda: [True, False],
                       "radio": lambda: [o["value"] for o in f["options"]],
                       "choice": lambda: [o["value"] for o in f["options"]],
                       "signature": lambda: ["(none: the user signs)"]}[f["type"]]()
            problems.append(f"{name!r} ({f['type']}): {v!r} is not allowed; use one of {allowed}")
            continue
        ready[name] = ok
    if problems:
        die("nothing written —\n  " + "\n  ".join(problems[:30]))
    # A checkbox's or radio group's value is a NAME (/Yes, /Choice2), on the
    # field that carries the /T — the widget itself, or its parent when the
    # field is nested. PyMuPDF versions differ (2.0 writes it as text on a
    # nested field), so it is set here, after PyMuPDF draws the widget.
    button_values = {}

    def field_xref(w):
        if doc.xref_get_key(w.xref, "T")[0] != "null":
            return w.xref
        parent = doc.xref_get_key(w.xref, "Parent")
        return int(parent[1].split()[0]) if parent[0] == "xref" else w.xref

    for page in doc:
        for w in page.widgets() or []:
            if w.field_name not in ready:
                continue
            v = ready[w.field_name]
            if w.field_type == pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON:
                on = "/" + str(w.on_state())
                w.field_value = on == v
                w.update()
                button_values[field_xref(w)] = v
                doc.xref_set_key(w.xref, "AS", on if on == v else "/Off")
                continue
            if w.field_type == pymupdf.PDF_WIDGET_TYPE_CHECKBOX:
                on = "/" + str(w.on_state() or "Yes")
                w.field_value = bool(v)
                w.update()
                button_values[field_xref(w)] = on if v else "/Off"
                doc.xref_set_key(w.xref, "AS", on if v else "/Off")
                continue
            w.field_value = v
            if not w.text_fontsize:
                # "Auto" size: the largest that fits the
                # field's height and, on one line, its width (PyMuPDF 1.x drew
                # letters outside Latin-1 at size 0 — stored but invisible).
                size = min(11.0, w.rect.height * 0.7)
                if isinstance(v, str) and v and not (w.field_flags & 4096):
                    # Measured on the wider of the two fonts PyMuPDF may draw
                    # with, plus a margin: a value that does not fit is wrapped
                    # onto a line the field does not show.
                    per_pt = max(pymupdf.Font("helv").text_length(v, fontsize=1),
                                 pymupdf.Font("cjk").text_length(v, fontsize=1)) * 1.1
                    if per_pt:
                        size = min(size, (w.rect.width - 6) / per_pt)
                w.text_fontsize = max(6.0, round(size, 1))
            w.update()  # redraws the field, so every viewer shows the value
            if isinstance(v, str) and any(ord(c) > 0xFF for c in v):
                fix_unicode_appearance(doc, w)
    for xref, v in button_values.items():
        doc.xref_set_key(xref, "V", v)
    # NeedAppearances off (also when the form came with it on): each field now
    # carries a drawing of its value, and the flag makes a viewer redraw
    # fields its own way — MuPDF 1.x redraws a non-Latin value below the
    # field, undoing the repair above.
    if doc.need_appearances():
        doc.need_appearances(False)
    save_doc(doc, a[1], garbage=3, deflate=True)
    # Read it back: a value that did not stick is a failure, not a success.
    _, after = form_fields(a[1])
    now = {f["name"]: f.get("value") for f in after}
    wrong = []
    for name, v in ready.items():
        f = by_name[name]
        want = (f["on"] if v else "/Off") if f["type"] == "checkbox" else v
        if (now.get(name) or ("/Off" if f["type"] == "checkbox" else "")) != want:
            wrong.append(f"{name!r}: wanted {want!r}, the file has {now.get(name)!r}")
    # …and visible, where it belongs: the characters each filled field draws
    # (a copy of the output with the pages' own printing removed, so a label
    # or a placeholder printed under a field is not taken for its value) must
    # all be there and inside the field. Text extraction alone is not enough:
    # it reads a value drawn past the field's edge, which a reader sees cut.
    shown = pymupdf.open(a[1])
    for page in shown:
        for c in page.get_contents():
            shown.update_stream(c, b"")
    for page in shown:
        chars = [dict(ch, size=sp["size"]) for b in page.get_text("rawdict")["blocks"] for l in b.get("lines", [])
                 for sp in l["spans"] for ch in sp["chars"] if ch["c"].strip()]
        for w in page.widgets() or []:
            v = ready.get(w.field_name)
            if not (isinstance(v, str) and v.strip()) or w.field_type not in (pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.PDF_WIDGET_TYPE_COMBOBOX):
                continue
            box = w.rect  # text positions come in the page's own (unturned) space, like the widget's
            # This field's characters: drawn over its box (a neighbour's are over its own).
            mine = [c for c in chars if pymupdf.Rect(c["bbox"]).intersects(box)
                    and box.x0 - 1 <= c["origin"][0] <= box.x1 + 1]
            where = f"(page {page.number + 1})"
            # Characters count one to one only in scripts drawn letter by
            # letter; Indic, Arabic, Hebrew or Thai shaping extracts differently.
            simple = all(ord(c) < 0x0590 or 0x2E80 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7AF or 0xFF00 <= ord(c) <= 0xFFEF
                         for c in v)
            want = len("".join(v.split())) if simple else 0
            if not mine:
                wrong.append(f"{w.field_name!r}: stored, but its text does not show in the field {where}")
            elif any(c["origin"][1] > box.y1 + 0.5 or c["origin"][1] - 0.7 * c["size"] < box.y0 - 1 for c in mine):
                wrong.append(f"{w.field_name!r}: its text is drawn past the field's top or bottom, so it shows cut off "
                             f"{where} — the field's font is too big for it")
            elif any(c["bbox"][2] > box.x1 + 0.5 for c in mine) or (want >= 4 and len(mine) < 0.85 * want):
                wrong.append(f"{w.field_name!r}: the value is too long for the field and shows cut off {where} — "
                             "shorten it (an abbreviation the user agrees to) or say it does not fit")
    shown.close()
    if wrong:
        os.remove(a[1])
        die("the filled copy is not right, so it was removed —\n  " + "\n  ".join(wrong[:20]))
    print(f"OK: filled {len(ready)} field(s) → {a[1]} (each value read back). Render it and look before saying it is done.")


def cmd_tables(a):
    pdfplumber = need("pdfplumber")
    src = positionals(a)[0]
    reader(src)
    found, by_text = [], False

    def collect(settings=None):
        out = []
        with pdfplumber.open(src) as pdf:
            for i in parse_pages(opt(a, "--pages"), len(pdf.pages)):
                for t in pdf.pages[i].extract_tables(settings or {}):
                    rows = [[("" if c is None else str(c).replace("\n", " ").strip()) for c in row] for row in t or []]
                    rows = [row for row in rows if any(row)]  # text alignment yields blank spacer rows
                    # A real table: two rows or more, two columns or more, some cells filled.
                    if len(rows) >= 2 and max(len(r) for r in rows) >= 2 and sum(1 for r in rows for c in r if c) >= 4:
                        out.append((i + 1, rows))
        return out

    found = collect()
    if not found:
        # Many tables (most in papers) have no ruled lines: find columns by text alignment.
        found = collect({"vertical_strategy": "text", "horizontal_strategy": "text", "snap_tolerance": 3})
        by_text = bool(found)
    if not found:
        print("No tables found (a scanned page has none to find — `ocr` it, or `Read` its pages as images).")
        return
    if by_text:
        print("NOTE: no ruled tables, so these were found by text alignment: render the page and check the "
              "columns and rows match before using them (text beside a table can be taken in as a row).")
    for n, (page, rows) in enumerate(found, 1):
        print(f"\nTable {n} (page {page}):")
        print("| " + " | ".join(rows[0]) + " |")
        print("|" + "---|" * len(rows[0]))
        for row in rows[1:]:
            print("| " + " | ".join(row) + " |")
    stem = os.path.splitext(os.path.basename(src))[0]
    csv_dir, xlsx = opt(a, "--csv"), opt(a, "--xlsx")
    if csv_dir:
        import csv
        os.makedirs(csv_dir, exist_ok=True)
        for n, (page, rows) in enumerate(found, 1):
            out = os.path.join(csv_dir, f"{stem}-p{page}-table{n}.csv")

            def fill(tmp, rows=rows):
                with open(tmp, "w", newline="", encoding="utf-8-sig") as f:  # BOM: Excel opens accents right
                    csv.writer(f).writerows(rows)
            atomic(out, fill)
            print(f"  saved {out}")
    if xlsx:
        openpyxl = need("openpyxl")
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        for n, (page, rows) in enumerate(found, 1):
            ws = wb.create_sheet(f"Table {n} (p{page})"[:31])
            for row in rows:
                ws.append([_cell(c) for c in row])
            for c in ws[1]:
                c.font = openpyxl.styles.Font(bold=True)
        atomic(xlsx, wb.save)
        print(f"  saved {xlsx} ({len(found)} sheet(s), one per table)")
    print("Check the numbers against the page before relying on them: merged cells and wrapped headers can shift.")


NUMBER = re.compile(r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")


def _cell(text):
    """A cell that is plainly a number becomes one in the spreadsheet
    ("1,234.5" → 1234.5). Anything that might be a code stays text: a leading
    zero (02139, -05), a trailing decimal zero (3.10, a section or version),
    more digits than a spreadsheet keeps (15), or commas that are not
    thousands (1,2 or a European 12,5)."""
    t = text.strip()
    if not NUMBER.fullmatch(t):
        return text
    plain = t.replace(",", "")
    digits = plain.lstrip("-")
    whole, _, frac = digits.partition(".")
    if (len(whole) > 1 and whole.startswith("0")) or frac.endswith("0") or len(whole + frac) > 15:
        return text
    return float(plain) if frac else int(plain)


def cmd_annotations(a):
    """Comments, notes and highlights a reader added, with the text each one marks."""
    files = positionals(a)
    pymupdf, doc = open_doc(files[0])
    marks = {"Highlight", "Underline", "StrikeOut", "Squiggly"}
    skip = {"Link", "Widget", "Popup"}
    lines, n = [], 0
    for i in parse_pages(opt(a, "--pages"), len(doc)):
        page = doc[i]
        for an in page.annots() or []:
            kind = an.type[1]
            if kind in skip:
                continue
            info = an.info or {}
            marked = ""
            if kind in marks and an.vertices:
                v = an.vertices
                quads = [pymupdf.Quad(v[k:k + 4]) for k in range(0, len(v) - 3, 4)]
                marked = " ".join(page.get_textbox(q.rect).strip() for q in quads)
                marked = " ".join(marked.split())
            who = info.get("title") or ""
            when = (info.get("modDate") or info.get("creationDate") or "")[2:10]
            when = f"{when[:4]}-{when[4:6]}-{when[6:8]}" if len(when) == 8 and when.isdigit() else ""
            head = f"- p.{i + 1} {kind}" + (f" ({', '.join(x for x in (who, when) if x)})" if who or when else "")
            body = (f": “{marked}”" if marked else "") + (f" — {info['content'].strip()}" if (info.get("content") or "").strip() else "")
            lines.append(head + body)
            n += 1
    if not lines:
        print("No comments or highlights in this PDF.")
        return
    text = f"# Annotations in {os.path.basename(files[0])}\n\n" + "\n".join(lines) + "\n"
    if len(files) > 1:
        write_text(files[1], text)
        print(f"OK: {n} annotation(s) → {files[1]}.")
    else:
        print(text)


def cmd_render(a):
    try:
        import pymupdf
    except ImportError:
        pymupdf = need("pymupdf")
    files = positionals(a)
    INPUTS.append(files[0])
    if not os.path.exists(files[0]):
        die(f"{files[0]} does not exist.")
    doc = pymupdf.open(files[0])
    box = parse_box(opt(a, "--box"))
    # A zoomed area is for reading positions off a scan: sharper by default.
    dpi = int_opt(a, "--dpi", 200 if box else 80, minimum=20)
    if dpi > 600:
        die("--dpi above 600 makes huge images; 300 is plenty to read small print.", 2)
    # A temp folder by default: page images are scratch, not the user's.
    out_dir = files[1] if len(files) > 1 else tempfile.mkdtemp(prefix="multilo-preview-")
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(files[0]))[0]
    pages = parse_pages(opt(a, "--pages"), len(doc))[:20]
    shown = []
    print(f"RENDERED {len(pages)} of {len(doc)} page(s) at {dpi} dpi. LOOK at them with `Read`:")
    for i in pages:
        if box:
            clip = pymupdf.Rect(*box) & doc[i].rect
            if clip.is_empty:
                die(f"--box {box} is outside page {i + 1} ({doc[i].rect.width:.0f}×{doc[i].rect.height:.0f} pt).", 2)
            out = os.path.join(out_dir, f"{stem}-page{i + 1}-x{clip.x0:g}-y{clip.y0:g}.png")
            doc[i].get_pixmap(dpi=dpi, clip=clip).save(out)
        else:
            out = os.path.join(out_dir, f"{stem}-page{i + 1}.png")
            doc[i].get_pixmap(dpi=dpi).save(out)
        print(f"  {out}")
        shown.append(out)
    k = 72 / dpi
    if box:
        print(f"Positions: a pixel (px, py) in these images is the point ({box[0]:g} + px × {k:.4g}, "
              f"{box[1]:g} + py × {k:.4g}) from the page's top-left.")
    else:
        print(f"Positions: points = pixels × {k:.4g} (72 ÷ {dpi}), from the page's top-left.")
    second_look(shown, os.path.basename(files[0]))


def load_pymupdf():
    try:
        import pymupdf
    except ImportError:
        pymupdf = need("pymupdf")
    return pymupdf


def open_doc(path):
    pymupdf = load_pymupdf()
    INPUTS.append(path)
    if not os.path.exists(path):
        die(f"{path} does not exist.")
    try:
        doc = pymupdf.open(path)
    except Exception as e:  # noqa: BLE001
        die(f"{path} is not a readable PDF ({e}).")
    if doc.needs_pass and not doc.authenticate(""):
        die(f"{path} is password-protected; ask the user for the password, then `decrypt` it to a copy.")
    return pymupdf, doc


def cmd_structure(a):
    """Where a flat form's parts are, in points from the TOP-left of the page as
    shown (its crop and turn applied) — the numbers `render`, `fields` and
    `overlay` use."""
    pymupdf, doc = open_doc(a[0])
    out = {"coordinates": "PDF points from the top-left of the page as shown: [x0, top, x1, bottom]", "pages": []}
    for i in parse_pages(opt(a, "--pages"), len(doc)):
        pg = doc[i]
        labels = []
        for block in pg.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(sp["text"] for sp in line["spans"]).strip()
                if text:
                    labels.append({"text": text, "box": shown_box(pg, pymupdf.Rect(line["bbox"]))})
        labels.sort(key=lambda l: (round(l["box"][1]), l["box"][0]))
        lines, boxes = [], []
        for d in pg.get_drawings():
            for item in d["items"]:
                if item[0] == "l":
                    r = pymupdf.Rect(item[1], item[2])
                elif item[0] == "re":
                    r = pymupdf.Rect(item[1])
                else:
                    continue
                r = r * pg.rotation_matrix
                r.normalize()
                if r.height <= 2 and r.width > 20:
                    line = [round(r.x0, 1), round(r.y0, 1), round(r.x1, 1)]
                    if line not in lines:
                        lines.append(line)
                elif 5 <= r.width <= 25 and 5 <= r.height <= 25 and abs(r.width - r.height) <= 3:
                    box = [round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)]
                    if box not in boxes:
                        boxes.append(box)
        out["pages"].append({"page": i + 1, "width": round(pg.rect.width, 1), "height": round(pg.rect.height, 1),
                             "labels": labels, "underlines": lines, "checkboxes": boxes})
    if not any(p["labels"] for p in out["pages"]):
        out["note"] = ("No text found: a scanned form. `render` it, read the positions off the image "
                       "(`render` prints how pixels become points; `--box` zooms in), then `overlay` and render again.")
    print(json.dumps(out, indent=1, ensure_ascii=False))


def cmd_overlay(a):
    """FIELDS.json: {"fields": [{"page": 1, "box": [x0, top, x1, bottom], "text": "…",
    "size": 10}]} — points from the page's top-left, as `structure` prints them.
    A checkbox is a box with "text": "X"."""
    pymupdf, doc = open_doc(a[0])
    INPUTS.append(a[2])
    with open(a[2], encoding="utf-8") as f:
        fields = json.load(f).get("fields", [])
    # Helvetica for Western text; a value with other letters (Łukasz, Жанна,
    # 中文) gets PyMuPDF's built-in Unicode font, or it would not show.
    uni = pymupdf.Font("cjk")

    def font_for(value):
        return ("helv", pymupdf.Font("helv")) if all(ord(c) < 0x100 for c in value) else ("F-uni", uni)

    def width_of(value, size):
        return font_for(value)[1].text_length(value, fontsize=size)
    problems = []
    for n, fl in enumerate(fields, 1):
        page, box = fl.get("page"), fl.get("box")
        if not isinstance(page, int) or not 1 <= page <= len(doc):
            problems.append(f"field {n}: page {page!r} is not 1–{len(doc)}")
            continue
        if not (isinstance(box, list) and len(box) == 4 and box[0] < box[2] and box[1] < box[3]):
            problems.append(f"field {n}: box must be [x0, top, x1, bottom] with x0<x1, top<bottom")
            continue
        rect = doc[page - 1].rect
        if box[0] < 0 or box[1] < 0 or box[2] > rect.width or box[3] > rect.height:
            problems.append(f"field {n}: box {box} is off the page ({rect.width:.0f}×{rect.height:.0f})")
        size = fl.get("size", 10)
        if box[3] - box[1] < size:
            problems.append(f"field {n}: box is {box[3] - box[1]:.1f} pt tall, too short for {size} pt text")
    for i, f1 in enumerate(fields):
        for f2 in fields[i + 1:]:
            if f1.get("page") == f2.get("page") and all(isinstance(f.get("box"), list) for f in (f1, f2)):
                b1, b2 = f1["box"], f2["box"]
                if b1[0] < b2[2] and b2[0] < b1[2] and b1[1] < b2[3] and b2[1] < b1[3]:
                    problems.append(f"boxes overlap on page {f1['page']}: {b1} and {b2}")
    if problems:
        die("nothing written —\n  " + "\n  ".join(problems[:20]))
    for n, fl in enumerate(fields, 1):
        x0, top, x1, bottom = fl["box"]
        size, value = fl.get("size", 10), str(fl.get("text", ""))
        width = width_of(value, size)
        if width > x1 - x0 - 2:
            die(f"field {n}: {value!r} is {width:.0f} pt wide, its box {x1 - x0:.0f} pt — "
                "widen the box or use a smaller size. Nothing written.")
    for fl in fields:
        x0, top, x1, bottom = fl["box"]
        size, value = fl.get("size", 10), str(fl.get("text", ""))
        width = width_of(value, size)
        # A short box (a checkbox) gets its mark centred; a field starts at the left.
        x = x0 + (x1 - x0 - width) / 2 if x1 - x0 < 3 * size else x0 + 2
        baseline = bottom - max(1.5, (bottom - top - size) / 2) - size * 0.2
        page = doc[fl["page"] - 1]
        name, font = font_for(value)
        if name == "F-uni" and name not in [f[4] for f in page.get_fonts()]:
            page.insert_font(fontname=name, fontbuffer=font.buffer)
        # Boxes are as the page is shown; a turned page writes in its own
        # space, turned the same way (as `ocr` does).
        at = pymupdf.Point(x, baseline) * page.derotation_matrix
        page.insert_text(at, value, fontsize=size, fontname=name, color=(0, 0, 0), rotate=page.rotation)
    save_doc(doc, a[1], garbage=3, deflate=True)
    print(f"OK: wrote {len(fields)} field(s) onto the form → {a[1]}. Render it and LOOK: "
          "every value inside its box, none on a label.")


def cmd_watermark(a):
    text = opt(a, "--text")
    if not text:
        die("--text is required (e.g. --text \"DRAFT\").", 2)
    pymupdf, doc = open_doc(a[0])
    pages = parse_pages(opt(a, "--pages"), len(doc))
    for i in pages:
        pg = doc[i]
        r = pg.rect
        size = min(r.width, r.height) / max(4, len(text)) * 1.6
        width = pymupdf.get_text_length(text, fontname="helv", fontsize=size)
        centre = pymupdf.Point(r.width / 2, r.height / 2)
        start = pymupdf.Point(centre.x - width / 2, centre.y + size / 3)
        pg.insert_text(start, text, fontsize=size, fontname="helv", color=(0.6, 0.6, 0.6),
                       fill_opacity=0.25, morph=(centre, pymupdf.Matrix(-45)), overlay=True)
    save_doc(doc, a[1], garbage=3, deflate=True)
    print(f"OK: watermarked {len(pages)} page(s) with {text!r} → {a[1]}.")


def cmd_stamp(a):
    """Lay one page of another PDF (a letterhead, a logo, a signature block, an
    approved stamp) over — or under — chosen pages, scaled to fit."""
    files = positionals(a)
    if len(files) < 3:
        die("stamp needs IN.pdf OUT.pdf STAMP.pdf.", 2)
    pymupdf, doc = open_doc(files[0])
    _, src = open_doc(files[2])
    sp = int_opt(a, "--stamp-page", 1)
    if sp > len(src):
        die(f"--stamp-page {sp}: {files[2]} has {len(src)} page(s).", 2)
    under = "--under" in a
    pages = parse_pages(opt(a, "--pages"), len(doc))
    for i in pages:
        doc[i].show_pdf_page(doc[i].rect, src, sp - 1, overlay=not under, keep_proportion=True)
    save_doc(doc, files[1], garbage=3, deflate=True)
    print(f"OK: {'under' if under else 'over'}laid page {sp} of {files[2]} on {len(pages)} page(s) → {files[1]}. "
          "Render it and look: nothing covered that should show.")


def cmd_encrypt(a):
    pypdf = need("pypdf")
    from pypdf.constants import UserAccessPermissions as P
    files = positionals(a)
    pw, owner = opt(a, "--password"), opt(a, "--owner-password")
    limits = [f for f in ("--no-print", "--no-copy", "--no-modify") if f in a]
    if not pw and not limits:
        die("give --password (needed to open it) and/or --no-print / --no-copy / --no-modify — "
            "only passwords the user gave you.", 2)
    if limits and not owner:
        die("restrictions need an --owner-password (the one that lifts them), different from --password.", 2)
    if limits and owner == pw:
        die("--owner-password must differ from --password, or anyone who can open it can lift the restrictions.", 2)
    perms = P.all()
    if "--no-print" in a:
        perms &= ~(P.PRINT | P.PRINT_TO_REPRESENTATION)
    if "--no-copy" in a:
        perms &= ~(P.EXTRACT | P.EXTRACT_TEXT_AND_GRAPHICS)
    if "--no-modify" in a:
        perms &= ~(P.MODIFY | P.ADD_OR_MODIFY | P.ASSEMBLE_DOC | P.FILL_FORM_FIELDS)
    w = pypdf.PdfWriter(clone_from=reader(files[0]))
    w.encrypt(user_password=pw or "", owner_password=owner or pw, algorithm="AES-256", permissions_flag=perms)
    write(w, files[1])
    what = ["needs the password to open" if pw else "opens without a password"]
    if limits:
        what.append("blocks " + ", ".join(x[5:] + "ing" if x != "--no-copy" else "copying text" for x in limits).replace("modifying", "editing")
                    + " in viewers that honour PDF restrictions")
    print(f"OK: {files[1]} {'; '.join(what)} (AES-256).")


def cmd_decrypt(a):
    pypdf = need("pypdf")
    if not os.path.exists(a[0]):
        die(f"{a[0]} does not exist.")
    r = pypdf.PdfReader(a[0])
    if not r.is_encrypted:
        die(f"{a[0]} is not password-protected.")
    if not r.decrypt(opt(a, "--password") or ""):
        die("wrong password — ask the user for the right one.")
    write(pypdf.PdfWriter(clone_from=r), a[1])
    print(f"OK: wrote an unprotected copy → {a[1]}.")


def cmd_compress(a):
    """A smaller copy: unused objects dropped, streams compressed, and with
    --image-dpi pictures above that resolution resampled down to it."""
    files = positionals(a)
    pymupdf, doc = open_doc(files[0])
    dpi = int_opt(a, "--image-dpi", None, minimum=50)
    if dpi:
        doc.rewrite_images(dpi_threshold=int(dpi * 1.3), dpi_target=dpi, quality=80)
    save_doc(doc, files[1], garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, clean=True, use_objstms=1)
    before, after = os.path.getsize(files[0]), os.path.getsize(files[1])
    change = (1 - after / before) * 100 if before else 0
    if after < before:
        print(f"OK: {size_text(before)} → {size_text(after)} ({change:.0f}% smaller) → {files[1]}.")
    else:
        print(f"OK: wrote {files[1]}, but it is not smaller ({size_text(before)} → {size_text(after)}): "
              "the file was already compact" + ("" if dpi else "; --image-dpi 150 shrinks large pictures") + ".")
    if dpi:
        print("Pictures were resampled: render a page with a figure and check it is still sharp enough.")


def cmd_repair(a):
    """A damaged PDF (it will not open, or pages are missing): rebuilt into a clean copy."""
    files = positionals(a)
    pymupdf = load_pymupdf()
    INPUTS.append(files[0])
    if not os.path.exists(files[0]):
        die(f"{files[0]} does not exist.")
    try:
        doc = pymupdf.open(files[0])
    except Exception as e:  # noqa: BLE001
        die(f"{files[0]} is too damaged to read ({e}). Ask for another copy of it.")
    if doc.needs_pass:
        die(f"{files[0]} is password-protected; `decrypt` it first with the user's password.")
    repaired = doc.is_repaired
    bad = []
    for i, page in enumerate(doc):
        try:
            page.get_text()
        except Exception:  # noqa: BLE001
            bad.append(i + 1)
    save_doc(doc, files[1], garbage=4, deflate=True, clean=True)
    check = pymupdf.open(files[1])
    print(f"OK: {'rebuilt a damaged file' if repaired else 'the file was not damaged; wrote a cleaned copy'} — "
          f"{len(check)} page(s) → {files[1]}." + (f" Pages {bad[:20]} could not be read and may be blank." if bad else ""))


def cmd_images(a):
    pymupdf, doc = open_doc(a[0])
    os.makedirs(a[1], exist_ok=True)
    stem = os.path.splitext(os.path.basename(a[0]))[0]
    seen, saved = set(), []
    for i in parse_pages(opt(a, "--pages"), len(doc)):
        for img in doc[i].get_images(full=True):
            xref = img[0]
            if xref in seen:
                continue
            seen.add(xref)
            info = doc.extract_image(xref)
            if info["width"] < 32 or info["height"] < 32:
                continue  # rules, bullets, spacer pixels
            out = os.path.join(a[1], f"{stem}-p{i + 1}-{len(saved) + 1}.{info['ext']}")
            with open(out, "wb") as f:
                f.write(info["image"])
            saved.append(out)
    print(f"OK: {len(saved)} image(s) saved" + (":" if saved else " (none bigger than an icon)."))
    for s_ in saved[:50]:
        print(f"  {s_}")


OCR_DPI = 300


def _display_pixmap(pymupdf, page):
    """The page as a reader sees it (its /Rotate applied), at OCR resolution."""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(OCR_DPI / 72, OCR_DPI / 72))
    pix.set_dpi(OCR_DPI, OCR_DPI)
    return pix


def _ocr_lines_tesseract(pymupdf, page, lang):
    """Words and boxes in DISPLAY points, read by Tesseract (through PyMuPDF)."""
    ocr = pymupdf.open("pdf", _display_pixmap(pymupdf, page).pdfocr_tobytes(language=lang))
    # That one-page PDF is the pixmap at OCR_DPI, so its points are display points.
    return [((w[0], w[1], w[2], w[3]), w[4]) for w in ocr[0].get_text("words")]


_RAPID = None


def _ocr_lines_rapidocr(pymupdf, page, lang):
    """Text lines and boxes in DISPLAY points, read by RapidOCR (pure pip)."""
    global _RAPID
    if _RAPID is None:
        try:
            import rapidocr_onnxruntime  # noqa: F401
        except ImportError:
            print("Setting up the OCR engine (one time, a download of about 60 MB)…", flush=True)
        try:
            _RAPID = need("rapidocr_onnxruntime").RapidOCR()
        except Exception as e:  # noqa: BLE001
            die(f"the OCR engine could not be installed ({e}). `Read` still shows the pages "
                "as images; Tesseract (tesseract-ocr.github.io) also works if the user installs it.")
    result, _ = _RAPID(_display_pixmap(pymupdf, page).tobytes("png"))
    k = 72 / OCR_DPI
    out = []
    for quad, text, _score in result or []:
        xs = [pt[0] * k for pt in quad]
        ys = [pt[1] * k for pt in quad]
        out.append(((min(xs), min(ys), max(xs), max(ys)), text))
    return out


def find_tesseract(pymupdf):
    try:
        return bool(pymupdf.get_tessdata())
    except Exception:  # noqa: BLE001 — no Tesseract language data on this machine
        return False


def cmd_ocr(a):
    pymupdf, doc = open_doc(a[0])
    lang = opt(a, "--lang", "eng")
    engine = opt(a, "--engine") or ("tesseract" if find_tesseract(pymupdf) else "rapidocr")
    if engine == "tesseract" and not find_tesseract(pymupdf):
        die("Tesseract is not installed here; leave out --engine to use the built-in engine.")
    if engine == "rapidocr" and lang not in ("eng", "chi_sim", "en", "zh"):
        print(f"NOTE: the built-in engine reads English and Chinese; for {lang!r} the user can "
              "install Tesseract with that language, then run this again.")
    read = _ocr_lines_tesseract if engine == "tesseract" else _ocr_lines_rapidocr
    done, skipped, words = [], [], 0
    for i in parse_pages(opt(a, "--pages"), len(doc)):
        page = doc[i]
        if "--force" not in a and len(page.get_text().strip()) > 20:
            skipped.append(i + 1)  # it already has a text layer
            continue
        lines = read(pymupdf, page, lang)
        for (x0, y0, x1, y1), value in lines:
            value = str(value).strip()
            if not value or x1 - x0 < 1 or y1 - y0 < 1:
                continue
            # Invisible text (render mode 3) sized to the word's box, so
            # selecting and searching land on the printed word. Boxes are in
            # display points; a page with /Rotate takes them back to its own
            # space and writes the text turned the same way.
            size = (y1 - y0) * 0.85
            size = min(size, size * (x1 - x0) / (pymupdf.get_text_length(value, fontname="helv", fontsize=size) or 1))
            at = pymupdf.Point(x0, y1 - (y1 - y0) * 0.2) * page.derotation_matrix
            page.insert_text(at, value, fontsize=size, fontname="helv", render_mode=3, rotate=page.rotation)
            words += len(value.split())
        done.append(i + 1)
    if not done:
        die("every chosen page already has text — nothing to OCR (`--force` reads them again).")
    save_doc(doc, a[1], garbage=3, deflate=True)
    print(f"OK: {engine} read {words} word(s) on {len(done)} page(s) → {a[1]}"
          + (f"; pages {skipped[:20]} already had text and were left as they were" if skipped else "") + ".")
    sample = " ".join(pymupdf.open(a[1])[done[0] - 1].get_text().split())[:300]
    print(f"Page {done[0]} now reads: {sample or '(nothing — a blank page or an unreadable scan)'}")
    print("OCR makes mistakes: check names and numbers against the page image before quoting them.")


def second_look(images, what):
    """The reviewer call, ready to send."""
    import json
    prompt = "Rendered pages of " + what + ":\n" + "\n".join(images)
    call = {"subagent_type": "visual-review", "description": "Look at the rendered pages", "prompt": prompt}
    print("NEXT — a second look, before you say it is done (a file you made or changed): call\n"
          f"  Agent {json.dumps(call, ensure_ascii=False)}\n"
          "and fix what it finds that you can see too. Your own look does not replace it.")


COMMANDS = {
    "info": (cmd_info, 1), "text": (cmd_text, 1), "metadata": (cmd_metadata, 2),
    "merge": (cmd_merge, 3), "split": (cmd_split, 2), "extract": (cmd_extract, 2), "delete": (cmd_delete, 2),
    "rotate": (cmd_rotate, 2), "crop": (cmd_crop, 2), "fields": (cmd_fields, 1), "fill": (cmd_fill, 3),
    "tables": (cmd_tables, 1), "annotations": (cmd_annotations, 1), "render": (cmd_render, 1),
    "structure": (cmd_structure, 1), "overlay": (cmd_overlay, 3), "watermark": (cmd_watermark, 2),
    "stamp": (cmd_stamp, 3), "encrypt": (cmd_encrypt, 2), "decrypt": (cmd_decrypt, 2),
    "compress": (cmd_compress, 2), "repair": (cmd_repair, 2), "images": (cmd_images, 2), "ocr": (cmd_ocr, 2),
}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        print(open(__file__, encoding="utf-8").read().split("\n\n", 1)[0])
        return 2
    fn, min_args = COMMANDS[argv[0]]
    args = argv[1:]
    files = positionals(args)
    if len(files) < min_args:
        die(f"`{argv[0]}` needs at least {min_args} argument(s).", 2)
    # Files first, then the options in the order given: every command reads
    # its files from the front, wherever the options were written.
    options, skip = [], False
    for x in args:
        if skip:
            options.append(x)
            skip = False
        elif x in VALUED:
            options.append(x)
            skip = True
        elif x.startswith("--"):
            options.append(x)
    fn(files + options)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
