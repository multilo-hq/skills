"""corpus.py — the project library as a corpus: files, text, and one card per paper.

    python corpus.py list                    every library source and the state of its card
    python corpus.py todo                    sources with no up-to-date card (what to read next)
    python corpus.py text FILE [--pages 1-5] [--out PATH]   a source's extracted text
    python corpus.py add-card FILE CARD.json  check a paper-reader card and save it (CARD "-" = stdin)
    python corpus.py show FILE               one saved card
    python corpus.py overview [--json]       what the corpus covers: years, types, topics, methods
    python corpus.py diagnose                sources with no extractable text (scans, protected PDFs)
    python corpus.py table [--query "Q"] [--out PATH]   a comparison table of the carded papers, as a .papertable

Run from the project folder. Sources are the text files and PDFs in library/
(minus names listed in .multilo/library-excluded.json). Cards live in
.multilo/corpus/cards.json — the same file Multilo's corpus map, Claim Check
and library exemplars read, in the same shape: {version: 1, builtAt, cards}.

`add-card` does what Multilo's corpus engine does to a card: keeps each field
to its type and size, and checks every stated limitation and future-work
`quote` against the paper's text — a quote that is not verbatim is blanked and
its item kept only as an unverified lead (`verified: false`). Cards are made by
the `paper-reader` subagent, never by this script: nothing here calls a model.

PDF text comes from PyMuPDF or pypdf (both come with Multilo's Python) or
`pdftotext`. Exit 0 = done, 1 = failed, 2 = bad usage.
"""

import collections
import json
import os
import re
import shutil
import subprocess
import sys
import time

# The library as it is on disk: `library`, or `Library` where only that exists
# (a case-sensitive disk). Run from the project folder.
LIBRARY = "library" if os.path.isdir("library") or not os.path.isdir("Library") else "Library"
CARDS = os.path.join(".multilo", "corpus", "cards.json")
EXCLUDED = os.path.join(".multilo", "library-excluded.json")
VERSION = 1
DOC_TYPES = ("study", "review", "method", "theory", "dataset", "other")
MIN_QUOTE_CHARS = 12
TEXT_EXT = {"txt", "md", "markdown", "rst", "tex", "html", "htm", "json", "csv", "tsv", "xml", "bib", "ris"}


# ── sources ─────────────────────────────────────────────────────────────────

def excluded():
    try:
        data = json.load(open(EXCLUDED, encoding="utf-8"))
        return set(data if isinstance(data, list) else data.get("names") or [])
    except (OSError, ValueError):
        return set()


def sources():
    if not os.path.isdir(LIBRARY):
        return []
    skip = excluded()
    out = []
    for root, dirs, files in os.walk(LIBRARY):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for fn in sorted(files):
            ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else ""
            if fn.startswith(".") or fn in skip or (ext != "pdf" and ext not in TEXT_EXT):
                continue
            out.append({"name": fn, "path": os.path.abspath(os.path.join(root, fn))})
    return out


def find_source(arg):
    srcs = sources()
    hit = [s for s in srcs if s["name"] == os.path.basename(arg) or os.path.abspath(arg) == s["path"]]
    if not hit:
        fail(f"{arg} is not a source in {LIBRARY}/ (or it is excluded from AI).")
    return hit[0]


def cache_key(src):
    """The engine's key: absolute path | size | mtime in ms."""
    st = os.stat(src["path"])
    return f"{src['path']}|{st.st_size}|{st.st_mtime_ns // 1_000_000}"


# ── cards file ──────────────────────────────────────────────────────────────

def load_map():
    try:
        m = json.load(open(CARDS, encoding="utf-8"))
        if isinstance(m, dict) and isinstance(m.get("cards"), dict):
            return m
    except (OSError, ValueError):
        pass
    return {"version": VERSION, "builtAt": 0, "cards": {}}


def save_map(m):
    os.makedirs(os.path.dirname(CARDS), exist_ok=True)
    m["version"] = VERSION
    m["builtAt"] = int(time.time() * 1000)
    tmp = CARDS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CARDS)


def card_state(src, m):
    c = m["cards"].get(src["name"])
    if not c:
        return "no card"
    if c.get("cacheKey") != cache_key(src):
        return "stale (file changed)"
    if not c.get("keyFindings"):
        return "no findings"
    return f"card ({c.get('extractionConfidence', '?')} confidence)"


# ── text ────────────────────────────────────────────────────────────────────

def pdf_text(path, pages=None):
    lo, hi = pages or (1, None)
    try:
        import pymupdf
    except ImportError:
        try:
            import fitz as pymupdf
        except ImportError:
            pymupdf = None
    if pymupdf is not None:
        doc = pymupdf.open(path)
        last = min(hi or doc.page_count, doc.page_count)
        return "\n\n".join(doc[i].get_text() for i in range(lo - 1, last)), doc.page_count
    try:
        import pypdf
        r = pypdf.PdfReader(path)
        n = len(r.pages)
        return "\n\n".join((r.pages[i].extract_text() or "") for i in range(lo - 1, min(hi or n, n))), n
    except ImportError:
        pass
    if shutil.which("pdftotext"):
        args = ["pdftotext", "-layout", "-f", str(lo)] + (["-l", str(hi)] if hi else []) + [path, "-"]
        r = subprocess.run(args, capture_output=True, text=True)
        return r.stdout, None
    fail("no PDF reader: PyMuPDF and pypdf are missing and pdftotext is not installed.")


def source_text(src, pages=None):
    if src["name"].lower().endswith(".pdf"):
        return pdf_text(src["path"], pages)
    with open(src["path"], encoding="utf-8", errors="replace") as f:
        return f.read(), None


# ── a card, the engine's way ────────────────────────────────────────────────

def as_list(v, n):
    return [str(x).strip() for x in v if str(x if x is not None else "").strip()][:n] if isinstance(v, list) else []


def as_stated(v, n):
    out = []
    for item in v if isinstance(v, list) else []:
        if not isinstance(item, dict):
            continue
        text, quote = str(item.get("text") or "").strip(), str(item.get("quote") or "").strip()
        if text or quote:
            out.append({"text": text or quote, "quote": quote, "verified": False})
        if len(out) >= n:
            break
    return out


def norm_ws(s):
    return re.sub(r"\s+", " ", str(s or "").lower()).strip()


def verify_quote(quote, text):
    q = str(quote or "").strip()
    if len(q) < MIN_QUOTE_CHARS:
        return False
    if norm_ws(q) in norm_ws(text):
        return True
    qs = re.sub(r"\s+", "", q.lower())        # PDFs that collapse inter-word spaces
    return len(qs) >= MIN_QUOTE_CHARS and qs in re.sub(r"\s+", "", text.lower())


def coerce(raw, src, key, truncated):
    o = raw if isinstance(raw, dict) else {}
    try:
        year = int(float(o.get("year")))
        year = year if 1500 < year < 2200 else None
    except (TypeError, ValueError):
        year = None
    findings = as_list(o.get("keyFindings"), 6)
    lim, fut = as_stated(o.get("statedLimitations"), 8), as_stated(o.get("statedFutureWork"), 8)
    confidence = "low" if not findings else ("medium" if truncated or (not lim and not fut) else "high")
    return {
        "id": src["name"], "sourcePath": src["path"], "sourceName": src["name"], "cacheKey": key,
        "builtAt": int(time.time() * 1000),
        "title": (str(o.get("title") or src["name"]).strip()[:400]) or src["name"],
        "authors": as_list(o.get("authors"), 12), "year": year,
        "venue": str(o["venue"]).strip()[:200] if o.get("venue") else None,
        "docType": o.get("docType") if o.get("docType") in DOC_TYPES else "other",
        "topics": as_list(o.get("topics"), 8), "methods": as_list(o.get("methods"), 8),
        "dataOrPopulation": str(o["dataOrPopulation"]).strip()[:300] if o.get("dataOrPopulation") else None,
        "keyFindings": findings, "statedLimitations": lim, "statedFutureWork": fut,
        "extractionConfidence": confidence, "truncated": bool(truncated),
    }


def validate(card, text):
    claimed = verified = 0
    for field in ("statedLimitations", "statedFutureWork"):
        items = []
        for it in card[field]:
            had = bool(it["quote"])
            claimed += had
            if had and verify_quote(it["quote"], text):
                verified += 1
                items.append({**it, "verified": True})
            else:
                items.append({"text": it["text"], "quote": "", "verified": False})
        card[field] = items
    if claimed >= 2 and verified == 0 and card["extractionConfidence"] != "low":
        card["extractionConfidence"] = "low"   # quotes offered and none real: an unreliable read
    return card, claimed, verified


# ── commands ────────────────────────────────────────────────────────────────

def fail(msg):
    print(f"FAILED: {msg}")
    sys.exit(1)


def opt(args, name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def overview(m):
    cards = list(m["cards"].values())
    def count(key):
        return collections.Counter(x for c in cards for x in (c.get(key) or [])).most_common()
    years = [c["year"] for c in cards if isinstance(c.get("year"), int)]
    types = collections.Counter(c.get("docType", "other") for c in cards)
    return {"papers": len(cards), "builtAt": m.get("builtAt"),
            "yearRange": {"min": min(years), "max": max(years)} if years else None,
            "docTypes": dict(types), "topTopics": [{"name": k, "count": v} for k, v in count("topics")[:12]],
            "topMethods": [{"name": k, "count": v} for k, v in count("methods")[:12]],
            "papersWithStatedGaps": sum(bool(c.get("statedLimitations") or c.get("statedFutureWork")) for c in cards),
            "verifiedQuotes": sum(it.get("verified", False) for c in cards
                                  for it in (c.get("statedLimitations") or []) + (c.get("statedFutureWork") or [])),
            "lowConfidenceCards": sum(c.get("extractionConfidence") == "low" for c in cards)}


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--pages", "--out"))]
    m = load_map()

    if cmd in ("list", "todo"):
        srcs = sources()
        if not srcs:
            print(f"No sources: {LIBRARY}/ is empty or missing (run from the project folder).")
            return 0
        rows = [(s, card_state(s, m)) for s in srcs]
        if cmd == "todo":
            rows = [(s, st) for s, st in rows if not st.startswith("card")]
            print(f"{len(rows)} of {len(srcs)} source(s) need a card." + (" All are up to date." if not rows else ""))
        else:
            print(f"{len(srcs)} source(s) in {LIBRARY}/, {sum(st.startswith('card') for _, st in rows)} with an up-to-date card:")
        for s, st in rows:
            print(f"  {s['name']} — {st}")
        if cmd == "todo" and rows:
            print("\nEach needs the paper-reader subagent: Agent {subagent_type: \"paper-reader\", prompt: \"<the file path>\"}, "
                  f"then: python {json.dumps(os.path.abspath(__file__))} add-card FILE card.json")
        return 0

    if cmd == "text":
        if not pos:
            return 2
        src = find_source(pos[0])
        pages = None
        if opt(args, "--pages"):
            a, _, b = opt(args, "--pages").partition("-")
            pages = (int(a), int(b or a))
        text, n = source_text(src, pages)
        if opt(args, "--out"):
            with open(opt(args, "--out"), "w", encoding="utf-8") as f:
                f.write(text)
            print(f"{len(text)} characters" + (f" from {n} page(s)" if n else "") + f" → {os.path.abspath(opt(args, '--out'))}")
        else:
            print(text)
        return 0

    if cmd == "add-card":
        if len(pos) < 2:
            print("usage: corpus.py add-card FILE CARD.json   (CARD.json is the paper-reader's JSON; - for stdin)")
            return 2
        src = find_source(pos[0])
        raw_text = sys.stdin.read() if pos[1] == "-" else open(pos[1], encoding="utf-8").read()
        m_json = re.search(r"\{[\s\S]*\}", raw_text)       # tolerate prose or a code fence around it
        try:
            raw = json.loads(m_json.group(0) if m_json else raw_text)
        except ValueError as e:
            fail(f"the card is not JSON ({e}).")
        text, _ = source_text(src)
        # A scan has no text layer: its card can still carry findings (read
        # from the page images), but no quote can be verified against it — so,
        # as in the corpus engine, every quote is dropped to an unverified lead.
        scan = not text.strip()
        card, claimed, verified = validate(coerce(raw, src, cache_key(src), bool(raw.get("truncated"))), text)
        m["cards"][src["name"]] = card
        save_map(m)
        print(f"SAVED card for {src['name']}: {len(card['keyFindings'])} finding(s), "
              f"{verified} of {claimed} quote(s) verified verbatim"
              + (f" ({claimed - verified} blanked — not in the paper's text)" if claimed - verified else "")
              + f"; confidence {card['extractionConfidence']}."
              + (" It has no text layer (a scan), so no quote could be verified: its findings are leads, "
                 "not evidence for a gap." if scan else ""))
        return 0

    if cmd == "show":
        if not pos:
            return 2
        c = m["cards"].get(os.path.basename(pos[0]))
        if not c:
            fail(f"no card for {pos[0]}. `corpus.py todo` lists what needs one.")
        print(json.dumps(c, ensure_ascii=False, indent=1))
        return 0

    if cmd == "overview":
        ov = overview(m)
        if "--json" in args:
            print(json.dumps(ov, ensure_ascii=False, indent=1))
            return 0
        srcs = sources()
        print(f"{ov['papers']} card(s) for {len(srcs)} library source(s).")
        if ov["yearRange"]:
            print(f"Years: {ov['yearRange']['min']}–{ov['yearRange']['max']}.")
        if ov["docTypes"]:
            print("Types: " + ", ".join(f"{k} {v}" for k, v in sorted(ov["docTypes"].items(), key=lambda kv: -kv[1])))
        if ov["topTopics"]:
            print("Topics: " + ", ".join(f"{t['name']} ({t['count']})" for t in ov["topTopics"]))
        if ov["topMethods"]:
            print("Methods: " + ", ".join(f"{t['name']} ({t['count']})" for t in ov["topMethods"]))
        print(f"{ov['papersWithStatedGaps']} paper(s) state limitations or future work; {ov['verifiedQuotes']} verified quote(s); "
              f"{ov['lowConfidenceCards']} low-confidence card(s).")
        return 0

    if cmd == "diagnose":
        problems = 0
        for s in sources():
            if not s["name"].lower().endswith(".pdf"):
                continue
            try:
                text, n = pdf_text(s["path"])
            except Exception as e:
                print(f"  {s['name']}: cannot be opened ({str(e)[:120]}) — damaged or password-protected.")
                problems += 1
                continue
            chars = len(text.strip())
            if chars < 200 * max(1, (n or 1) // 4):
                print(f"  {s['name']}: {chars} characters from {n or '?'} page(s) — likely a scan with no text layer. "
                      "Read shows its pages as images (pages \"1-5\", then \"6-10\"), so it can still be read, "
                      "but no quote from it can be verified. A text PDF from the user fixes that.")
                problems += 1
        print(f"{problems} source(s) with no usable text." if problems else "Every PDF in the library has extractable text.")
        return 0

    if cmd == "table":
        # The comparison table: one row per carded library paper, its fields
        # from the card (nothing here reads or summarises a paper). Written as
        # a .papertable, which Multilo opens as a table tab with CSV export;
        # under .multilo/ so it does not clutter the user's folders.
        srcs = {s["name"]: s for s in sources()}
        cards = [c for name, c in m["cards"].items() if name in srcs]
        if not cards:
            fail("no carded papers. Make the cards first (`corpus.py todo`, then the paper-reader subagent).")
        cards.sort(key=lambda c: (-(c.get("year") or 0), c.get("title") or ""))
        columns = ["Type", "Methods", "Data / population", "Key findings", "Limitations"]

        def lim(c):
            return "; ".join(i.get("text") or i.get("quote") or "" for i in (c.get("statedLimitations") or []) if isinstance(i, dict))[:600]
        rows = [{
            "title": c.get("title") or c.get("sourceName"),
            "authors": "; ".join(c.get("authors") or []),
            "year": str(c.get("year") or ""),
            "venue": c.get("venue") or "",
            "file": c.get("sourcePath") or "",
            "via": "library",
            "extra": {
                "Type": c.get("docType") or "",
                "Methods": "; ".join(c.get("methods") or [])[:400],
                "Data / population": c.get("dataOrPopulation") or "",
                "Key findings": "; ".join(c.get("keyFindings") or [])[:800],
                "Limitations": lim(c),
            },
        } for c in cards]
        out = opt(args, "--out") or os.path.join(".multilo", "papertables", "comparison.papertable")
        if not out.endswith(".papertable"):
            out += ".papertable"
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        tmp = out + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "query": opt(args, "--query") or "Comparison of the papers in the library",
                       "createdAt": int(time.time() * 1000), "columns": columns, "rows": rows}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, out)
        missing = [n for n in srcs if n not in m["cards"]]
        print(json.dumps({"table": os.path.abspath(out), "papers": len(rows), "notYetCarded": missing[:20],
                          "say": "End your answer with the table's path on its own line, so it shows as a table the user can open. "
                                 "Say how many papers it holds and name any not yet carded."}, ensure_ascii=False, indent=1))
        return 0

    print(f"unknown command {cmd!r}\n" + __doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
