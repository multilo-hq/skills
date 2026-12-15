"""review.py — the record of a systematic review: every paper, every decision, every count.

    python review.py init
    python review.py protocol set FILE [--lock] | show | lock | amend FILE --reason TEXT
    python review.py search pubmed|europepmc|openalex "QUERY" [--from 2015] [--to 2024]
    python review.py import FILE --source NAME [--kind database|register|other]
                     [--query TEXT] [--reported N] [--date YYYY-MM-DD] [--dedupe]
    python review.py probe pubmed|europepmc|openalex "QUERY" [--from 2015] [--to 2024]   how many records, before anything is saved
    python review.py translate --to europepmc|openalex "PUBMED QUERY"   the same search in that database's syntax, for approval
    python review.py dedupe
    python review.py repair-years            give saved PubMed records their missing year (from an older import)
    python review.py repair-metadata         the same, and fill PubMed records' language and publication types (free)
    python review.py limits [FILE]           what the protocol's `limits` (year, language, publication type) remove before
                     screening, by reason, with examples; changes nothing. Removed records are PRISMA's
                     "marked ineligible by automation tools"; a record giving no language or type is kept
    python review.py estimate
    python review.py batches --stage ta|ft [--size 40] [--pilot N]   (--size: title/abstract only)
    python review.py screen --stage ta|ft [--pilot N] [--credits N] [--again CODE]   screening as ONE job: a model call per paper and
                     screener through Multilo (own API keys or no sign-in: use the worker agents, `work`);
                     --again CODE re-screens the conflicts disputed over CODE after `protocol amend`
    python review.py work --stage ta|ft      what is still to screen, as worker prompts
    python review.py show-batch --stage ta|ft --batch N --screener A|B
    python review.py decide --stage ta|ft --batch N --screener A|B R00001=include R00002=exclude:CODE [--quote TEXT]
    python review.py conflicts --stage ta|ft
    python review.py resolve ID --stage ta|ft include|exclude [--reason CODE] --why TEXT
    python review.py attach ID PATH | not-retrieved ID --why TEXT | same-study ID MAIN_ID
    python review.py run [--minutes 100] [--offline]   everything that needs no person, as one background command
                     (--offline: no online search, only when there is no network or the researcher asks):
                     inbox PDFs, the full-text retrieval pass, the protocol's rule for what is missing,
                     missing-full-texts.xlsx, full-text batches; says what needs the researcher next
    python review.py retrieve [--retry] [--minutes N]   the full-text pass alone (Europe PMC, Unpaywall, OpenAlex, publisher)
    python review.py attach-folder [DIR]     match PDFs (default systematic-review/fulltext/inbox/) to records and attach them
    python review.py config --full-text-missing abstract|not-retrieved   reports with no free full text
    python review.py conflicts --stage ta|ft --xlsx   | resolve --stage ta|ft --file PATH   conflicts as a sheet to fill in
    python review.py paper ID [--from N] [--worker A|B]   a report's text, in pieces, for a worker to read
    python review.py status
    python review.py prisma [--draft] [--accept-partial]
    python review.py prisma --counts FILE.json [--out PATH.svg]   the same template from typed counts
                     (a published review's numbers), with no review record
    python review.py trace BOX               the papers behind one box of the diagram
    python review.py report                  search appendix and Methods facts

Run from the project folder, or pass `--root DIR` (the folder that holds
`systematic-review/`) anywhere on the line. Every command this script prints
carries `--root`, so a worker started in any folder works on the right review.
Everything lives in `systematic-review/` as plain
files the researcher owns. Nothing here calls a model: the screeners do the
judging, and this script does all the counting, so the diagram's numbers come
from the record and never from anyone's memory.

Exit 0 = done, 1 = failed or refused, 2 = bad usage.
"""

import csv
import glob
import gzip
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = "systematic-review"
# Taken before any `--root` chdir, so a script run by a relative path still names itself.
SELF = os.path.abspath(__file__)
PROTOCOL = os.path.join(ROOT, "protocol.json")
SEARCHES = os.path.join(ROOT, "searches.json")
RECORDS = os.path.join(ROOT, "records.json")
RESOLVED = os.path.join(ROOT, "resolved.json")
REPORTS = os.path.join(ROOT, "reports.json")
STAGES = ("ta", "ft")
SCREENERS = ("A", "B")
KINDS = ("database", "register", "other")
UA = "Multilo (mailto:support@multilo.com)"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
EUROPEPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
SOURCE_NAMES = {"pubmed": "PubMed", "europepmc": "Europe PMC", "openalex": "OpenAlex"}
OPENALEX = "https://api.openalex.org/works"
# A search bigger than this is stopped rather than pulled: its query is too broad to screen.
SEARCH_MAX = 20000
# Above this, the protocol question offers a narrower scope before anything is spent.
LARGE_REVIEW = 2000
MIN_QUOTE_CHARS = 12
PAPER_PIECE = 24000
# Eligibility is usually clear from the abstract and methods, at the start of a paper.
SCREEN_PIECE = 10000
RETRY_WAIT_MAX = 90
# A shell result over 30,000 characters reaches a worker as a 2,000-character
# preview and a file. 40 abstracts can print 70-83 KB, which a worker never
# sees whole. A title/abstract batch is packed
# to BATCH_CHARS, and nothing a worker is shown may pass SHOW_MAX.
BATCH_CHARS = 26000
SHOW_MAX = 28000
ABSTRACT_MAX = 6000
# Credits per unit with two workers on a mid-priced model, measured on one small review (see cmd_estimate).
CREDITS_PER_RECORD = 0.04
CREDITS_PER_FULL_TEXT = 1.0
CREDITS_PER_INCLUDED = 3.0
FULL_TEXT_SHARE = 0.10
INCLUDED_SHARE = 0.25


def fail(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


def write_figure(path, svg):
    """The SVG always, and a PNG for Word when this Python has matplotlib."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(svg)
    os.replace(path + ".tmp", path)
    try:
        import matplotlib
    except ImportError:
        return None
    matplotlib.use("Agg")
    png = path[:-4] + ".png"
    svg_to_png(svg, png)
    return png


def svg_to_png(svg, out, dpi=200):
    """Draws the small SVG subset these figures use, so the two files cannot disagree."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, FancyArrowPatch, Polygon, Rectangle
    root = ET.fromstring(svg)
    ns = "{http://www.w3.org/2000/svg}"
    w, h = float(root.get("width")), float(root.get("height"))
    fig = plt.figure(figsize=(w / 100, h / 100), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis("off")
    pt = 0.72  # one SVG unit is 1/100 inch here
    for el in root.iter():
        tag = el.tag.replace(ns, "")
        if tag == "rect":
            fill, stroke = el.get("fill", "#000"), el.get("stroke")
            ax.add_patch(Rectangle((float(el.get("x", 0)), float(el.get("y", 0))), float(el.get("width")), float(el.get("height")),
                                   facecolor="none" if fill == "none" else fill, edgecolor=stroke or "none", linewidth=float(el.get("stroke-width", 1)) * pt))
        elif tag == "line":
            pts = [(float(el.get(a)), float(el.get(b))) for a, b in (("x1", "y1"), ("x2", "y2"))]
            colour, lw = el.get("stroke", "#000"), float(el.get("stroke-width", 1)) * pt
            if el.get("marker-end"):
                ax.add_patch(FancyArrowPatch(pts[0], pts[1], arrowstyle="-|>", mutation_scale=9, color=colour, linewidth=lw, shrinkA=0, shrinkB=0))
            else:
                ax.plot(*zip(*pts), color=colour, linewidth=lw, linestyle="--" if el.get("stroke-dasharray") else "-", solid_capstyle="butt")
        elif tag == "circle":
            ax.add_patch(Circle((float(el.get("cx")), float(el.get("cy"))), float(el.get("r")), facecolor=el.get("fill", "#000"), edgecolor="none"))
        elif tag == "polygon" and el.get("fill"):
            pts = [tuple(float(v) for v in p.split(",")) for p in el.get("points").split()]
            ax.add_patch(Polygon(pts, closed=True, facecolor=el.get("fill"), edgecolor="none"))
        elif tag == "text":
            x, y, rot = float(el.get("x", 0)), float(el.get("y", 0)), 0
            m = re.search(r"translate\(([-\d.]+),\s*([-\d.]+)\)\s*rotate\(([-\d.]+)\)", el.get("transform") or "")
            if m:
                x, y, rot = float(m.group(1)), float(m.group(2)), -float(m.group(3))
            ax.text(x, y, el.text or "", fontsize=float(el.get("font-size", 12)) * pt, fontweight=el.get("font-weight", "normal"), color=el.get("fill", "#000"),
                    ha={"middle": "center", "end": "right"}.get(el.get("text-anchor"), "left"), va="baseline" if not rot else "center", rotation=rot, rotation_mode="anchor", family=["Arial", "Helvetica", "DejaVu Sans"])
    fig.savefig(out, dpi=dpi, facecolor="white")
    plt.close(fig)


def take_root(argv):
    """`--root DIR`, anywhere on the line: work in that project folder. Returns the rest."""
    if "--root" not in argv:
        return argv
    i = argv.index("--root")
    if i + 1 >= len(argv):
        usage("--root needs the project folder that holds systematic-review/.")
    d = argv[i + 1]
    if not os.path.isdir(d):
        d = root_typo(d)
    os.chdir(d)
    global PROJECT_DIR
    PROJECT_DIR = os.path.abspath(d)
    return argv[:i] + argv[i + 2:]


def root_typo(d):
    """A --root that names no folder. Workers retype the long project path and
    drop a middle part, while still ending in the right folder name. The shell
    already starts in the project, so when this folder holds a review under
    that same name, use it."""
    cwd = os.environ.get("PWD") or os.getcwd()
    if not os.path.isdir(cwd):
        cwd = os.getcwd()
    has_review = os.path.isdir(os.path.join(cwd, "systematic-review"))
    if has_review and os.path.basename(os.path.normpath(d)) == os.path.basename(os.path.normpath(cwd)):
        return cwd
    if has_review:
        fail(f'--root: there is no folder at {d}. The review in this folder is at "{cwd}"; '
             "copy the command from your task again, path included.")
    fail(f"--root: there is no folder at {d}. Copy the command from your task again, path included.")


# The project folder as the app names it. getcwd() resolves links (macOS:
# /var -> /private/var), and a worker can read the resolved path as "outside
# the workspace" and give up without saving.
PROJECT_DIR = None


def project_dir():
    if PROJECT_DIR:
        return PROJECT_DIR
    pwd, cwd = os.environ.get("PWD"), os.getcwd()
    try:
        if pwd and os.path.isabs(pwd) and os.path.samefile(pwd, cwd):
            return pwd
    except OSError:
        pass
    return cwd


def here():
    """This project folder, quoted for a printed command. A trailing backslash (`D:\\`)
    would escape the closing quote in some shells, so a drive root gets a dot."""
    d = project_dir()
    return f'"{d}."' if d.endswith("\\") else f'"{d}"'


def script_cmd(script=None):
    """`python "<script>" --root "<project>"`: the start of every command a worker is given."""
    return f'python "{script or SELF}" --root {here()}'


def usage(msg=None):
    print(msg or __doc__, file=sys.stderr)
    sys.exit(2)


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def read_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    """Compute first, temp file + rename: a crash never leaves half a record."""
    text = json.dumps(data, indent=1, ensure_ascii=False)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def opt(args, name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 >= len(args):
            usage(f"{name} needs a value.")
        return args[i + 1]
    return default


def positional(args, valued):
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
        elif a in valued:
            skip = True
        elif not (a.startswith("--") and a != "-"):
            out.append(a)
    return out


def need_review():
    if not os.path.isdir(ROOT):
        fail("No review here yet: run `review.py init` from the project folder.")


def protocol():
    return read_json(PROTOCOL, None)


def locked_protocol():
    p = protocol()
    if not p or not p.get("lockedAt"):
        fail("The protocol is not locked. Agree it with the researcher, then run `review.py protocol lock`.")
    if p.get("hash") and protocol_hash(p) != p["hash"]:
        # The locked file patched by hand: the change would never be logged and
        # `screen --again` would see no amendment.
        fail("The locked protocol's rules were edited in the file directly, so the change is not logged. "
             f"Record it: `{script_cmd()} protocol amend {os.path.relpath(PROTOCOL)} --reason TEXT` "
             "(the researcher's answer as the reason).")
    return p


def protocol_hash(p):
    keep = {k: p.get(k) for k in ("question", "include", "exclude", "screeners")}
    if p.get("limits"):
        keep["limits"] = p["limits"]   # only when set: a protocol without limits keeps its hash
    return hashlib.sha256(json.dumps(keep, sort_keys=True).encode("utf-8")).hexdigest()[:12]


# ── protocol ──────────────────────────────

def check_protocol(p):
    problems = []
    if not str(p.get("question") or "").strip():
        problems.append("`question` is empty")
    if not isinstance(p.get("include"), list) or not p.get("include"):
        problems.append("`include` needs at least one criterion")
    ex = p.get("exclude")
    if not isinstance(ex, list) or not ex:
        problems.append("`exclude` needs at least one {code, text} reason")
    else:
        codes = [str(e.get("code") or "") for e in ex if isinstance(e, dict)]
        if len(codes) != len(ex) or not all(re.fullmatch(r"[a-z0-9-]+", c) for c in codes):
            problems.append("each `exclude` entry needs a short lowercase `code` and `text`")
        if len(set(codes)) != len(codes):
            problems.append("`exclude` codes must be unique")
    if p.get("screeners", 2) not in (1, 2):
        problems.append("`screeners` must be 1 or 2")
    if p.get("synthesis") not in (None, "extraction", "narrative"):
        problems.append("`synthesis` must be \"extraction\" (a locked form, then synthesis; the default) or \"narrative\" "
                        "(a scoping or narrative review written from the papers, no extraction form)")
    if p.get("fullTextMissing") not in (None,) + FULL_TEXT_MISSING:
        problems.append("`fullTextMissing` must be \"abstract\" (judge a report with no free full text on its abstract) "
                        "or \"not-retrieved\"")
    problems += check_limits(p.get("limits"))
    if problems:
        fail("Protocol refused: " + "; ".join(problems) + ".")


def cmd_protocol(args):
    need_review()
    if not args:
        usage("protocol set FILE | show | lock | amend FILE --reason TEXT")
    sub, p = args[0], protocol()
    if sub == "show":
        print(json.dumps(p, indent=1, ensure_ascii=False) if p else "No protocol yet.")
    elif sub == "set":
        if p and p.get("lockedAt"):
            fail("The protocol is locked. A change now is a deviation: use `protocol amend FILE --reason TEXT`.")
        new = load_input(args[1] if len(args) > 1 else usage("protocol set FILE [--lock]"))
        new.setdefault("screeners", 2)
        check_protocol(new)
        write_json(PROTOCOL, new)
        print("Protocol saved, not locked yet.")
        if "--lock" in args:
            cmd_protocol(["lock"])
    elif sub == "lock":
        if not p:
            fail("No protocol yet: `protocol set FILE` first.")
        check_protocol(p)
        p["lockedAt"] = p.get("lockedAt") or now()
        p["hash"] = protocol_hash(p)
        p.setdefault("deviations", [])
        write_json(PROTOCOL, p)
        print(f"Protocol locked at {p['lockedAt']} ({p['hash']}).")
    elif sub == "amend":
        reason = opt(args, "--reason")
        files = positional(args[1:], {"--reason"})
        if not (p and p.get("lockedAt")):
            fail("Nothing to amend: the protocol is not locked yet.")
        if not reason or not files:
            usage("protocol amend FILE --reason TEXT")
        new = load_input(files[0])
        new.setdefault("screeners", p.get("screeners", 2))
        check_protocol(new)
        new["lockedAt"] = p["lockedAt"]
        new["hash"] = protocol_hash(new)
        bare = lambda d: {k: v for k, v in d.items() if k not in ("lockedAt", "hash", "deviations")}
        # The stored file edited in place and then amended with itself is a real
        # change: its rules no longer match the hash recorded at the last lock/amend.
        if bare(new) == bare(p) and protocol_hash(p) == p.get("hash"):
            fail("Nothing in the protocol changed. Write the researcher's answer into the rule's text in FILE first, then amend.")
        new["deviations"] = list(p.get("deviations") or []) + [
            {"at": now(), "reason": reason, "fromHash": p.get("hash"), "toHash": new["hash"]}]
        write_json(PROTOCOL, new)
        print(f"Protocol amended and logged as a deviation ({new['hash']}). Re-check decisions made before it.")
    else:
        usage("protocol set FILE | show | lock | amend FILE --reason TEXT")


def load_input(path):
    try:
        raw = sys.stdin.read() if path == "-" else open(path, encoding="utf-8-sig").read()
        return json.loads(raw)
    except (OSError, ValueError) as e:
        fail(f"Could not read JSON from {path}: {e}")


# ── reading exports ───────────────────────

def clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def norm_doi(s):
    s = clean(s).lower()
    s = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", s)
    s = s.split()[0] if s else ""
    return s.rstrip(".,;") if s.startswith("10.") else ""


def year_of(s):
    m = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", str(s or ""))
    return int(m.group(1)) if m else None


def make_record(title="", abstract="", authors=None, year=None, doi="", pmid="", journal="", languages=None, types=None):
    rec = {"title": clean(title), "abstract": clean(abstract), "authors": [clean(a) for a in (authors or []) if clean(a)],
           "year": year, "doi": norm_doi(doi), "pmid": clean(pmid), "journal": clean(journal)}
    # What the database says about the record itself, for the protocol's free
    # pre-filters (`limits`). Empty = not given: never filtered on.
    langs = sorted({c for c in (norm_language(x) for x in (languages or [])) if c})
    kinds = sorted({c for c in (norm_type(x) for x in (types or [])) if c})
    if langs:
        rec["languages"] = langs
    if kinds:
        rec["types"] = kinds
    return rec


# ── free pre-filters (protocol `limits`) ──────────────────────────────────
# PRISMA 2020's "records marked as ineligible by automation tools": records
# removed before screening on the database's own metadata (year, language,
# publication type), at no model cost. Only what a record states is used; a
# record with no language or type given is kept and screened (Cochrane
# Handbook 4.4.5: filters on publication type and language are applied to
# what the database indexed, and missing indexing is not a reason to exclude).

LANGS = {"en": "english eng", "fr": "french fre fra", "de": "german ger deu", "es": "spanish spa", "pt": "portuguese por",
         "it": "italian ita", "nl": "dutch dut nld", "zh": "chinese chi zho", "ja": "japanese jpn", "ko": "korean kor",
         "ru": "russian rus", "pl": "polish pol", "tr": "turkish tur", "fa": "persian farsi per fas", "ar": "arabic ara",
         "cs": "czech cze ces", "sv": "swedish swe", "da": "danish dan", "no": "norwegian nor", "fi": "finnish fin",
         "hu": "hungarian hun", "el": "greek gre ell", "he": "hebrew heb", "uk": "ukrainian ukr", "hr": "croatian hrv",
         "sr": "serbian srp", "ro": "romanian rum ron", "bg": "bulgarian bul", "sk": "slovak slo slk", "sl": "slovenian slv",
         "lt": "lithuanian lit", "id": "indonesian ind", "ms": "malay may msa", "th": "thai tha", "vi": "vietnamese vie",
         "hi": "hindi hin", "af": "afrikaans afr", "ca": "catalan cat"}
LANG_OF = {w: code for code, words in LANGS.items() for w in [code] + words.split()}

# Canonical types a protocol may exclude, and the names databases use for them
# (PubMed/Europe PMC publication types, OpenAlex work types, Scopus/WoS document types).
PUB_TYPES = {
    "editorial": ["editorial"],
    "letter": ["letter", "letter to the editor", "correspondence"],
    "comment": ["comment", "commentary"],
    "erratum": ["published erratum", "erratum", "correction", "corrigendum"],
    "retraction-notice": ["retraction of publication", "retraction", "retraction notice"],
    "retracted": ["retracted publication"],
    "conference-abstract": ["congress", "meeting abstract", "conference abstract"],
    "conference-paper": ["conference paper", "proceedings paper"],
    "review": ["review", "systematic review", "scoping review", "review article"],
    "meta-analysis": ["meta-analysis"],
    "case-report": ["case reports", "case report"],
    "news": ["news", "newspaper article"],
    "preprint": ["preprint", "posted-content"],
    "book": ["book", "book-chapter", "chapter", "book chapter"],
    "dataset": ["dataset"],
    "paratext": ["paratext"],
    "guideline": ["guideline", "practice guideline"],
    # An ordinary research article: known, so not "no type given".
    "article": ["journal article", "research-article", "research article", "original article", "original research"],
}
TYPE_OF = {name: canon for canon, names in PUB_TYPES.items() for name in names + [canon]}


def norm_language(x):
    w = clean(x).lower()
    return LANG_OF.get(w) or LANG_OF.get(w.split()[0] if w else "", "")


def norm_type(x):
    return TYPE_OF.get(clean(x).lower().replace("_", " "), "")


def check_limits(lim):
    """Problems with a protocol's `limits`, as plain sentences."""
    if lim is None:
        return []
    if not isinstance(lim, dict) or set(lim) - {"years", "languages", "excludeTypes"}:
        return ["`limits` takes only years [from, to], languages [...] and excludeTypes [...]"]
    out = []
    y = lim.get("years")
    if y is not None and not (isinstance(y, list) and len(y) == 2 and all(v is None or (isinstance(v, int) and 1500 < v < 2100) for v in y)
                              and (None in y or y[0] <= y[1])):
        out.append("`limits.years` is [from, to] (a year or null each)")
    langs = lim.get("languages")
    if langs is not None and (not isinstance(langs, list) or not langs or any(not norm_language(l) for l in langs)):
        out.append("`limits.languages` lists languages (\"en\", \"English\", \"eng\"…)")
    types = lim.get("excludeTypes")
    if types is not None and (not isinstance(types, list) or any(t not in PUB_TYPES for t in types)):
        out.append("`limits.excludeTypes` takes: " + ", ".join(PUB_TYPES))
    return out


def limit_reason(rec, p):
    """Why the protocol's limits remove this database/register record before
    screening, or None. Records found by other methods are never filtered."""
    lim = (p or {}).get("limits") or {}
    if not lim or rec.get("kind") == "other":
        return None
    lo, hi = (lim.get("years") or [None, None])
    y = rec.get("year")
    if y is not None and ((lo is not None and y < lo) or (hi is not None and y > hi)):
        return f"published {y}, outside {lo or '…'}–{hi or '…'}"
    want = {norm_language(l) for l in lim.get("languages") or []}
    have = rec.get("languages") or []
    if want and have and not want & set(have):
        return "language: " + ", ".join(have)
    bad = set(lim.get("excludeTypes") or []) & set(rec.get("types") or [])
    if bad:
        return "publication type: " + ", ".join(sorted(bad))
    return None


def in_limits(rec, p):
    return limit_reason(rec, p) is None


def limits_sentence(f):
    """Methods: the limits, applied automatically, and what they removed."""
    lim = (f["protocol"].get("limits") or {})
    if not lim:
        return ""
    parts = []
    lo, hi = lim.get("years") or [None, None]
    if lo or hi:
        parts.append(f"published {lo or 'any year'}–{hi or 'now'}")
    if lim.get("languages"):
        parts.append("in " + ", ".join(sorted({norm_language(l) for l in lim["languages"]})))
    if lim.get("excludeTypes"):
        parts.append("not of these publication types: " + ", ".join(lim["excludeTypes"]))
    by = ", ".join(f"{k} {v}" for k, v in sorted((f.get("limitReasons") or {}).items(), key=lambda kv: -kv[1]))
    return (f"Before screening, database and register records were limited to those {'; '.join(parts)}, as the protocol set out. "
            f"The limits were applied automatically to each record's own database metadata; a record giving no language or "
            f"publication type was kept and screened. They removed {f.get('automation', 0)} record{'' if f.get('automation', 0) == 1 else 's'}" + (f" ({by})" if by else "") + ".")


def parse_ris(text):
    out, cur, last = [], None, None
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])\s{1,2}-\s?(.*)$", line)
        if m:
            tag, val = m.group(1), m.group(2).strip()
            if tag == "ER":
                if cur is not None:
                    out.append(cur)
                cur, last = None, None
                continue
            if cur is None:
                cur = {}
            cur.setdefault(tag, []).append(val)
            last = tag
        elif cur is not None and last and line.strip():
            cur[last][-1] += " " + line.strip()
    if cur:
        out.append(cur)
    recs = []
    for r in out:
        first = lambda *tags: next((r[t][0] for t in tags if r.get(t)), "")
        recs.append(make_record(
            title=first("TI", "T1", "CT", "BT"), abstract=" ".join(r.get("AB", []) or r.get("N2", [])),
            authors=r.get("AU") or r.get("A1"), year=year_of(first("PY", "Y1", "DA")), doi=first("DO", "M3"),
            pmid=first("PM", "AN") if re.fullmatch(r"\d{5,9}", first("PM", "AN") or "") else "", journal=first("JO", "T2", "JF"),
            languages=r.get("LA"), types=[m for m in r.get("M3", []) if not m.startswith("10.")] + [{"NEWS": "news", "BOOK": "book", "CHAP": "book"}.get(t, "") for t in r.get("TY", [])]))
    return recs


def parse_nbib(text):
    """PubMed's own export format: a four-character tag, `- `, and indented continuation lines."""
    recs, cur, last = [], {}, None
    for line in text.splitlines() + [""]:
        m = re.match(r"^([A-Z][A-Z0-9 ]{1,3})-\s(.*)$", line)
        if m:
            last = m.group(1).strip()
            cur.setdefault(last, []).append(m.group(2).strip())
        elif line.startswith("      ") and last:
            cur[last][-1] += " " + line.strip()
        elif not line.strip() and cur:
            doi = next((re.sub(r"\s*\[doi\]$", "", v) for v in cur.get("AID", []) + cur.get("LID", []) if v.endswith("[doi]")), "")
            recs.append(make_record(title=" ".join(cur.get("TI", [])), abstract=" ".join(cur.get("AB", [])),
                                    authors=cur.get("FAU") or cur.get("AU"), year=year_of((cur.get("DP") or [""])[0]),
                                    doi=doi, pmid=(cur.get("PMID") or [""])[0], journal=(cur.get("JT") or cur.get("TA") or [""])[0],
                                    languages=cur.get("LA"), types=cur.get("PT")))
            cur, last = {}, None
    return recs


def parse_csv(text):
    recs = []
    for row in csv.DictReader(io.StringIO(text)):
        low = {str(k or "").strip().lower(): v for k, v in row.items()}
        first = lambda *names: next((low[n] for n in names if low.get(n)), "")
        auth = first("authors", "author", "author names", "author full names")
        recs.append(make_record(title=first("title", "article title", "document title"), abstract=first("abstract"),
                                authors=re.split(r";|\s\|\s", auth) if auth else [], year=year_of(first("year", "publication year", "py")),
                                doi=first("doi", "doi link"), pmid=first("pmid", "pubmed id"),
                                journal=first("journal", "source title", "source", "publication title"),
                                languages=re.split(r";\s*", first("language", "language of original document")) if first("language", "language of original document") else [],
                                types=re.split(r";\s*", first("document type", "publication type", "type")) if first("document type", "publication type", "type") else []))
    return recs


def parse_json_records(text):
    data = json.loads(text)
    rows = data.get("records") or data.get("results") or [] if isinstance(data, dict) else data
    recs = []
    for r in rows:
        auth = r.get("authors") or []
        recs.append(make_record(title=r.get("title"), abstract=r.get("abstract"),
                                authors=auth if isinstance(auth, list) else re.split(r";", str(auth)), year=year_of(r.get("year")),
                                doi=r.get("doi"), pmid=r.get("pmid"), journal=r.get("journal") or r.get("container") or r.get("venue"),
                                languages=[r["language"]] if isinstance(r.get("language"), str) else r.get("languages") or [],
                                types=[r["type"]] if isinstance(r.get("type"), str) else r.get("types") or []))
    return recs


def parse_file(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError as e:
        fail(f"Could not read {path}: {e}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".ris", ".enw") or re.search(r"^TY\s{1,2}-", text, re.M):
        recs = parse_ris(text)
    elif ext in (".nbib", ".medline") or re.search(r"^PMID-\s", text, re.M):
        recs = parse_nbib(text)
    elif ext == ".json":
        recs = parse_json_records(text)
    elif ext in (".csv", ".tsv"):
        recs = parse_csv(text if ext == ".csv" else text.replace("\t", ","))
    else:
        fail(f"Unknown export format: {path}. Use RIS, nbib, CSV or JSON.")
    return [r for r in recs if r["title"] or r["doi"] or r["pmid"]]


def add_records(recs, source, kind, query, reported, date, how):
    records = read_json(RECORDS, [])
    searches = read_json(SEARCHES, [])
    search_id = f"S{len(searches) + 1:02d}"
    start = len(records)
    for i, r in enumerate(recs):
        records.append(dict(r, id=f"R{start + i + 1:05d}", search=search_id, source=source, kind=kind, duplicateOf=None))
    searches.append({"id": search_id, "source": source, "kind": kind, "query": query or "", "date": date or time.strftime("%Y-%m-%d"),
                     "reported": reported, "imported": len(recs), "how": how})
    write_json(RECORDS, records)
    write_json(SEARCHES, searches)
    # A live index's count moves while the pages are fetched (OpenAlex said
    # 1,544 and then served 1,548), so only FEWER records means a gap.
    if reported is None or reported == len(recs):
        gap = ""
    elif len(recs) < reported:
        gap = f" WARNING: the source reported {reported}, so this search is incomplete."
    else:
        gap = f" (The source first counted {reported}; it added records while the pages were fetched.)"
    print(f"{search_id}: {len(recs)} record(s) from {source}.{gap} Run `review.py dedupe` once every search is in.")


def cmd_import(args):
    need_review()
    valued = {"--source", "--kind", "--query", "--reported", "--date"}
    files = positional(args, valued)
    source, kind = opt(args, "--source"), opt(args, "--kind", "database")
    if not files or not source:
        usage("import FILE --source NAME [--kind database|register|other] [--query TEXT] [--reported N] [--date YYYY-MM-DD]")
    if kind not in KINDS:
        usage(f"--kind must be one of {', '.join(KINDS)}.")
    reported = opt(args, "--reported")
    add_records(parse_file(files[0]), source, kind, opt(args, "--query"), int(reported) if reported else None,
                opt(args, "--date"), f"imported from {os.path.basename(files[0])}")
    if "--dedupe" in args:
        cmd_dedupe([])


# ── searching, complete and repeatable ────

def retry_wait(code, headers, body):
    """How long a busy server asks us to wait, within reason. None: do not retry on this."""
    if code not in (429, 500, 502, 503, 504):
        return None
    try:
        return min(RETRY_WAIT_MAX, float(headers.get("Retry-After") or json.loads(body).get("retryAfter")))
    except (TypeError, ValueError):
        return 5.0


def openalex_key_refusal(code):
    """Since 2026-02-13 OpenAlex refuses calls without an API key (401, or 409 once the
    keyless allowance is used up). That is not a busy server: waiting never helps."""
    if code in (401, 403, 409):
        why = "refused the key in OPENALEX_API_KEY" if os.environ.get("OPENALEX_API_KEY") else "now requires an API key (since February 2026) and none is set"
        fail(f"OpenAlex was not searched: it {why}. Nothing was saved. "
             "Record OpenAlex as not searched in the write-up, or set a free key in OPENALEX_API_KEY (openalex.org/settings/api), "
             "or import an OpenAlex export with `review.py import`.")


def scholar_relay():
    """Multilo's own OpenAlex search (the app puts these in the shell while the user is
    signed in): our key, paid in the user's credits at cost. The user's own
    OPENALEX_API_KEY wins when set, as with every other key."""
    url, token = os.environ.get("MULTILO_SCHOLAR_URL"), os.environ.get("MULTILO_SCHOLAR_TOKEN")
    return (url, token) if url and token and not os.environ.get("OPENALEX_API_KEY") else None


def read_body(r):
    """The response text, gunzipped when the server compressed it. Ask for
    gzip: an uncompressed 200-record OpenAlex page is ~2 MB and came through
    the website at ~20 KB/s (100 s a page) where gzip took 2.7 s."""
    raw = r.read()
    if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", "replace")


def relay_post(payload, tries=4):
    url, token = scholar_relay()
    body = json.dumps(payload).encode("utf-8")
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "User-Agent": UA, "Content-Type": "application/json", "Accept-Encoding": "gzip",
            "Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(read_body(r))
        except urllib.error.HTTPError as e:
            last = e
            text = e.read().decode("utf-8", "replace")
            try:
                msg = json.loads(text).get("message") or json.loads(text).get("error") or ""
            except ValueError:
                msg = ""
            if e.code == 401:
                fail("OpenAlex was not searched: the app's Multilo sign-in for searching has ended. Nothing was saved. "
                     "Run the search again in a minute (the app renews it), or record OpenAlex as not searched.")
            if e.code in (402, 400, 403):
                fail(f"OpenAlex was not searched: {msg or 'refused'} Nothing was saved.")
            wait = retry_wait(e.code, e.headers, text)
            if wait is None:
                break
            print(f"  OpenAlex busy ({e.code}), waiting {wait:.0f} s", file=sys.stderr)
            time.sleep(wait)
        except Exception as e:
            last = e
            time.sleep(1.5 * (attempt + 1))
    fail(f"OpenAlex search stopped, nothing was saved: {last}. Try again later, or record OpenAlex as not searched.")


def no_openalex_access():
    fail("OpenAlex was not searched: it needs an API key since February 2026, and this shell has neither "
         "the app's Multilo search sign-in nor OPENALEX_API_KEY. Nothing was saved. Record OpenAlex as not searched "
         "in the write-up, or sign in to Multilo, or set OPENALEX_API_KEY, or import an OpenAlex export.")


_NCBI_RELAY = {"on": False}


def eutils_relay(url):
    """NCBI's keyless 3/s is per IP address; after a 429 PubMed continues on
    Multilo's NCBI key (10/s, free, no credits) through the website, while the app's
    sign-in is in the shell. The user's own NCBI_API_KEY wins."""
    relay_url, token = os.environ.get("MULTILO_SCHOLAR_URL"), os.environ.get("MULTILO_SCHOLAR_TOKEN")
    if not (relay_url and token) or os.environ.get("NCBI_API_KEY") or "eutils.ncbi.nlm.nih.gov" not in url:
        return None
    parts = urllib.parse.urlparse(url)
    params = {k: v[-1] for k, v in urllib.parse.parse_qs(parts.query).items() if k not in ("tool", "email", "api_key")}
    body = json.dumps({"source": "pubmed", "path": parts.path.rsplit("/", 1)[-1], "params": params}).encode("utf-8")
    for attempt in range(4):
        req = urllib.request.Request(relay_url, data=body, method="POST", headers={
            "User-Agent": UA, "Content-Type": "application/json", "Accept-Encoding": "gzip", "Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return read_body(r)
        except urllib.error.HTTPError as e:
            if e.code != 503:
                return None
            time.sleep(1.0 * (attempt + 1))
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None


def with_ncbi_key(url):
    key = os.environ.get("NCBI_API_KEY", "").strip()
    if key and "eutils.ncbi.nlm.nih.gov" in url and "api_key=" not in url:
        return url + ("&" if "?" in url else "?") + "api_key=" + urllib.parse.quote(key)
    return url


def fetch(url, data=None, tries=4):
    url = with_ncbi_key(url)
    if _NCBI_RELAY["on"] and data is None:
        relayed = eutils_relay(url)
        if relayed is not None:
            return relayed
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return read_body(r)
        except urllib.error.HTTPError as e:
            last = e
            if "openalex" in url:
                openalex_key_refusal(e.code)
            if e.code == 429 and data is None and "eutils.ncbi.nlm.nih.gov" in url:
                relayed = eutils_relay(url)
                if relayed is not None:
                    _NCBI_RELAY["on"] = True
                    print("  PubMed busy on this network: continuing on Multilo's NCBI key", file=sys.stderr)
                    return relayed
            wait = retry_wait(e.code, e.headers, e.read().decode("utf-8", "replace"))
            if wait is None:
                break
            print(f"  server busy ({e.code}), waiting {wait:.0f} s", file=sys.stderr)
            time.sleep(wait)
        except Exception as e:
            last = e
            time.sleep(1.5 * (attempt + 1))
    hint = " OpenAlex may be busy: try again later, or import an OpenAlex export instead." if "openalex" in url else ""
    fail(f"Search stopped, nothing was saved: {last}.{hint}")


def pubmed_query(q, lo, hi):
    return f"({q}) AND ({lo or 1800}:{hi or 3000}[dp])" if lo or hi else q


def parse_pubmed_xml(text):
    recs = []
    for art in ET.fromstring(text).findall(".//PubmedArticle"):
        cit = art.find("MedlineCitation")
        if cit is None:
            continue
        a = cit.find("Article")
        if a is None:
            continue
        parts = []
        for node in a.findall("Abstract/AbstractText"):
            body = "".join(node.itertext()).strip()
            parts.append(f"{node.get('Label')}: {body}" if node.get("Label") else body)
        names = []
        for au in a.findall("AuthorList/Author"):
            names.append(clean(f"{au.findtext('LastName') or ''}, {au.findtext('ForeName') or ''}").strip(", ") or clean(au.findtext("CollectiveName")))
        doi = next((i.text for i in art.findall("PubmedData/ArticleIdList/ArticleId") if i.get("IdType") == "doi"), "")
        date = a.find("Journal/JournalIssue/PubDate")
        # Year, Month and Day are separate elements: joined with no space they read
        # "2023Nov15", which year_of's word boundary never matches, leaving the
        # record with no year.
        y = year_of(" ".join(date.itertext())) if date is not None else None
        if y is None:
            y = year_of(a.findtext("ArticleDate/Year") or "")
        recs.append(make_record(title="".join((a.find("ArticleTitle") if a.find("ArticleTitle") is not None else ET.Element("x")).itertext()),
                                abstract=" ".join(parts), authors=names, year=y, doi=doi or "", pmid=cit.findtext("PMID") or "",
                                journal=a.findtext("Journal/Title") or "",
                                languages=[x.text or "" for x in a.findall("Language")],
                                types=[x.text or "" for x in a.findall("PublicationTypeList/PublicationType")]))
    return recs



def cmd_repair_years(args):
    """Fill in what saved PubMed records lack, from PubMed's own summary (200
    PMIDs a request): the year (records imported before the PubDate fix), and the
    language and publication types the protocol's `limits` filter on (an RIS
    export from PubMed carries neither). `repair-metadata` is the same command."""
    need_review()
    recs = read_json(RECORDS, [])
    todo = [r for r in recs if r.get("pmid") and (r.get("year") is None or "languages" not in r or "types" not in r)]
    years = filled = 0
    for i in range(0, len(todo), 200):
        chunk = todo[i:i + 200]
        body = fetch(f"{EUTILS}/esummary.fcgi?db=pubmed&retmode=json&id={','.join(r['pmid'] for r in chunk)}")
        result = (json.loads(body).get("result") or {})
        for r in chunk:
            got = result.get(r["pmid"]) or {}
            y = year_of(got.get("pubdate") or got.get("epubdate") or "")
            if r.get("year") is None and y:
                r["year"] = y
                years += 1
            meta = make_record(languages=got.get("lang") or [], types=got.get("pubtype") or [])
            for k in ("languages", "types"):
                if k not in r:
                    # [] = PubMed was asked and gave nothing usable: not asked again.
                    r[k] = meta.get(k, [])
                    filled += bool(r[k])
        time.sleep(0.4)
    write_json(RECORDS, recs)
    print(f"{len(todo)} PubMed record(s) checked: {years} got a year, {filled} language/type field(s) filled.")


def cmd_limits(args):
    """`limits [FILE]`: what the protocol's limits (or FILE's, a draft
    protocol) would remove before screening, by reason, with examples, and how
    many records give no language or type (kept). Changes nothing."""
    need_review()
    p = load_input(args[0]) if args and not args[0].startswith("--") else protocol()
    if not p or not p.get("limits"):
        fail("No `limits` in the protocol. Add e.g. {\"limits\": {\"years\": [2016, 2024], \"languages\": [\"en\"], "
             "\"excludeTypes\": [\"editorial\", \"comment\", \"erratum\", \"retraction-notice\", \"retracted\"]}}.")
    bad = check_limits(p["limits"])
    if bad:
        fail("Limits refused: " + "; ".join(bad) + ".")
    main = [r for r in live_records() if r["kind"] != "other"]
    out, examples = {}, {}
    for r in main:
        why = limit_reason(r, p)
        if why:
            key = "year" if why.startswith("published") else why.split(":")[0]
            out[key] = out.get(key, 0) + 1
            examples.setdefault(key, [])
            if len(examples[key]) < 3:
                examples[key].append(f"{r['id']} ({why}) {r['title'][:90]}")
    lim = p["limits"]
    no_lang = sum(1 for r in main if not r.get("languages")) if lim.get("languages") else 0
    no_type = sum(1 for r in main if not r.get("types")) if lim.get("excludeTypes") else 0
    fixable = sum(1 for r in main if r.get("pmid") and ("languages" not in r or "types" not in r))
    removed = sum(out.values())
    words = [f"Of {len(main)} database/register records, {removed} would be removed before screening by the limits"
             + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(out.items(), key=lambda kv: -kv[1])) + ")" if out else "")
             + f", leaving {len(main) - removed} to screen."]
    if no_lang or no_type:
        words.append(f"{no_lang} record(s) give no language and {no_type} no publication type: they are kept and screened as usual.")
    if fixable:
        words.append(f"{fixable} PubMed record(s) lack language or type: `{script_cmd()} repair-metadata` fills them from PubMed (free).")
    print(json.dumps({"removed": removed, "byReason": out, "examples": examples, "inWords": words}, indent=1, ensure_ascii=False))


def pubmed_head(text):
    """NCBI can answer HTTP 200 with an error inside. Read as "0 results", that
    would put an empty search in the record and in the diagram."""
    head = json.loads(text).get("esearchresult") or {}
    if head.get("ERROR") or "count" not in head:
        fail(f"PubMed could not run the search, nothing was saved: {str(head.get('ERROR') or 'no result count')[:200]}")
    return head


def search_pubmed(q, lo, hi, cap=None):
    """Every record, or with `cap` (the find-papers skill's table) the `cap`
    most relevant ones: PubMed's Best Match order, and no refusal above SEARCH_MAX."""
    term = urllib.parse.quote(pubmed_query(q, lo, hi))
    order = "&sort=relevance" if cap else ""
    head = pubmed_head(fetch(f"{EUTILS}/esearch.fcgi?db=pubmed&retmode=json&usehistory=y&retmax=1{order}&term={term}"))
    total = int(head.get("count") or 0)
    if total > SEARCH_MAX and not cap:
        fail(f"PubMed reports {total} results, over the {SEARCH_MAX} this will pull. Narrow the query first; nothing was saved.")
    recs = []
    for start in range(0, min(total, cap) if cap else total, 200):
        recs += parse_pubmed_xml(fetch(f"{EUTILS}/efetch.fcgi?db=pubmed&retmode=xml&retstart={start}&retmax=200"
                                       f"&WebEnv={head['webenv']}&query_key={head['querykey']}"))
        print(f"  PubMed: {len(recs)} of {total}", file=sys.stderr)
        time.sleep(0.4)
    return recs, total


def openalex_abstract(index):
    if not index:
        return ""
    words = {}
    for w, places in index.items():
        for p in places:
            words[p] = w
    return " ".join(words[k] for k in sorted(words))


def openalex_record(w):
    ids = w.get("ids") or {}
    pm = str(ids.get("pmid") or "").rstrip("/").rsplit("/", 1)[-1]
    loc = ((w.get("primary_location") or {}).get("source") or {})
    return make_record(title=w.get("title") or w.get("display_name"), abstract=openalex_abstract(w.get("abstract_inverted_index")),
                       authors=[((a.get("author") or {}).get("display_name") or "") for a in (w.get("authorships") or [])],
                       year=w.get("publication_year"), doi=w.get("doi") or "", pmid=pm, journal=loc.get("display_name") or "",
                       languages=[w["language"]] if w.get("language") else [], types=[w["type"]] if w.get("type") else [])


def openalex_filter_text(q):
    """A comma starts a new OpenAlex filter; inside a query it must be a space."""
    return re.sub(r"\s+", " ", q.replace(",", " ")).strip()


def search_openalex(q, lo, hi, count_only=False, cap=None):
    """All pages (or, with count_only, just the reported total). Through Multilo
    when the app signed this shell in; with the user's own key otherwise."""
    if scholar_relay():
        recs, cursor, total = [], "*", None
        while cursor:
            page = relay_post({"source": "openalex", "search": q, "from": lo, "to": hi, "cursor": cursor, "countOnly": count_only})
            total = int((page.get("meta") or {}).get("count") or 0) if total is None else total
            if count_only:
                return [], total
            if total > SEARCH_MAX and not cap:
                fail(f"OpenAlex reports {total} results, over the {SEARCH_MAX} this will pull. Narrow the query first; nothing was saved.")
            rows = page.get("results") or []
            recs += [openalex_record(w) for w in rows]
            print(f"  OpenAlex: {len(recs)} of {total}", file=sys.stderr)
            cursor = (page.get("meta") or {}).get("next_cursor") if rows else None
            if cap and len(recs) >= cap:
                return recs[:cap], total
        return recs, total
    key = os.environ.get("OPENALEX_API_KEY")
    if not key:
        no_openalex_access()
    filters = [f"title_and_abstract.search:{openalex_filter_text(q)}"]
    if lo:
        filters.append(f"from_publication_date:{lo}-01-01")
    if hi:
        filters.append(f"to_publication_date:{hi}-12-31")
    base = f"{OPENALEX}?per-page={1 if count_only else 200}&filter={urllib.parse.quote(','.join(filters))}&api_key={urllib.parse.quote(key)}"
    recs, cursor, total = [], "*", None
    while cursor:
        page = json.loads(fetch(f"{base}&cursor={urllib.parse.quote(cursor)}"))
        total = (page.get("meta") or {}).get("count") if total is None else total
        if count_only:
            return [], int(total or 0)
        if total and total > SEARCH_MAX and not cap:
            fail(f"OpenAlex reports {total} results, over the {SEARCH_MAX} this will pull. Narrow the query first; nothing was saved.")
        rows = page.get("results") or []
        recs += [openalex_record(w) for w in rows]
        print(f"  OpenAlex: {len(recs)} of {total}", file=sys.stderr)
        cursor = (page.get("meta") or {}).get("next_cursor") if rows else None
        if cap and len(recs) >= cap:
            return recs[:cap], total or 0
        time.sleep(0.15)
    return recs, total or 0


def europepmc_query(q, lo, hi):
    return f"({q}) AND (PUB_YEAR:[{lo or 1800} TO {hi or 3000}])" if lo or hi else q


def europepmc_record(r):
    names = [n.strip() for n in re.split(r",\s*", (r.get("authorString") or "").rstrip(".")) if n.strip()]
    journal = (((r.get("journalInfo") or {}).get("journal") or {}).get("title")) or r.get("journalTitle") or ""
    return make_record(title=r.get("title") or "", abstract=re.sub(r"<[^>]+>", " ", r.get("abstractText") or ""),
                       authors=names, year=year_of(r.get("pubYear") or ""), doi=r.get("doi") or "",
                       pmid=r.get("pmid") or "", journal=journal, languages=[r["language"]] if r.get("language") else [],
                       types=((r.get("pubTypeList") or {}).get("pubType") or []))


def search_europepmc(q, lo, hi, count_only=False, cap=None):
    """Europe PMC's REST search, no key: PubMed plus preprints, PMC full-text
    matches, Agricola and patents. Pages of 1,000 by cursor."""
    term = urllib.parse.quote(europepmc_query(q, lo, hi))
    size = 1 if count_only else min(1000, cap or 1000)
    recs, cursor, total = [], "*", None
    while True:
        page = json.loads(fetch(f"{EUROPEPMC}?query={term}&format=json&resultType=core&pageSize={size}&cursorMark={urllib.parse.quote(cursor)}"))
        if total is None:
            if "hitCount" not in page:
                fail(f"Europe PMC could not run the search, nothing was saved: {str(page)[:200]}")
            total = int(page.get("hitCount") or 0)
            if count_only:
                return [], total
            if total > SEARCH_MAX and not cap:
                fail(f"Europe PMC reports {total} results, over the {SEARCH_MAX} this will pull. Narrow the query first; nothing was saved.")
        rows = (page.get("resultList") or {}).get("result") or []
        recs += [europepmc_record(r) for r in rows]
        print(f"  Europe PMC: {len(recs)} of {total}", file=sys.stderr)
        nxt = page.get("nextCursorMark")
        if not rows or not nxt or nxt == cursor or len(recs) >= total or (cap and len(recs) >= cap):
            break
        cursor = nxt
        time.sleep(0.2)
    return (recs[:cap] if cap else recs), total


# ── query translation ─────────────────────────────────────────────────────

# PubMed field tag -> Europe PMC field. None = searched as words, with a note.
EPMC_FIELDS = {"tiab": "TITLE_ABS", "title/abstract": "TITLE_ABS", "ti": "TITLE", "title": "TITLE",
               "mh": "MESH", "mesh": "MESH", "mesh terms": "MESH", "majr": "MESH", "mesh major topic": "MESH",
               "au": "AUTH", "author": "AUTH", "pt": "PUB_TYPE", "publication type": "PUB_TYPE",
               "ab": "ABSTRACT", "abstract": "ABSTRACT", "tw": None, "text word": None, "all": None, "all fields": None}
TAGGED = re.compile(r'("[^"]+"|[^\s()"\[\]]+)\[([^\]]+)\]')


def translate(q, to):
    """The PubMed query in `to`'s syntax, with a note for everything that changed
    meaning. Printed for the researcher to approve; never searched on its own."""
    notes = []

    def tag(m):
        term, field = m.group(1), m.group(2).strip().lower()
        if field in ("dp", "pdat", "date - publication", "edat"):
            notes.append(f"date tag on {term} dropped: use --from/--to")
            return ""
        if to == "openalex":
            if field in ("mh", "mesh", "mesh terms", "majr", "mesh major topic", "sh"):
                notes.append(f"MeSH heading {term} searched as words in title and abstract (OpenAlex has no MeSH)")
            elif field not in ("tiab", "title/abstract", "ti", "title", "tw", "text word", "all", "all fields", "ab", "abstract"):
                notes.append(f"[{field}] on {term} dropped: OpenAlex searches title and abstract only")
            return term
        target = EPMC_FIELDS.get(field, "unknown")
        if target == "unknown":
            notes.append(f"[{field}] on {term} has no Europe PMC field: searched as words")
            return term
        return f"{target}:{term}" if target else term

    out = TAGGED.sub(tag, q)
    if to == "openalex" and "*" in out:
        notes.append("truncation (*) removed: OpenAlex matches word stems itself")
        out = out.replace("*", "")
    # A dropped term leaves its operator behind: "(… AND )", "AND AND", a trailing "AND".
    prev = None
    while prev != out:
        prev = out
        out = re.sub(r"\(\s*(AND|OR|NOT)\s+", "(", out)
        out = re.sub(r"\s+(AND|OR|NOT)\s*\)", ")", out)
        out = re.sub(r"\b(AND|OR|NOT)\s+(AND|OR|NOT)\b", r"\2", out)
        out = re.sub(r"^\s*(AND|OR)\s+|\s+(AND|OR|NOT)\s*$", "", out)
        out = re.sub(r"\(\s*\)", "", out)
        out = re.sub(r"\s{2,}", " ", out).strip()
    return out, notes


def cmd_translate(args):
    rest = positional(args, {"--to"})
    to = opt(args, "--to")
    if to not in ("europepmc", "openalex") or not rest:
        usage('translate --to europepmc|openalex "PUBMED QUERY"')
    out, notes = translate(rest[0], to)
    print(json.dumps({"pubmed": rest[0], SOURCE_NAMES[to]: out, "changes": notes,
                      "next": "Show both queries and the changes to the researcher. Search only with the one they approve."},
                     indent=1, ensure_ascii=False))


def cmd_probe(args):
    """The record count a search would bring, and what it would cost to screen. Saves nothing."""
    valued = {"--from", "--to"}
    rest = positional(args, valued)
    if len(rest) < 2 or rest[0] not in SOURCE_NAMES:
        usage('probe pubmed|europepmc|openalex "QUERY" [--from 2015] [--to 2024]')
    lo, hi = opt(args, "--from"), opt(args, "--to")
    if rest[0] == "pubmed":
        term = urllib.parse.quote(pubmed_query(rest[1], lo, hi))
        total = int(pubmed_head(fetch(f"{EUTILS}/esearch.fcgi?db=pubmed&retmode=json&retmax=0&term={term}")).get("count") or 0)
    else:
        total = (search_europepmc if rest[0] == "europepmc" else search_openalex)(rest[1], lo, hi, count_only=True)[1]
    out = {"source": SOURCE_NAMES[rest[0]], "records": total, "screeningCreditsEstimate": round(total * CREDITS_PER_RECORD)}
    limit = plan_record_limit()
    if limit:
        out["planLimit"] = limit
    if limit and total > limit:
        out["verdict"] = (f"Over this plan's review size: at most {limit} records can be screened. Narrow the question before "
                          "locking the protocol (other databases add more), or the researcher can move to a larger plan.")
    elif total > SEARCH_MAX:
        out["verdict"] = f"Too large: over {SEARCH_MAX} records cannot be pulled. Narrow the question before locking the protocol."
    elif total > LARGE_REVIEW:
        out["verdict"] = (f"Large: over {LARGE_REVIEW} records, and other databases add more. Before locking, offer the researcher a narrower "
                          "question (fewer proteins, one condition, a shorter period), a scoping review, or going ahead with this estimate.")
    else:
        out["verdict"] = "A usual size for a systematic review."
    print(json.dumps(out, indent=1))


def cmd_search(args):
    need_review()
    valued = {"--from", "--to"}
    rest = positional(args, valued)
    if len(rest) < 2 or rest[0] not in SOURCE_NAMES:
        usage('search pubmed|europepmc|openalex "QUERY" [--from 2015] [--to 2024]')
    lo, hi, q = opt(args, "--from"), opt(args, "--to"), rest[1]
    recs, total = {"pubmed": search_pubmed, "europepmc": search_europepmc, "openalex": search_openalex}[rest[0]](q, lo, hi)
    span = f" [{lo or ''}-{hi or ''}]" if lo or hi else ""
    how = "searched by review.py, all pages"
    if rest[0] == "openalex":
        how += ", through Multilo's OpenAlex access" if scholar_relay() else ", with the user's own OpenAlex key"
    add_records(recs, SOURCE_NAMES[rest[0]], "database", q + span, total, None, how)


# ── duplicates ────────────────────────────

def norm_title(t):
    t = re.sub(r"<[^>]+>", " ", str(t or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def cmd_dedupe(args):
    need_review()
    records = read_json(RECORDS, [])
    # Database and register records win over "other", then the first one seen.
    order = sorted(records, key=lambda r: (r["kind"] == "other", r["id"]))
    seen, removed, possible, by_year = {}, 0, [], {}
    for r in records:
        r["duplicateOf"], r["duplicateWhy"] = None, None
    for r in order:
        keys = [("doi", r["doi"]), ("pmid", r["pmid"])]
        title = norm_title(r["title"])
        if len(title) >= 25:
            keys.append(("title+year", f"{title}|{r['year']}"))
        hit = next(((kind, seen[(kind, v)]) for kind, v in keys if v and (kind, v) in seen), None)
        if hit:
            r["duplicateOf"], r["duplicateWhy"] = hit[1], f"same {hit[0]}"
            removed += 1
            continue
        for kind, v in keys:
            if v:
                seen[(kind, v)] = r["id"]
        # Near matches are only listed. Removing one wrongly loses a study, so a person decides.
        words = set(title.split())
        for other_id, other_words in by_year.get(r["year"], []):
            union = words | other_words
            if len(words) >= 5 and union and len(words & other_words) / len(union) >= 0.85:
                possible.append({"keep": other_id, "check": r["id"]})
                break
        by_year.setdefault(r["year"], []).append((r["id"], words))
    write_json(RECORDS, records)
    write_json(os.path.join(ROOT, "possible-duplicates.json"), possible)
    print(f"{len(records)} records, {removed} duplicate(s) removed, {len(records) - removed} left to screen.")
    if possible:
        print(f"{len(possible)} near match(es) kept and listed in {ROOT}/possible-duplicates.json for the researcher to check.")


def live_records():
    return [r for r in read_json(RECORDS, []) if not r.get("duplicateOf")]


# ── screening ─────────────────────────────

def batch_dir(stage):
    return os.path.join(ROOT, "screening", stage)


def batch_path(stage, n):
    return os.path.join(batch_dir(stage), f"batch-{int(n):04d}.json")


def decision_path(stage, n, screener):
    return os.path.join(batch_dir(stage), f"decisions-{screener}-{int(n):04d}.json")


def all_batches(stage):
    return sorted(int(re.search(r"(\d+)\.json$", p).group(1)) for p in glob.glob(os.path.join(batch_dir(stage), "batch-*.json")))


def decisions(stage, screener):
    out = {}
    for p in sorted(glob.glob(os.path.join(batch_dir(stage), f"decisions-{screener}-*.json"))):
        for d in read_json(p, {}).get("decisions", []):
            out[d["id"]] = d
    return out


def screeners_of(p):
    return SCREENERS[: int(p.get("screeners", 2))]


def resolved(stage):
    return read_json(RESOLVED, {}).get(stage, {})


def passes(d):
    return d.get("decision") in ("include", "unclear")


def stage_state(stage, p, ids):
    """Per id: pending, conflict, pass or excluded, with the deciding reason."""
    who = screeners_of(p)
    dec = {s: decisions(stage, s) for s in who}
    res = resolved(stage)
    out = {}
    for rid in ids:
        if rid in res:
            r = res[rid]
            out[rid] = ("pass" if r["decision"] == "include" else "excluded", r.get("reason"))
            continue
        got = [dec[s].get(rid) for s in who]
        if any(g is None for g in got):
            out[rid] = ("pending", None)
        elif any(g.get("quoteUnverified") for g in got):
            out[rid] = ("conflict", None)  # a quote the check could not find: the researcher decides
        elif all(passes(g) for g in got):
            out[rid] = ("pass", None)
        elif not any(passes(g) for g in got):
            out[rid] = ("excluded", got[0].get("reason"))
        else:
            out[rid] = ("conflict", None)
    return out


def ta_records(p):
    """Title and abstract screening covers database and register records with an abstract.

    A record with no abstract is never judged from its title alone, and records
    found by other methods are assessed directly, as the PRISMA template draws them."""
    return [r for r in live_records() if r["kind"] != "other" and r["abstract"] and in_limits(r, p)]


def ta_passed(p):
    live = [r for r in live_records() if r["kind"] != "other" and in_limits(r, p)]
    state = stage_state("ta", p, [r["id"] for r in live if r["abstract"]])
    return [r for r in live if not r["abstract"] or state.get(r["id"], ("pending",))[0] == "pass"]


def ft_candidates(p):
    return ta_passed(p) + [r for r in live_records() if r["kind"] == "other"]


def assessable(p):
    rep = read_json(REPORTS, {})
    return [r for r in ft_candidates(p) if not rep.get(r["id"], {}).get("notRetrieved") and rep.get(r["id"], {}).get("file")]


def plan_record_limit():
    """The most records one review may screen on the user's plan (Free
    1,000, Pro 5,000, Pro+ 20,000, Business 40,000), from the app. None = unknown or no limit."""
    try:
        n = int(os.environ.get("MULTILO_REVIEW_RECORD_LIMIT") or 0)
    except ValueError:
        return None
    return n if n > 0 else None


def check_review_size(count):
    limit = plan_record_limit()
    if limit and count > limit:
        fail(f"This review has {count} records to screen, over the {limit} this Multilo plan allows in one review. "
             "Nothing was batched. Narrow the protocol's question and searches, or the researcher can move to a larger plan.")


def cmd_batches(args):
    need_review()
    p = locked_protocol()
    stage = opt(args, "--stage")
    if stage not in STAGES:
        usage("batches --stage ta|ft [--size 25] [--pilot N]")
    pilot = opt(args, "--pilot")
    if stage == "ta":
        recs, size = ta_records(p), int(opt(args, "--size", 40))
        check_review_size(len([r for r in live_records() if r["kind"] != "other" and in_limits(r, p)]))
        split_oversized(stage, p)
    else:
        # Always one paper per full-text batch: each decision has its own quote.
        recs, size = assessable(p), 1
    done = set()
    for n in all_batches(stage):
        done.update(read_json(batch_path(stage, n), {}).get("ids", []))
    todo = [r["id"] for r in recs if r["id"] not in done]
    if pilot:
        # An even spread, not the first N: exports are often ordered by relevance.
        k = min(int(pilot), len(todo))
        todo = [todo[int(i * len(todo) / k)] for i in range(k)] if k else []
    n = max(all_batches(stage), default=0)
    made = 0
    for chunk in pack(stage, p, todo, size):
        n += 1
        made += 1
        write_json(batch_path(stage, n), {"ids": chunk, "protocol": p.get("hash"), "pilot": bool(pilot)})
    print(f"{made} new batch(es) of up to {size}, {len(todo)} record(s).")
    cmd_work(["--stage", stage])


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def batch_item(stage, r, rep):
    item = {"id": r["id"], "title": r["title"], "year": r["year"]}
    if stage == "ta":
        a = r["abstract"] or ""
        item["abstract"] = a if len(a) <= ABSTRACT_MAX else a[:ABSTRACT_MAX] + " [abstract cut here]"
    else:
        item["file"] = rep.get(r["id"], {}).get("file")
        item["text"] = paper_text(r["id"], 0, SCREEN_PIECE)
    return item


def batch_payload(stage, p, n, screener, items):
    # Neither screener is ever shown the other's decisions: that is what makes them independent.
    return {"task": "Screen each paper. You are one of two independent screeners.", "stage": stage, "question": p["question"], "include": p["include"],
            "exclude": p["exclude"], "rules": SCREEN_RULES[stage], "papers": items,
            "save": f'{script_cmd()} decide --stage {stage} --batch {n} --screener {screener} ID=DECISION ...'}


def pack(stage, p, ids, most):
    """Consecutive runs of ids whose printed batch stays within BATCH_CHARS (at most `most` each)."""
    if stage != "ta":
        return [ids[i:i + most] for i in range(0, len(ids), most)]
    by_id = {r["id"]: r for r in read_json(RECORDS, [])}
    head = len(compact(batch_payload(stage, p, 99999, "A", [])))
    out, cur, size = [], [], head
    for rid in ids:
        k = len(compact(batch_item(stage, by_id[rid], {}))) + 1
        if cur and (size + k > BATCH_CHARS or len(cur) >= most):
            out.append(cur)
            cur, size = [], head
        cur.append(rid)
        size += k
    if cur:
        out.append(cur)
    return out


def split_oversized(stage, p):
    """Batches made before BATCH_CHARS (40 records, up to 83 KB) are split so every
    worker sees all of its batch. A screener's saved decisions go with their records,
    so nothing already screened is screened again. Returns how many were split."""
    split = 0
    who = screeners_of(p)
    for n in all_batches(stage):
        if all(os.path.exists(decision_path(stage, n, s)) for s in who):
            continue
        b = read_json(batch_path(stage, n), {})
        chunks = pack(stage, p, b.get("ids", []), len(b.get("ids", [])) or 1)
        if len(chunks) < 2:
            continue
        saved = {s: read_json(decision_path(stage, n, s), None) for s in who}
        top = max(all_batches(stage))
        for i, chunk in enumerate(chunks):
            m = top + i + 1
            write_json(batch_path(stage, m), dict(b, ids=chunk, splitFrom=n))
            for s, d in saved.items():
                if d:
                    keep = set(chunk)
                    write_json(decision_path(stage, m, s), dict(d, decisions=[x for x in d["decisions"] if x["id"] in keep]))
        for s, d in saved.items():
            if d:
                os.remove(decision_path(stage, n, s))
        os.remove(batch_path(stage, n))
        split += 1
    return split


def worker_prompt(stage, n, screener):
    return f'Your task: {script_cmd()} show-batch --stage {stage} --batch {n} --screener {screener}'


SCREEN_RULES = {
    "ta": ["Save one word per paper on a single line: R00001=include R00002=exclude:CODE R00003=unclear. CODE comes from the exclude list. No heredoc, pipe, redirect or file.",
           "Exclude only when the abstract clearly fails a criterion. If you are unsure, or the abstract does not say, answer unclear: a wrong exclusion loses a study for good, while a wrong inclusion only costs one more full-text read.",
           "Databases sometimes attach the wrong abstract. If an abstract is about something else than its title, answer unclear."],
    "ft": ["The paper's text is in `text`, and its end says how to get more. Get more only if you cannot decide yet. If `text` is empty, stop and say so; do not decide from the title.",
           "Save on a single line: R00001=include or R00001=exclude:CODE, then --quote \"...\" with the sentence that decides it, copied from the paper. CODE comes from the exclude list. No heredoc, pipe, redirect or file.",
           "Inside the quote, replace every character other than letters, digits and spaces with a space. The check ignores punctuation, and the command stays one safe line."],
}


def cmd_work(args):
    need_review()
    p = locked_protocol()
    stage = opt(args, "--stage")
    if stage not in STAGES:
        usage("work --stage ta|ft [--agents]")
    if screen_service() and "--agents" not in args:
        # When Multilo's screening is available, the job is the default, not
        # worker agents listed with `batches`;
        # `--agents` is the fallback the job itself names when the route is off.
        print(json.dumps({"screenWithMultilo": True, "inWords": [
            "Multilo screens these papers itself: start the command in `next` with Bash and run_in_background: true. "
            "Do not start screening agents."], "next": f"{script_cmd()} screen --stage {stage}   (in the background)"}, indent=1))
        return
    split = split_oversized(stage, p) if stage == "ta" else 0
    pending = [(n, s) for n in all_batches(stage) for s in screeners_of(p) if not os.path.exists(decision_path(stage, n, s))]
    note = {"note": f"{split} batch(es) too large for a worker were split; nothing already saved was lost."} if split else {}
    print(json.dumps({**note, "pending": len(pending), "next": [{"batch": n, "screener": s, "subagent_type": "systematic-worker", "prompt": worker_prompt(stage, n, s)}
                                                        for n, s in pending[:6]]}, indent=1))


def cmd_show_batch(args):
    need_review()
    p = locked_protocol()
    stage, n, screener = opt(args, "--stage"), opt(args, "--batch"), opt(args, "--screener")
    if stage not in STAGES or not n or screener not in SCREENERS:
        usage("show-batch --stage ta|ft --batch N --screener A|B")
    b = read_json(batch_path(stage, n), None)
    if not b:
        fail(f"No batch {n} at stage {stage}.")
    by_id = {r["id"]: r for r in read_json(RECORDS, [])}
    rep = read_json(REPORTS, {})
    out = compact(batch_payload(stage, p, n, screener, [batch_item(stage, by_id[rid], rep) for rid in b["ids"]]))
    if len(out) > SHOW_MAX:
        # The worker would see only a preview. Never print it: say what fixes it.
        fail(f"Batch {n} is too large to show in one piece ({len(out)} characters). Nothing was screened. "
             f"The main chat runs `review.py work --stage {stage}`, which splits it, then starts the new workers.")
    print(out)


def report_text(path):
    pages = page_texts(path)
    return "\n".join(pages) if pages is not None else None


def squash(s):
    return re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKC", str(s or "")).lower())


# PDF noise between a paper's words that a screener rightly leaves out of a
# quote, which made many true quotes fail: preprint line numbers
# ("con-\n275 \nfirmed"), running headers ("ARTICLE IN PRESS" mid-sentence)
# and citation marks ("species [2], illustrating").
CITE_BRACKET = re.compile(r"\[\s*\d{1,3}(?:\s*[,–—-]\s*\d{1,3})*\s*\]")
CITE_SUPER = re.compile(r"(?<=[A-Za-z\)\]][.,;:])\d{1,3}(?:[,–-]\d{1,3})*(?=\s)")


def text_for_check(pages):
    """The paper without line/page numbers, lines repeated on 3+ pages, and
    citation marks. Used ONLY by the quote check, next to the raw text: the
    worker still reads every number (tables hold one per line)."""
    by_page = [p.splitlines() for p in pages]
    seen = {}
    for lines in by_page:
        for s in {l.strip() for l in lines}:
            if s and len(s) <= 80:
                seen[s] = seen.get(s, 0) + 1
    repeated = {s for s, c in seen.items() if c >= 3}
    kept = [l for lines in by_page for l in lines
            if not re.fullmatch(r"\d{1,4}", l.strip()) and l.strip() not in repeated]
    return CITE_SUPER.sub("", CITE_BRACKET.sub(" ", "\n".join(kept)))


def quote_in_paper(quote, pages):
    q = squash(quote)
    return q in squash("\n".join(pages)) or squash(CITE_BRACKET.sub(" ", quote)) in squash(text_for_check(pages))


def page_texts(path):
    """A report's text page by page, or None when it has none we can read."""
    if not path or not os.path.exists(path):
        return None
    if not path.lower().endswith(".pdf"):
        with open(path, encoding="utf-8", errors="replace") as f:
            return [f.read()]
    try:
        try:
            import pymupdf
        except ImportError:
            import fitz as pymupdf
        doc = pymupdf.open(path)
        return [doc[i].get_text() for i in range(doc.page_count)]
    except ImportError:
        pass
    try:
        import pypdf
        return [(p.extract_text() or "") for p in pypdf.PdfReader(path).pages]
    except ImportError:
        pass
    if shutil.which("pdftotext"):
        text = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True).stdout
        return text.split("\f")
    return None


def without_references(text):
    """The reference list is often a third of a paper and never holds trial data.
    Only what the worker reads is cut: the quote check still uses the whole text."""
    hits = list(re.finditer(r"^[ \t]*(references|bibliography|literature cited|works cited)[ \t:.]*$", text, re.I | re.M))
    if hits and hits[-1].start() > len(text) * 0.4:
        return text[:hits[-1].start()].rstrip() + "\n\n[Reference list left out.]"
    return text


def paper_text(rid, start=0, size=None, worker=None):
    """(text of this piece, or None when the report has no readable text)."""
    pages = page_texts((read_json(REPORTS, {}).get(rid) or {}).get("file"))
    if not pages or not "".join(pages).strip():
        return None
    text = without_references("\n".join(f"--- Page {i + 1} ---\n{t.strip()}" for i, t in enumerate(pages)))
    piece = text[start:start + (size or PAPER_PIECE)]
    end = start + len(piece)
    if worker:
        path = read_progress_path(worker, rid)
        write_json(path, {"end": max(end, read_json(path, {}).get("end", 0)), "total": len(text)})
    if end < len(text):
        who = f" --worker {worker}" if worker else ""
        piece += f"\n\n[{end} of {len(text)} characters. For more: {script_cmd()} paper {rid} --from {end}{who}]"
    return piece


def read_progress_path(worker, rid):
    return os.path.join(ROOT, "read", f"{worker}-{rid}.json")


def unread_command(worker, rid):
    """The command that continues a paper this worker has not finished, or None."""
    done = read_json(read_progress_path(worker, rid), None)
    if not done or done["end"] >= done["total"]:
        return None
    return f'{script_cmd()} paper {rid} --from {done["end"]} --worker {worker}'


def cmd_paper(args):
    """The worker reads the same text the quote check uses, so a true quote is
    always found, and no page images are sent to the model."""
    need_review()
    rest = positional(args, {"--from", "--worker"})
    if not rest:
        usage("paper ID [--from N] [--worker A|B]")
    piece = paper_text(rest[0], int(opt(args, "--from", 0)), worker=opt(args, "--worker"))
    if piece is None:
        fail(f"{rest[0]} has no readable text (no file, or a scan). Read its file with the Read tool, and say so when you save.")
    print(piece)


def parse_tokens(tokens, quote):
    """The worker's form: one line, no shell composition, so the skill's own
    allowed-tools grant covers it and no approval card appears per batch."""
    rows = []
    for t in tokens:
        rid, _, rest = t.partition("=")
        rid, rest = rid.strip(), rest.replace(" ", "")
        dec, _, reason = rest.partition(":")
        rows.append({"id": rid, "decision": dec, "reason": reason or None, "quote": quote})
    return rows


def decision_tokens(words):
    """The decide words as R00001=include tokens, or None when they are a file.
    Forgives the two slips seen from workers: every decision in one quoted
    argument, and a space after the colon (`exclude: not-disease`)."""
    parts = [w for word in words for w in word.split()]
    if not parts or "=" not in parts[0]:
        return None
    out = []
    for w in parts:
        if "=" in w:
            out.append(w)
        elif out and out[-1].endswith(":"):
            out[-1] += w
        else:
            return None
    return out


def cmd_decide(args):
    need_review()
    p = locked_protocol()
    valued = {"--stage", "--batch", "--screener", "--quote"}
    files = positional(args, valued)
    stage, n, screener = opt(args, "--stage"), opt(args, "--batch"), opt(args, "--screener")
    if stage not in STAGES or not n or screener not in screeners_of(p) or not files:
        usage("decide --stage ta|ft --batch N --screener A|B R00001=include R00002=exclude:CODE [--quote TEXT] (or a JSON FILE, or - for stdin)")
    batch = read_json(batch_path(stage, n), None)
    if not batch:
        fail(f"No batch {n} at stage {stage}.")
    tokens = decision_tokens(files)
    if tokens:
        rows = parse_tokens(tokens, opt(args, "--quote"))
    else:
        raw = load_input(files[0])
        rows = raw.get("decisions") if isinstance(raw, dict) else raw
    if not isinstance(rows, list):
        fail("Expected a JSON list of decisions.")
    codes = {e["code"] for e in p["exclude"]}
    want = set(batch["ids"])
    rep = read_json(REPORTS, {})
    problems, keep, seen, missed = [], [], set(), []
    misses_path = os.path.join(ROOT, "screening", "quote-misses.json")
    misses = read_json(misses_path, {})
    allowed = ("include", "exclude", "unclear") if stage == "ta" else ("include", "exclude")
    for d in rows:
        rid = str(d.get("id") or "")
        if rid not in want:
            problems.append(f"{rid or '(no id)'} is not in this batch")
            continue
        seen.add(rid)
        dec = d.get("decision")
        if dec not in allowed:
            problems.append(f"{rid}: decision must be one of {', '.join(allowed)}")
        elif dec == "exclude" and d.get("reason") not in codes:
            problems.append(f"{rid}: an exclusion needs a reason code from the protocol ({', '.join(sorted(codes))})")
        unverified = False
        if dec in allowed and not (dec == "exclude" and d.get("reason") not in codes) and stage == "ft":
            quote = clean(d.get("quote"))
            pages = page_texts(rep.get(rid, {}).get("file"))
            if len(quote) < MIN_QUOTE_CHARS:
                problems.append(f"{rid}: a full-text decision needs a quote from the paper")
            elif pages is not None and not quote_in_paper(quote, pages):
                # A second miss is saved, marked, and goes to the researcher as
                # a conflict: one bad quote must not hold the review (the run's
                # R00513 failed 5 times and stayed undecided).
                key = f"{stage}:{rid}:{screener}"
                if misses.get(key, 0) >= 1:
                    unverified = True
                else:
                    misses[key] = 1
                    missed.append(f"{rid}: that quote is not in the paper, word for word. Copy one sentence again "
                                  f"from `paper {rid}`, unchanged; if the second quote also misses, the decision is "
                                  "saved for the researcher to check")
        row = {"id": rid, "decision": dec, "reason": d.get("reason") if dec == "exclude" else None,
               "why": clean(d.get("why"))[:300], "quote": clean(d.get("quote"))[:600] or None}
        if unverified:
            row["quoteUnverified"] = True
        keep.append(row)
    missing = sorted(want - seen)
    if missing:
        problems.append("no decision for " + ", ".join(missing))
    if missed:
        write_json(misses_path, misses)
    if problems or missed:
        fail("Nothing saved: " + "; ".join(problems + missed) + ".")
    write_json(decision_path(stage, n, screener), {"screener": screener, "at": now(), "protocol": p.get("hash"), "decisions": keep})
    flagged = [r["id"] for r in keep if r.get("quoteUnverified")]
    note = (f" The quote for {', '.join(flagged)} was still not found in the paper: saved and marked for the researcher "
            "to check (it shows in `conflicts`).") if flagged else ""
    print(f"Saved {len(keep)} decision(s) for batch {n}, screener {screener}.{note}")


def cohen_kappa(a, b):
    """Cohen's kappa over keep/exclude. None when it cannot be computed honestly."""
    pairs = [(passes(a[k]), passes(b[k])) for k in a if k in b]
    if not pairs:
        return None
    n = len(pairs)
    po = sum(x == y for x, y in pairs) / n
    pa, pb = sum(x for x, _ in pairs) / n, sum(y for _, y in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe >= 1 else round((po - pe) / (1 - pe), 3)


def stage_ids(stage, p):
    return [r["id"] for r in (ta_records(p) if stage == "ta" else assessable(p))]


def cmd_conflicts(args):
    need_review()
    p = locked_protocol()
    stage = opt(args, "--stage")
    if stage not in STAGES:
        usage("conflicts --stage ta|ft")
    state = stage_state(stage, p, stage_ids(stage, p))
    by_id = {r["id"]: r for r in read_json(RECORDS, [])}
    a, b = decisions(stage, "A"), decisions(stage, "B")
    rows = [{"id": k, "title": by_id[k]["title"], "year": by_id[k]["year"], "A": a.get(k), "B": b.get(k)}
            for k, (s, _) in state.items() if s == "conflict"]
    if "--xlsx" in args:
        # More than a question card holds (4): one sheet the researcher fills
        # in, read back by `resolve --stage S --file PATH`.
        path = os.path.join(ROOT, f"conflicts-{stage}.xlsx")
        codes = ", ".join(e["code"] for e in p["exclude"])

        def side(d):
            d = d or {}
            return [d.get("decision") or "", d.get("reason") or "", d.get("why") or "",
                    ("NOT FOUND IN THE PAPER: " if d.get("quoteUnverified") else "") + (d.get("quote") or "")]
        sheet = [["Record", "Title", "Year", "Link", "A decision", "A reason", "A why", "A quote", "B decision", "B reason", "B why", "B quote",
                  "Your decision (include or exclude)", f"Reason code if exclude ({codes})", "Why (required)"]]
        for r in rows:
            sheet.append([r["id"], r["title"], r["year"] or "", doi_link(by_id[r["id"]])] + side(r["A"]) + side(r["B"]) + ["", "", ""])
        write_xlsx(path, [(f"Conflicts {stage}", sheet)])
        print(json.dumps({"conflicts": len(rows), "sheet": path, "unclearRules": unclear_rule_words(stage, p),
                          "next": f"The researcher fills in the last three columns and saves; then: {script_cmd()} resolve --stage {stage} --file {path}"},
                         indent=1))
        return
    f = flow()
    print(json.dumps({"conflicts": rows, "kappa": cohen_kappa(a, b) if int(p.get("screeners", 2)) == 2 else None,
                      "unclearRules": unclear_rule_words(stage, p), "open": f["open"], "counts": {k: len(v) for k, v in f["box"].items()}}, indent=1, ensure_ascii=False))


def cmd_resolve(args):
    need_review()
    p = locked_protocol()
    valued = {"--stage", "--reason", "--why", "--file"}
    rest = positional(args, valued)
    stage, reason, why = opt(args, "--stage"), opt(args, "--reason"), opt(args, "--why")
    if opt(args, "--file"):
        return resolve_from_sheet(p, stage, opt(args, "--file"))
    if stage not in STAGES or len(rest) < 2 or rest[1] not in ("include", "exclude") or not why:
        usage("resolve ID --stage ta|ft include|exclude [--reason CODE] --why TEXT")
    if rest[1] == "exclude" and reason not in {e["code"] for e in p["exclude"]}:
        fail("An exclusion needs a --reason code from the protocol.")
    if rest[0] not in stage_ids(stage, p):
        fail(f"{rest[0]} is not at stage {stage}.")
    data = read_json(RESOLVED, {})
    data.setdefault(stage, {})[rest[0]] = {"decision": rest[1], "reason": reason if rest[1] == "exclude" else None, "why": why, "at": now()}
    write_json(RESOLVED, data)
    print(f"{rest[0]}: {rest[1]}.")



def resolve_from_sheet(p, stage, path):
    """Read the researcher's filled-in conflicts sheet. A row with no decision
    is left open; a row that cannot be saved is named, and the rest are saved."""
    if stage not in STAGES:
        usage("resolve --stage ta|ft --file PATH")
    if not os.path.exists(path):
        fail(f"{path} does not exist.")
    rows = read_xlsx(path)
    if not rows:
        fail("That sheet is empty.")
    head = [h.lower() for h in rows[0]]

    def col(word):
        return next((i for i, h in enumerate(head) if h.startswith(word)), None)
    i_id, i_dec, i_code, i_why = col("record"), col("your decision"), col("reason code"), col("why (required)")
    if None in (i_id, i_dec, i_why):
        fail("That is not a conflicts sheet from `conflicts --xlsx` (its columns are missing).")
    codes = {e["code"] for e in p["exclude"]}
    ids = set(stage_ids(stage, p))
    data = read_json(RESOLVED, {})
    saved, open_rows, refused = [], [], []
    for row in rows[1:]:
        get = lambda i: (row[i] if i is not None and i < len(row) else "").strip()
        rid, dec, code, why = get(i_id), get(i_dec).lower(), get(i_code), get(i_why)
        if not rid:
            continue
        if not dec:
            open_rows.append(rid)
            continue
        if dec not in ("include", "exclude"):
            refused.append(f"{rid}: decision must be include or exclude")
        elif dec == "exclude" and code not in codes:
            refused.append(f"{rid}: an exclusion needs a reason code ({', '.join(sorted(codes))})")
        elif not why:
            refused.append(f"{rid}: say why")
        elif rid not in ids:
            refused.append(f"{rid}: not at stage {stage}")
        else:
            data.setdefault(stage, {})[rid] = {"decision": dec, "reason": code if dec == "exclude" else None,
                                               "why": f"Researcher (sheet): {why}", "at": now()}
            saved.append(rid)
    write_json(RESOLVED, data)
    print(f"{len(saved)} conflict(s) settled from the sheet."
          + (f" Still open (no decision filled in): {', '.join(open_rows)}." if open_rows else "")
          + (f" Not saved: {'; '.join(refused)}." if refused else ""))


def cmd_reports(args, sub):
    need_review()
    data = read_json(REPORTS, {})
    if not args:
        usage(f"{sub} ID ...")
    if args[0] not in {r["id"] for r in read_json(RECORDS, [])}:
        fail(f"No record {args[0]}.")
    entry = data.setdefault(args[0], {})
    if sub == "attach":
        if len(args) < 2 or not os.path.exists(args[1]):
            fail("attach ID PATH: that file does not exist.")
        if attach_file(data, args[0], args[1]):
            print(f"{args[0]} had been screened on other text (its abstract); it will be screened again on this file.")
    elif sub == "not-retrieved":
        why = opt(args, "--why")
        if not why:
            usage("not-retrieved ID --why TEXT")
        entry.update(notRetrieved=why, file=None)
    else:
        if len(args) < 2:
            usage("same-study ID MAIN_ID")
        entry.update(studyOf=args[1])
    write_json(REPORTS, data)
    print(f"{args[0]}: saved.")




# ── screening as one job: one model call per paper ───────────────────────────
#
# Each paper is screened by ONE call to
# Multilo's /api/multilo/review-screen with the shell's scoped pass, A and B as
# separate calls (B reads the criteria reversed), instead of the chat model
# starting ~50 rounds of worker agents. Answers go to screening/<stage>/job-S.jsonl
# as they come (resumable), and a batch's decisions file is written when every
# paper in it has an answer, in the same format `decide` writes, so status,
# conflicts, PRISMA and the report are unchanged. Users on their own API keys,
# or with no Multilo pass, keep the worker agents.

SCREEN_PATH = "/api/multilo/review-screen"
SCREEN_WORKERS = 8
# Title/abstract papers per call (the route takes up to 10): one per call cost
# 1.7x the worker agents (13.3 vs 7.8 credits for 186 records).
SCREEN_PACK = 10
SCREEN_TEXT_MAX = 58000
# Credits per call, measured on one small review (two workers per record).
SCREEN_CALL_CREDITS = {"ta": CREDITS_PER_RECORD / 2, "ft": CREDITS_PER_FULL_TEXT / 2}


class ScreenStop(Exception):
    """The job cannot go on (sign-in ended, credits, plan): says why."""


class ScreenUnavailable(Exception):
    """Multilo's screening is not there: the worker agents do it instead."""


def screen_service():
    """(url, token) of Multilo's screening route, or None: no pass in this shell,
    or the user runs on their own API keys (they keep the worker agents)."""
    if os.environ.get("MULTILO_OWN_KEYS") == "1":
        return None
    url, token = os.environ.get("MULTILO_SCHOLAR_URL"), os.environ.get("MULTILO_SCHOLAR_TOKEN")
    if not (url and token):
        return None
    return re.sub(r"/api/multilo/scholar-search/?$", SCREEN_PATH, url), token


def screen_post(service, payload, tries=4):
    url, token = service
    body = json.dumps(payload).encode("utf-8")
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "User-Agent": UA, "Content-Type": "application/json", "Accept-Encoding": "gzip", "Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(read_body(r))
        except urllib.error.HTTPError as e:
            last = e
            text = e.read().decode("utf-8", "replace")
            try:
                data = json.loads(text)
            except ValueError:
                data = {}
            msg = data.get("message") or ""
            if e.code == 422:
                return data          # the model's answer did not check out: retried by the caller
            if e.code == 503 and data.get("error") in ("screening_unavailable", "provider_key_missing", "model_pricing_incomplete"):
                raise ScreenUnavailable(msg or "screening is not set up")
            if e.code == 401:
                raise ScreenStop("the app's Multilo sign-in for screening has ended. Run it again in a minute (the app renews it).")
            if e.code in (402, 403, 428) or (e.code == 400 and data.get("error") not in ("upstream_error",)):
                raise ScreenStop(msg or f"refused ({e.code})")
            wait = retry_wait(e.code, e.headers, text)
            if wait is None:
                break
            time.sleep(wait)
        except Exception as e:
            last = e
            time.sleep(2.0 * (attempt + 1))
    raise ScreenStop(f"Multilo's screening did not answer: {last}")


def job_path(stage, screener):
    return os.path.join(batch_dir(stage), f"job-{screener}.jsonl")


def job_answers(stage, screener):
    out = {}
    path = job_path(stage, screener)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    a = json.loads(line)
                    out[a["id"]] = a
                except (ValueError, KeyError):
                    continue
    return out


def screen_payload(stage, p, screener, rec, rep):
    record = {"id": rec["id"], "title": rec["title"], "abstract": rec.get("abstract") or "", "text": ""}
    if stage == "ft":
        pages = page_texts((rep.get(rec["id"]) or {}).get("file")) or []
        record["text"] = without_references("\n".join(pages))[:SCREEN_TEXT_MAX]
    return {"stage": stage, "screener": screener, "question": p["question"], "include": p["include"], "exclude": p["exclude"], "record": record}


def screen_pack(service, p, screener, recs):
    """Title/abstract: one call for a pack of papers, one answer each. A paper
    the model skipped or answered wrongly is asked again (in a smaller pack)
    up to twice, then left as failed so the next run tries it."""
    rows, charged, left, problem = {}, 0.0, list(recs), ""
    for attempt in range(3):
        if not left:
            break
        payload = {"stage": "ta", "screener": screener, "question": p["question"], "include": p["include"], "exclude": p["exclude"],
                   "records": [{"id": r["id"], "title": r["title"], "abstract": r.get("abstract") or ""} for r in left]}
        res = screen_post(service, payload)
        charged += float(res.get("charged") or 0)
        got = {a["id"]: a for a in (res.get("answers") or ([res["answer"]] if res.get("answer") else []))}
        if not got:
            problem = res.get("message") or "no answer"
        for r in left:
            a = got.get(r["id"])
            if a:
                rows[r["id"]] = {"id": r["id"], "decision": a["decision"], "reason": a.get("reason"), "why": (a.get("why") or "")[:300],
                                 "quote": None, "criteria": a.get("criteria") or [], "model": res.get("model")}
        left = [r for r in left if r["id"] not in rows]
    out = [rows[r["id"]] if r["id"] in rows else {"id": r["id"], "failed": problem or "not answered"} for r in recs]
    for row in out:
        row["charged"] = round(charged / len(out), 5)
    return out


def screen_one(service, stage, p, screener, rec, rep):
    """One paper, one screener: the answer, checked; a full-text quote that is
    not in the paper is asked for once more, then kept and marked."""
    payload = screen_payload(stage, p, screener, rec, rep)
    pages = page_texts((rep.get(rec["id"]) or {}).get("file")) if stage == "ft" else None
    charged, tries, problem = 0.0, 0, ""
    for attempt in range(3):
        res = screen_post(service, payload)
        charged += float(res.get("charged") or 0)
        ans = res.get("answer")
        if not ans:
            problem = res.get("message") or "no answer"
            continue
        row = {"id": rec["id"], "decision": ans["decision"], "reason": ans.get("reason"), "why": (ans.get("why") or "")[:300],
               "quote": ans.get("quote"), "criteria": ans.get("criteria") or [], "model": res.get("model"), "charged": round(charged, 4)}
        if stage == "ft" and pages is not None and not quote_in_paper(row["quote"] or "", pages):
            tries += 1
            if tries < 2:
                problem = "quote not in the paper"
                continue
            row["quoteUnverified"] = True
        return row
    return {"id": rec["id"], "failed": problem, "charged": round(charged, 4)}


def flush_batches(stage, p):
    """Write each batch's decisions file once its screener has every paper."""
    written = 0
    for s in screeners_of(p):
        answers = job_answers(stage, s)
        for n in all_batches(stage):
            if os.path.exists(decision_path(stage, n, s)):
                continue
            ids = read_json(batch_path(stage, n), {}).get("ids", [])
            if ids and all(i in answers and not answers[i].get("failed") for i in ids):
                rows = []
                for i in ids:
                    a = answers[i]
                    row = {"id": i, "decision": a["decision"], "reason": a.get("reason") if a["decision"] == "exclude" else None,
                           "why": a.get("why") or "", "quote": a.get("quote") or None, "criteria": a.get("criteria") or [],
                           # The protocol this answer was made under: a batch rewritten
                           # after `screen --again` keeps its other answers' own.
                           "protocol": a.get("protocol") or p.get("hash")}
                    if a.get("quoteUnverified"):
                        row["quoteUnverified"] = True
                    rows.append(row)
                write_json(decision_path(stage, n, s), {"screener": s, "at": now(), "protocol": p.get("hash"), "by": "screening job",
                                                        "decisions": rows})
                written += 1
    return written


def run_screening(stage, p, budget_s, credit_cap=None, quiet=False):
    """Screen every batched paper that a screener has no answer for. Returns
    {"done", "screened", "failed", "credits", "stopped", "unavailable"}."""
    service = screen_service()
    if not service:
        return {"unavailable": "no Multilo screening in this shell (own API keys, or not signed in)"}
    rep = read_json(REPORTS, {})
    by_id = {r["id"]: r for r in read_json(RECORDS, [])}
    todo = []
    for s in screeners_of(p):
        have = job_answers(stage, s)
        for n in all_batches(stage):
            if os.path.exists(decision_path(stage, n, s)):
                continue
            todo += [(s, i) for i in read_json(batch_path(stage, n), {}).get("ids", []) if i not in have or have[i].get("failed")]
    est = len(todo) * SCREEN_CALL_CREDITS[stage]
    cap = credit_cap if credit_cap is not None else max(1.0, est * 1.2)
    # Title/abstract: packs of SCREEN_PACK papers per screener, one call each.
    if stage == "ta":
        units = []
        for s in screeners_of(p):
            ids = [i for (who, i) in todo if who == s]
            units += [(s, ids[k:k + SCREEN_PACK]) for k in range(0, len(ids), SCREEN_PACK)]
    else:
        units = [(s, [i]) for (s, i) in todo]
    started = time.monotonic()
    from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
    spent, done, failed, stopped, calls_done = 0.0, 0, 0, None, 0
    queue, running = list(units), {}
    with ThreadPoolExecutor(max_workers=SCREEN_WORKERS) as pool:
        while queue or running:
            while queue and len(running) < SCREEN_WORKERS and not stopped:
                if time.monotonic() - started > budget_s:
                    stopped = "time"
                    break
                # Calls still out count at their expected cost: 8 parallel calls
                # must not all be sent past the cap before the first charge returns.
                inflight = sum(len(ids) for (_, ids) in running.values()) + len(queue[0][1])
                if spent + inflight * SCREEN_CALL_CREDITS[stage] > cap:
                    if not running:
                        stopped = "credits"
                    break
                s, ids = queue.pop(0)
                if stage == "ta":
                    fut = pool.submit(screen_pack, service, p, s, [by_id[i] for i in ids])
                else:
                    fut = pool.submit(lambda s_=s, i_=ids[0]: [screen_one(service, stage, p, s_, by_id[i_], rep)])
                running[fut] = (s, ids)
            if not running:
                if queue and not stopped:
                    stopped = "credits"
                break
            finished, _ = wait(list(running), return_when=FIRST_COMPLETED)
            for fut in finished:
                s, ids = running.pop(fut)
                try:
                    rows = fut.result()
                except ScreenUnavailable as e:
                    stopped = stopped or f"unavailable: {e}"
                    queue = []
                    continue
                except ScreenStop as e:
                    stopped = stopped or f"stop: {e}"
                    queue = []
                    continue
                with open(job_path(stage, s), "a", encoding="utf-8") as f:
                    for row in rows:
                        spent += float(row.get("charged") or 0)
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                        failed += bool(row.get("failed"))
                        done += not row.get("failed")
                calls_done += 1
                if not quiet and calls_done % 5 == 0:
                    print(f"  Screening ({stage}): {done + failed} of {len(todo)}, {round(spent, 2)} credits.", flush=True)
    flush_batches(stage, p)
    left = len(todo) - done
    return {"done": left == 0, "screened": done, "failed": failed, "left": left, "credits": round(spent, 2), "estimate": round(est, 1),
            "cap": round(cap, 1), "stopped": stopped}


# ── conflicts piled on one rule ─────────────────────────────
# In one quality check, 214 thioredoxin papers named TXNIP;
# the protocol did not say whether it counts, so each screener called it
# wrong-protein on some calls and included it on others (kappa 0.37 on them,
# 0.90 elsewhere). One clarifying line took them to 0.77. Two screeners that
# disagree over one reason code, again and again, point at a rule to clarify.

HOTSPOT_MIN, HOTSPOT_SHARE = 10, 0.25
TERM_STOP = set("""about above after again against also among analysis and are associated based between both
both but can cell cells clinical could does during effect effects from have human into its may model models more
novel other over patients protein proteins role study such than that the their these this through under using
via was were which while with without""".split())


def disputed_by_code(stage, p):
    """{code: [ids]} for open conflicts where one screener excluded with that
    code and another kept the paper."""
    who = screeners_of(p)
    dec = {s: decisions(stage, s) for s in who}
    out = {}
    for rid, (state, _) in stage_state(stage, p, stage_ids(stage, p)).items():
        if state != "conflict":
            continue
        got = [dec[s].get(rid) or {} for s in who]
        if not any(passes(g) for g in got):
            continue
        for code in {g.get("reason") for g in got if g.get("decision") == "exclude" and g.get("reason")}:
            out.setdefault(code, []).append(rid)
    return out


def title_terms(title):
    words = set()
    for w in re.findall(r"[a-z][a-z0-9-]{3,}", (title or "").lower()):
        words |= {w, *w.split("-")}
    return {w for w in words if len(w) >= 4 and w not in TERM_STOP}


def unclear_rules(stage, p):
    """Reason codes that most conflicts are about, with the title word those
    papers share far more often than the rest (the likely unclear case)."""
    by_code = disputed_by_code(stage, p)
    total = len({i for ids in by_code.values() for i in ids})
    if not total:
        return []
    titles = {r["id"]: r.get("title") or "" for r in read_json(RECORDS, [])}
    every = stage_ids(stage, p)
    base = {}
    for rid in every:
        for w in title_terms(titles.get(rid)):
            base[w] = base.get(w, 0) + 1
    text = {e["code"]: e["text"] for e in p.get("exclude", [])}
    out = []
    for code, ids in sorted(by_code.items(), key=lambda kv: -len(kv[1])):
        if len(ids) < HOTSPOT_MIN or len(ids) < HOTSPOT_SHARE * total:
            continue
        seen = {}
        for rid in ids:
            for w in title_terms(titles.get(rid)):
                seen[w] = seen.get(w, 0) + 1
        term = None
        for w, k in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0])):
            if k >= 0.3 * len(ids) and (k / len(ids)) >= 2 * (base.get(w, 0) / max(1, len(every))):
                term = {"word": w, "inConflicts": k, "inAll": base.get(w, 0)}
                break
        out.append({"code": code, "rule": text.get(code, ""), "conflicts": len(ids), "ofConflicts": total, "term": term})
    return out


def unclear_rule_words(stage, p):
    words = []
    for u in unclear_rules(stage, p):
        line = (f"{u['conflicts']} of {u['ofConflicts']} conflicts are about {u['code']} (\"{u['rule']}\"): one screener used it, "
                f"the other kept the paper.")
        if u["term"]:
            line += f" {u['term']['inConflicts']} of them have \"{u['term']['word']}\" in the title."
        line += (" The rule is probably unclear for these papers. Ask the researcher how to treat them, put the answer in the "
                 f"protocol (`protocol amend FILE --reason TEXT`), then re-screen them: `screen --stage {stage} --again {u['code']}`.")
        words.append(line)
    return words


def excluded_by_code(stage, p, code):
    """Papers no screener kept where one of them excluded with `code` (the
    amended rule may let them in), unless the researcher already decided."""
    who = screeners_of(p)
    dec = {s: decisions(stage, s) for s in who}
    out = []
    for rid, (state, _) in stage_state(stage, p, stage_ids(stage, p)).items():
        if state != "excluded" or rid in resolved(stage):
            continue
        if any((dec[s].get(rid) or {}).get("reason") == code for s in who):
            out.append(rid)
    return out


def screen_again(stage, p, code):
    """Clear both screeners' answers on the papers decided over `code` (the
    conflicts it is disputed in, and the exclusions it was used for), so the
    next run asks again under the amended protocol. Returns the ids. Old
    answers are kept in screening/<stage>/redone.jsonl."""
    ids = set(disputed_by_code(stage, p).get(code, [])) | set(excluded_by_code(stage, p, code))
    if not ids:
        fail(f"No open paper was excluded or disputed over {code}.")
    stale = False
    for s in screeners_of(p):
        for n in all_batches(stage):
            d = read_json(decision_path(stage, n, s), None)
            if d and any(r["id"] in ids and (r.get("protocol") or d.get("protocol")) == p.get("hash") for r in d.get("decisions", [])):
                stale = True
    if stale:
        fail(f"These papers were screened under the current protocol. Clarify the {code} rule first "
             "(`protocol amend FILE --reason TEXT`); re-screening under the same words gives the same split.")
    log = os.path.join(batch_dir(stage), "redone.jsonl")
    for s in screeners_of(p):
        answers = job_answers(stage, s)
        old = []
        for n in all_batches(stage):
            path = decision_path(stage, n, s)
            d = read_json(path, None)
            if not d or not any(r["id"] in ids for r in d.get("decisions", [])):
                continue
            # The batch's other answers go back to the job file, so only the
            # disputed papers are asked again; then the batch is written anew.
            for r in d["decisions"]:
                made_under = r.get("protocol") or d.get("protocol")
                if r["id"] in ids:
                    old.append({**r, "screener": s, "protocol": made_under, "redoneAt": now(), "code": code})
                else:
                    # Keep the answer and the protocol it was made under (stamping
                    # them with the new hash would make a second rule's
                    # `--again` refuse papers never asked again).
                    answers[r["id"]] = {**dict(r), "protocol": made_under}
            os.remove(path)
        for rid in ids:
            answers.pop(rid, None)
        tmp = job_path(stage, s) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for a in answers.values():
                f.write(json.dumps(a, ensure_ascii=False) + "\n")
        os.replace(tmp, job_path(stage, s))
        with open(log, "a", encoding="utf-8") as f:
            for r in old:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return sorted(ids)


def cmd_screen(args):
    """`screen --stage ta|ft [--pilot N] [--minutes 100] [--credits N] [--again CODE]`:
    the stage's screening as one job through Multilo; otherwise say to use the
    worker agents (`work`). `--again CODE` first clears the conflicts disputed
    over CODE (after `protocol amend`), so they are screened again."""
    need_review()
    p = locked_protocol()
    stage = opt(args, "--stage")
    if stage not in STAGES:
        usage("screen --stage ta|ft [--pilot N] [--minutes 100] [--credits N] [--again CODE]")
    again = opt(args, "--again")
    if again and again not in {e["code"] for e in p.get("exclude", [])}:
        fail(f"{again} is not a reason code in the protocol.")
    if not screen_service():
        print(json.dumps({"done": False, "needs": "screeners", "inWords": [
            "Screening runs in the worker agents here (own API keys, or no Multilo sign-in in this shell)."],
            "next": f"{script_cmd()} batches --stage {stage}"}, indent=1))
        return
    import contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        cmd_batches(["--stage", stage] + (["--pilot", opt(args, "--pilot")] if opt(args, "--pilot") else []))
    redone = screen_again(stage, p, again) if again else []
    cap = float(opt(args, "--credits")) if opt(args, "--credits") else None
    res = run_screening(stage, p, float(opt(args, "--minutes", RUN_MINUTES)) * 60, cap)
    out = screen_report(stage, p, res)
    if redone:
        out["inWords"].insert(0, f"{len(redone)} paper(s) excluded or disputed over {again} were screened again under the amended protocol "
                                 "(the old answers are in screening/" + stage + "/redone.jsonl).")
    print(json.dumps(out, indent=1))


def screen_report(stage, p, res):
    st = stage_state(stage, p, stage_ids(stage, p))
    conflicts = sum(1 for v, _ in st.values() if v == "conflict")
    pending = sum(1 for v, _ in st.values() if v == "pending")
    label = "title and abstract" if stage == "ta" else "full text"
    words = [f"Screening on {label}: {res.get('screened', 0)} answers this run, {res.get('credits', 0)} credits "
             f"(estimate {res.get('estimate', 0)}); {pending} papers still to screen, {conflicts} conflicts."]
    if res.get("failed"):
        words.append(f"{res['failed']} answer(s) did not check out after three tries; run it again to retry them.")
    if not pending:
        words += unclear_rule_words(stage, p)
    stop = res.get("stopped") or ""
    if stop == "credits":
        needs, nxt = "researcher", f"{script_cmd()} screen --stage {stage} --credits {round(res['cap'] * 2, 1)}"
        words.append(f"Stopped at the credit cap ({res['cap']}, the estimate + 20%). Ask the researcher before going on.")
    elif stop.startswith("unavailable"):
        needs, nxt = "screeners", f"{script_cmd()} work --stage {stage} --agents"
        words.append(f"Multilo's screening is not available ({stop[13:]}): the worker agents do the rest.")
    elif stop.startswith("stop"):
        needs, nxt = "researcher", f"{script_cmd()} screen --stage {stage}"
        words.append(f"Stopped: {stop[6:]}")
    elif stop == "time" or pending:
        needs, nxt = "nothing", f"{script_cmd()} screen --stage {stage}   (again, in the background)"
    elif conflicts:
        needs, nxt = "researcher", f"{script_cmd()} conflicts --stage {stage}" + (" --xlsx" if conflicts > 4 else "")
    else:
        needs, nxt = "nothing", f"{script_cmd()} {'run' if stage == 'ta' else 'status'}"
    return {"done": not pending and not conflicts, "needs": needs, "inWords": words, "next": nxt, "job": res}


# ── full texts: one automatic pass, then nothing waits ───────────────────────
#
# Downloads run in the chat sit under a 10-minute command limit, publisher
# CAPTCHAs stop them, and every pause needs the researcher to push, so reports
# stay "pending" for days. Here one background
# command tries every free legal copy (Europe PMC's open full text, then the
# Unpaywall/OpenAlex/publisher routes the find-papers skill already uses), and
# what is still missing is then judged on its abstract or recorded as not
# retrieved, as the protocol says. PDFs the researcher finds go in the inbox.

FULLTEXT = os.path.join(ROOT, "fulltext")
INBOX = os.path.join(FULLTEXT, "inbox")
MISSING_SHEET = os.path.join(ROOT, "missing-full-texts.xlsx")
EPMC_REST = "https://www.ebi.ac.uk/europepmc/webservices/rest"
LIT_SCRIPT = os.path.join(os.path.dirname(SELF), "..", "..", "literature", "scripts", "literature.py")
RETRIEVE_WORKERS = 6
RETRIEVE_PER_PAPER = 60      # seconds of trying one paper's copies
RUN_MINUTES = 100            # a background command has 2 h; stop cleanly before it
FULL_TEXT_MISSING = ("abstract", "not-retrieved")
ABSTRACT_ONLY_HEAD = "ABSTRACT ONLY: no full text of this report was found, so it is judged on its title and abstract."


def try_get(url, timeout=25):
    """The body as text, or None. Never fails the command: one paper's
    missing copy must not stop the others."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return read_body(r)
    except Exception:
        return None


def jats_text(xml):
    """Europe PMC's JATS full text as plain text: title, abstract, body
    sections, paragraphs and table rows, in order; the reference list left out."""
    root = ET.fromstring(xml)
    out = []

    def words(el):
        return re.sub(r"\s+", " ", "".join(el.itertext())).strip()

    def walk(el):
        tag = el.tag.split("}")[-1] if isinstance(el.tag, str) else ""
        if tag in ("ref-list", "back"):
            return
        if tag in ("title", "p", "article-title"):
            t = words(el)
            if t:
                out.append(t)
            return
        if tag == "tr":
            row = "\t".join(words(c) for c in el)
            if row.strip():
                out.append(row)
            return
        for c in el:
            walk(c)

    front = root.find(".//front")
    if front is not None:
        t = front.find(".//article-title")
        if t is not None:
            out.append(words(t))
        for a in front.iter("abstract"):
            walk(a)
    body = root.find(".//body")
    if body is not None:
        walk(body)
    return "\n\n".join(out)


def epmc_full_text(rec):
    """(text, PMCID) from Europe PMC's open-access full text, or (None, why)."""
    if rec.get("doi"):
        q = f'DOI:"{rec["doi"]}"'
    elif rec.get("pmid"):
        q = f"EXT_ID:{rec['pmid']} AND SRC:MED"
    else:
        return None, "no DOI or PMID"
    found = try_get(f"{EUROPEPMC}?query={urllib.parse.quote(q)}&resultType=lite&format=json")
    try:
        hit = (json.loads(found).get("resultList", {}).get("result") or [{}])[0] if found else {}
    except ValueError:
        hit = {}
    pmcid = hit.get("pmcid")
    if not pmcid or hit.get("isOpenAccess") != "Y":
        return None, "not open in Europe PMC"
    xml = try_get(f"{EPMC_REST}/{pmcid}/fullTextXML", timeout=40)
    if not xml:
        return None, "Europe PMC full text did not load"
    try:
        text = jats_text(xml)
    except ET.ParseError:
        return None, "Europe PMC full text was unreadable"
    return (text, pmcid) if len(text) > 2000 else (None, "Europe PMC full text was too short")


def literature_module():
    """The literature skill's downloader (public addresses only, every redirect
    checked, article pages followed to their PDF link), loaded once."""
    import importlib.util
    if not os.path.exists(LIT_SCRIPT):
        return None
    spec = importlib.util.spec_from_file_location("multilo_literature", LIT_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.DEADLINE = 10 ** 9   # its 30 s limit is for one chat search; retrieve keeps its own time
    return mod


def retrieve_one(rec, lit):
    """Try one report's free copies. {"file", "source", "tried"}; the file is
    written under fulltext/, never anywhere else."""
    rid, tried = rec["id"], []
    text, how = epmc_full_text(rec)
    if text:
        dest = os.path.join(FULLTEXT, f"{rid}.txt")
        os.makedirs(FULLTEXT, exist_ok=True)
        with open(dest + ".part", "w", encoding="utf-8") as f:
            f.write(f"Full text from Europe PMC ({how}), open access.\n\n{text}\n")
        os.replace(dest + ".part", dest)
        return {"file": dest, "source": f"Europe PMC {how}", "tried": ["Europe PMC"]}
    tried.append(f"Europe PMC: {how}")
    if lit is None:
        return {"file": None, "source": None, "tried": tried + ["the find-papers skill's downloader is missing"]}
    raw = rec.get("doi") or (rec.get("pmid") and f"PMID:{rec['pmid']}") or ""
    if not raw:
        return {"file": None, "source": None, "tried": tried + ["no DOI or PMID to look up"]}
    try:
        urls = lit.open_pdf_urls(raw, {"doi": rec.get("doi") or "", "pdfUrl": ""})
    except Exception as e:
        urls = []
        tried.append(f"open-copy lookup failed ({str(e)[:60] or type(e).__name__})")
    if not urls:
        return {"file": None, "source": None, "tried": tried + ["no open copy known (Unpaywall, OpenAlex, PMC)"]}
    dest = os.path.join(FULLTEXT, f"{rid}.pdf")
    got = lit.fetch_open_pdf(urls, dest, RETRIEVE_PER_PAPER)
    if got["ok"]:
        return {"file": dest, "source": "open copy (Unpaywall, OpenAlex, PMC or the publisher's page)", "tried": tried}
    why = "the site refuses downloads that do not come from a browser" if got["refused"] else "no copy could be downloaded"
    return {"file": None, "source": None, "tried": tried + [why], "browserUrl": got["refused"]}


def needs_full_text(p, rep):
    return [r for r in ft_candidates(p) if not rep.get(r["id"], {}).get("file") and not rep.get(r["id"], {}).get("notRetrieved")]


def supersede_ft(rid):
    """A report's text changed after full-text screening (a PDF replaced its
    abstract): its batch and decisions move to screening/ft/superseded/ so it
    is screened again on the new text. Nothing is deleted."""
    moved = 0
    for n in all_batches("ft"):
        if rid in read_json(batch_path("ft", n), {}).get("ids", []):
            dest = os.path.join(batch_dir("ft"), "superseded", time.strftime("%Y%m%dT%H%M%S"))
            os.makedirs(dest, exist_ok=True)
            for f in [batch_path("ft", n)] + [decision_path("ft", n, s) for s in SCREENERS]:
                if os.path.exists(f):
                    shutil.move(f, os.path.join(dest, os.path.basename(f)))
                    moved += 1
    return moved


def attach_file(data, rid, path, **extra):
    """Attach a file to a report, clearing "not retrieved" and "abstract only".
    Returns True when an earlier full-text screening of it was set aside."""
    entry = data.setdefault(rid, {})
    had = entry.get("file")
    entry.update(file=path, notRetrieved=None, abstractOnly=None, **extra)
    return bool(had and had != path and supersede_ft(rid))


def cmd_retrieve(args, quiet=False, budget_s=None):
    """One pass over every report that has no file: parallel, resumable,
    stops cleanly at its time budget."""
    need_review()
    p = locked_protocol()
    rep = read_json(REPORTS, {})
    retry = "--retry" in args
    todo = [r for r in needs_full_text(p, rep) if retry or not (rep.get(r["id"], {}).get("retrieval") or {}).get("tried")]
    # Reports settled while the search was offline (judged on the abstract, or
    # "no PDF found") are searched now; a copy found replaces the abstract.
    seen = {r["id"] for r in todo}
    todo += [r for r in ft_candidates(p) if r["id"] not in seen and (rep.get(r["id"], {}).get("retrieval") or {}).get("offline")
             and (rep[r["id"]].get("abstractOnly") or rep[r["id"]].get("notRetrieved"))]
    if not todo:
        if not quiet:
            print("Every report has a file, a 'no PDF found' note, or was already tried (`retrieve --retry` tries again).")
        return {"tried": 0, "found": 0, "left": 0, "stopped": False}
    budget = budget_s if budget_s is not None else float(opt(args, "--minutes", RUN_MINUTES)) * 60
    started, lit = time.monotonic(), literature_module()
    from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
    found = tried = 0
    queue, running, stopped = list(todo), {}, False
    with ThreadPoolExecutor(max_workers=RETRIEVE_WORKERS) as pool:
        while queue or running:
            while queue and len(running) < RETRIEVE_WORKERS:
                if time.monotonic() - started > budget:
                    stopped = True
                    queue = []
                    break
                rec = queue.pop(0)
                running[pool.submit(retrieve_one, rec, lit)] = rec
            if not running:
                break
            done, _ = wait(list(running), return_when=FIRST_COMPLETED)
            for fut in done:
                rec = running.pop(fut)
                try:
                    res = fut.result()
                except Exception as e:
                    res = {"file": None, "source": None, "tried": [f"failed ({str(e)[:60] or type(e).__name__})"]}
                data = read_json(REPORTS, {})
                entry = data.setdefault(rec["id"], {})
                entry["retrieval"] = {"tried": now(), "source": res.get("source"), "notes": res.get("tried"),
                                      "browserUrl": res.get("browserUrl")}
                if res.get("file"):
                    attach_file(data, rec["id"], res["file"])
                    found += 1
                write_json(REPORTS, data)
                tried += 1
                if not quiet and (tried % 10 == 0 or tried == len(todo)):
                    print(f"  Full texts: {tried} of {len(todo)} tried, {found} found.", flush=True)
    left = len(todo) - tried
    if not quiet:
        print(f"Tried {tried} report(s): {found} full text(s) found." + (
            f" Stopped at the time limit with {left} still to try: run it again to go on." if stopped else ""))
    return {"tried": tried, "found": found, "left": left, "stopped": stopped}


def full_text_missing_rule(p):
    rule = p.get("fullTextMissing")
    return rule if rule in FULL_TEXT_MISSING else None


def settle_missing(p):
    """After the pass: each report still without a file is judged on its
    abstract (protocol fullTextMissing = "abstract", when it has one) or
    recorded as not retrieved. Nothing stays pending. Returns the counts."""
    rule = full_text_missing_rule(p)
    if not rule:
        return None
    data = read_json(REPORTS, {})
    by_id = {r["id"]: r for r in live_records()}
    on_abstract = not_ret = 0
    for r in needs_full_text(p, data):
        if not (data.get(r["id"], {}).get("retrieval") or {}).get("tried"):
            continue   # not tried yet: the next pass first
        rec = by_id[r["id"]]
        if rule == "abstract" and rec.get("abstract"):
            dest = os.path.join(FULLTEXT, f"{r['id']}-abstract.txt")
            os.makedirs(FULLTEXT, exist_ok=True)
            with open(dest, "w", encoding="utf-8") as f:
                f.write(f"{ABSTRACT_ONLY_HEAD}\n\n{rec['title']}\n\n{rec['abstract']}\n")
            attach_file(data, r["id"], dest)
            data[r["id"]]["abstractOnly"] = True
            on_abstract += 1
        else:
            why = "no free full text found" + ("" if rec.get("abstract") else " and no abstract")
            data.setdefault(r["id"], {}).update(notRetrieved=f"{why} (automatic search {time.strftime('%Y-%m-%d')})", file=None)
            not_ret += 1
    write_json(REPORTS, data)
    return {"onAbstract": on_abstract, "notRetrieved": not_ret}


def pdf_match(path, recs_by_doi, recs):
    """The record a PDF is: a DOI in its first pages, else a long title found
    in them, and only when exactly one record fits."""
    pages = page_texts(path) or []
    head = "\n".join(pages[:3])
    for d in re.findall(r"10\.\d{4,9}/[^\s\"<>]+", head):
        hit = recs_by_doi.get(norm_doi(d.rstrip(".,;)]")))
        if hit:
            return hit
    # Also the text without line numbers and repeated headers: a preprint's
    # numbered lines split its title ("denitrifica-\n2\ntion"), and its PDF often
    # has no DOI.
    flats = (squash(head), squash(text_for_check(pages[:3])))
    fits = [r for r in recs if len(squash(r["title"])) >= 25 and any(squash(r["title"]) in f for f in flats)]
    if not fits:
        # A title as typeset can differ in a word or two from the database's
        # (italics, a subtitle): its first 60 letters are enough when only one record fits.
        fits = [r for r in recs if len(squash(r["title"])) >= 60 and any(squash(r["title"])[:60] in f for f in flats)]
    return fits[0] if len(fits) == 1 else None


def cmd_attach_folder(args, quiet=False):
    """PDFs the researcher found, dropped in a folder (the inbox by default):
    each is matched to its record, moved to fulltext/RID.pdf and attached."""
    need_review()
    folder = (positional(args, set()) or [INBOX])[0]
    os.makedirs(INBOX, exist_ok=True)
    files = sorted(glob.glob(os.path.join(folder, "*.pdf")) + glob.glob(os.path.join(folder, "*.PDF")))
    recs = live_records()
    by_doi = {r["doi"]: r for r in recs if r.get("doi")}
    data, matched, unmatched, rescreen = read_json(REPORTS, {}), [], [], 0
    for f in files:
        rec = pdf_match(f, by_doi, recs)
        if not rec:
            unmatched.append(os.path.basename(f))
            continue
        dest = os.path.join(FULLTEXT, f"{rec['id']}.pdf")
        os.makedirs(FULLTEXT, exist_ok=True)
        if os.path.abspath(f) != os.path.abspath(dest):
            shutil.move(f, dest)
        rescreen += attach_file(data, rec["id"], dest, retrieval={"tried": now(), "source": "added by the researcher"})
        matched.append(rec["id"])
    write_json(REPORTS, data)
    if not quiet:
        print(f"{len(matched)} PDF(s) attached" + (f": {', '.join(matched)}" if matched else "") + "."
              + (f" {rescreen} of them replace an abstract and will be screened again." if rescreen else "")
              + (f" Not matched to a paper (left in the folder): {', '.join(unmatched)}. Rename one to its record id "
                 "(R00123.pdf) or attach it with `attach ID PATH`." if unmatched else ""))
    return {"matched": matched, "unmatched": unmatched, "rescreen": rescreen}



def cmd_config(args):
    """Settings that shape the review's method but not its question:
    `--full-text-missing abstract|not-retrieved`. On a locked protocol the
    change is logged as a deviation, as any method change after the lock is."""
    need_review()
    p = protocol()
    if not p:
        fail("No protocol yet: `protocol set FILE` first.")
    rule = opt(args, "--full-text-missing")
    if rule not in FULL_TEXT_MISSING:
        usage("config --full-text-missing abstract|not-retrieved")
    if p.get("fullTextMissing") == rule:
        print(f"Already set: fullTextMissing = {rule}.")
        return
    old = p.get("fullTextMissing")
    p["fullTextMissing"] = rule
    if p.get("lockedAt"):
        p["deviations"] = list(p.get("deviations") or []) + [
            {"at": now(), "reason": f"Reports with no free full text: {rule} (was {old or 'not set'})",
             "fromHash": p.get("hash"), "toHash": p.get("hash")}]
    write_json(PROTOCOL, p)
    print(f"fullTextMissing = {rule}." + (" Logged as a deviation from the locked protocol." if p.get("lockedAt") else ""))



def cmd_run(args):
    """Every step that needs no person, in order, as ONE background command:
    PDFs from the inbox, the retrieval pass, the protocol's rule
    for what is still missing, the missing-papers sheet, then the full-text
    batches. It ends by saying what needs the researcher or the screeners;
    run it again after that (it picks up where it stopped)."""
    need_review()
    p = locked_protocol()
    budget = float(opt(args, "--minutes", RUN_MINUTES)) * 60
    started = time.monotonic()
    ta = stage_state("ta", p, [r["id"] for r in ta_records(p)])
    ta_open = [k for k, (st, _) in ta.items() if st in ("pending", "conflict")]
    if any(ta[k][0] == "pending" for k in ta_open) and screen_service():
        # Title and abstract screening as one job (step E), then go on.
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_batches(["--stage", "ta"])
        res = run_screening("ta", p, budget - (time.monotonic() - started))
        if not res.get("done") or res.get("stopped"):
            rep_ = screen_report("ta", p, res)
            if not (res.get("stopped") or "").startswith("unavailable"):
                print(json.dumps(rep_, indent=1))
                return
        ta = stage_state("ta", p, [r["id"] for r in ta_records(p)])
        ta_open = [k for k, (st, _) in ta.items() if st in ("pending", "conflict")]
    if ta_open:
        n_conf = sum(1 for k in ta_open if ta[k][0] == "conflict")
        print(json.dumps({"done": False, "needs": "screeners" if n_conf < len(ta_open) else "researcher",
                          "inWords": [f"Title and abstract screening is not finished: {len(ta_open) - n_conf} papers still to screen, "
                                      f"{n_conf} conflicts to resolve."],
                          "next": f"{script_cmd()} work --stage ta" if n_conf < len(ta_open) else f"{script_cmd()} conflicts --stage ta"}, indent=1))
        return
    if not full_text_missing_rule(p):
        print(json.dumps({"done": False, "needs": "researcher",
                          "ask": "Some reports may have no free full text. Should those be judged on their title and abstract "
                                 "(marked as abstract-only in the diagram and the report), or recorded as not retrieved?",
                          "then": f"{script_cmd()} config --full-text-missing abstract   (or not-retrieved), then run this again"}, indent=1))
        return
    inbox = cmd_attach_folder([], quiet=True)
    if "--offline" in args:
        # No online search (no network, or the researcher asked; the chat's
        # web-access setting does NOT stop it):
        # each report is marked "not searched online" so the rule
        # below still settles it and the review can finish; the next run with
        # web access searches these and a copy found replaces the abstract.
        data = read_json(REPORTS, {})
        for r in needs_full_text(p, data):
            if not (data.get(r["id"], {}).get("retrieval") or {}).get("tried"):
                data.setdefault(r["id"], {})["retrieval"] = {"tried": now(), "offline": True, "source": None,
                                                             "notes": ["not searched online (run --offline)"]}
        write_json(REPORTS, data)
        got = {"tried": 0, "found": 0, "left": 0, "stopped": False, "offline": True}
    else:
        got = cmd_retrieve([], quiet=False, budget_s=budget - (time.monotonic() - started))
    if got["stopped"]:
        write_missing_sheet(p)
        print(json.dumps({"done": False, "needs": "nothing",
                          "inWords": [f"Full texts: {got['found']} found this run; {got['left']} papers still to try."],
                          "next": f"{script_cmd()} run   (again, in the background: it goes on from here)"}, indent=1))
        return
    settled = settle_missing(p) or {}
    missing = write_missing_sheet(p)
    # The worker list is long (two prompts per paper); `next` names `work`, which prints it.
    import contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        cmd_batches(["--stage", "ft"])
    p = locked_protocol()
    ft_job = None
    if screen_service() and time.monotonic() - started < budget:
        # Full-text screening as one job (step E).
        ft_job = run_screening("ft", p, budget - (time.monotonic() - started))
    ft = stage_state("ft", p, [r["id"] for r in assessable(p)])
    pending = sum(1 for st, _ in ft.values() if st == "pending")
    conflicts = sum(1 for st, _ in ft.values() if st == "conflict")
    words = [f"This run: {len(inbox['matched'])} PDF(s) from the inbox, {got['found']} full text(s) found online, "
             f"{settled.get('onAbstract', 0)} paper(s) to be judged on the abstract, {settled.get('notRetrieved', 0)} with no PDF found."]
    if got.get("offline"):
        words.append("Free full texts were not searched online (--offline). The next `run` searches them; "
                     "a copy found replaces the abstract and that paper is screened again.")
    if inbox["unmatched"]:
        words.append(f"PDFs in the inbox that matched no paper: {', '.join(inbox['unmatched'])}.")
    if missing:
        words.append(f"{missing} paper(s) without a full text are listed in {MISSING_SHEET}: any PDF put in {INBOX} is added on the next run.")
    if ft_job and not (ft_job.get("stopped") or "").startswith("unavailable"):
        words += screen_report("ft", p, ft_job)["inWords"]
    if pending and ft_job and ft_job.get("stopped") == "credits":
        nxt, needs = f"{script_cmd()} screen --stage ft --credits {round(ft_job['cap'] * 2, 1)}", "researcher"
    elif pending and ft_job and not (ft_job.get("stopped") or "").startswith("unavailable"):
        nxt, needs = f"{script_cmd()} run   (again, in the background)", "nothing"
    elif pending:
        nxt, needs = ((f"{script_cmd()} run   (again, in the background)", "nothing") if screen_service()
                      else (f"{script_cmd()} work --stage ft --agents", "screeners"))
    elif conflicts:
        nxt, needs = f"{script_cmd()} conflicts --stage ft" + (" --xlsx" if conflicts > 4 else ""), "researcher"
    else:
        nxt, needs = f"{script_cmd()} status", "nothing"
    synth = os.path.join(os.path.dirname(SELF), "synthesis.py")
    print(json.dumps({"done": not pending and not conflicts, "needs": needs, "inWords": words,
                      "fullTextScreening": {"toScreen": pending, "conflicts": conflicts}, "next": nxt,
                      "draftReport": f"{script_cmd(synth)} final   (the review as it stands, any time: report.md, report.docx, review.xlsx)"},
                     indent=1))


# ── sheets: plain .xlsx with the standard library ───────────────────────────

XLSX_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def xlsx_col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx(path, sheets):
    """sheets = [(name, rows)], first row the header. A value ("link", url,
    label) is a clickable link. Header bold and frozen. Temp file + rename."""
    import zipfile
    from xml.sax.saxutils import escape, quoteattr

    def txt(v):
        return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", str(v)))[:32000]

    def cell(ref, v, bold):
        st = ' s="1"' if bold else ""
        if v is None or v == "":
            return ""
        if isinstance(v, tuple) and v and v[0] == "link":
            url, label = str(v[1]).replace('"', "%22"), str(v[2] if len(v) > 2 else v[1]).replace('"', "'")
            formula = 'HYPERLINK("' + url + '","' + label + '")'
            return f'<c r="{ref}" t="str"{st}><f>{txt(formula)}</f><v>{txt(label)}</v></c>'
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return f'<c r="{ref}"{st}><v>{v}</v></c>'
        return f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{txt(v)}</t></is></c>'

    def sheet_xml(rows):
        body = []
        for ri, row in enumerate(rows):
            cells = "".join(cell(f"{xlsx_col(ci)}{ri + 1}", v, ri == 0) for ci, v in enumerate(row))
            body.append(f'<row r="{ri + 1}">{cells}</row>')
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{XLSX_NS}">'
                '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                f'</sheetView></sheetViews><sheetData>{"".join(body)}</sheetData></worksheet>')

    names = [re.sub(r"[\[\]:*?/\\]", " ", n)[:31] for n, _ in sheets]
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(len(sheets)))
        + "</Types>",
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="{XLSX_NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
        + "".join(f'<sheet name={quoteattr(n)} sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, n in enumerate(names)) + "</sheets></workbook>",
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>' for i in range(len(sheets)))
        + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="{XLSX_NS}"><fonts count="2"><font/><font><b/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>',
    }
    for i, (_, rows) in enumerate(sheets):
        files[f"xl/worksheets/sheet{i + 1}.xml"] = sheet_xml(rows)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".xlsx.tmp")
    os.close(fd)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    os.replace(tmp, path)


def read_xlsx(path):
    """The first sheet's rows as lists of strings (after Excel or another app
    saved it: shared strings, inline strings, numbers and formulas' values)."""
    import zipfile
    ns = {"m": XLSX_NS}
    rel_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{XLSX_NS}}}t")))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        first = wb.find("m:sheets/m:sheet", ns)
        target = "worksheets/sheet1.xml"
        if first is not None and "xl/_rels/workbook.xml.rels" in z.namelist():
            for rel in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")):
                if rel.get("Id") == first.get(rel_ns):
                    target = rel.get("Target").lstrip("/").replace("xl/", "", 1)
        sheet = ET.fromstring(z.read("xl/" + target))
    rows = []
    for row in sheet.iter(f"{{{XLSX_NS}}}row"):
        vals = {}
        for c in row.findall("m:c", ns):
            col = re.match(r"[A-Z]+", c.get("r") or "A").group(0)
            idx = 0
            for ch in col:
                idx = idx * 26 + (ord(ch) - 64)
            kind, v = c.get("t"), c.find("m:v", ns)
            if kind == "s" and v is not None:
                val = shared[int(v.text)]
            elif kind == "inlineStr":
                val = "".join(t.text or "" for t in c.iter(f"{{{XLSX_NS}}}t"))
            else:
                val = v.text if v is not None else ""
            vals[idx - 1] = (val or "").strip()
        rows.append([vals.get(i, "") for i in range(max(vals) + 1)] if vals else [])
    return rows


def doi_link(rec):
    if rec.get("doi"):
        return ("link", f"https://doi.org/{rec['doi']}", rec["doi"])
    if rec.get("pmid"):
        return ("link", f"https://pubmed.ncbi.nlm.nih.gov/{rec['pmid']}/", f"PMID {rec['pmid']}")
    return ""


def missing_rows(p):
    """Header + one row per report judged on its abstract, marked 'no PDF
    found', or still without a file (the missing sheet, and review.xlsx)."""
    data, by_id = read_json(REPORTS, {}), {r["id"]: r for r in live_records()}
    rows = [["Record", "Title", "First author", "Year", "Journal", "Link", "Now", "What was tried"]]
    for r in ft_candidates(p):
        e = data.get(r["id"], {})
        if e.get("file") and not e.get("abstractOnly"):
            continue
        now_is = ("judged on its abstract" if e.get("abstractOnly") else
                  "no PDF found" if e.get("notRetrieved") else "no PDF yet")
        rec = by_id.get(r["id"], r)
        rows.append([r["id"], rec.get("title"), (rec.get("authors") or [""])[0], rec.get("year") or "", rec.get("journal") or "",
                     doi_link(rec), now_is, "; ".join((e.get("retrieval") or {}).get("notes") or [])])
    return rows


def write_missing_sheet(p):
    """missing-full-texts.xlsx: every report judged on its abstract, marked
    'no PDF found', or still without a file, with its link and what was tried.
    The researcher downloads what they can into fulltext/inbox/."""
    rows = missing_rows(p)
    how = [["How to add PDFs"],
           [f"Download any paper you can, then put the PDF in {os.path.join(FULLTEXT, 'inbox')} in the project folder (any file name)."],
           ["The next `review.py run` (or `attach-folder`) finds which paper each PDF is, by its DOI or title, and attaches it."],
           ["A PDF for a paper judged on its abstract replaces the abstract, and that paper is screened again on the full text."],
           ["Only download from places you are allowed to: your library, the author, or an open copy."]]
    write_xlsx(MISSING_SHEET, [("Missing full texts", rows), ("How to add PDFs", how)])
    return len(rows) - 1


# ── counts: the only source of the diagram ─

def flow():
    p = locked_protocol()
    all_recs, searches, rep = read_json(RECORDS, []), read_json(SEARCHES, []), read_json(REPORTS, {})
    live = [r for r in all_recs if not r.get("duplicateOf")]
    main_all = [r for r in all_recs if r["kind"] != "other"]
    by_limits = [r for r in live if r["kind"] != "other" and not in_limits(r, p)]
    main_live = [r for r in live if r["kind"] != "other" and in_limits(r, p)]
    other_live = [r for r in live if r["kind"] == "other"]
    ta_ids = [r["id"] for r in main_live if r["abstract"]]
    ta = stage_state("ta", p, ta_ids)
    box, reasons, problems = {}, {}, []

    box["databases"] = [r["id"] for r in main_all if r["kind"] == "database"]
    box["registers"] = [r["id"] for r in main_all if r["kind"] == "register"]
    box["duplicates"] = [r["id"] for r in main_all if r.get("duplicateOf")]
    box["automation"] = [r["id"] for r in by_limits]
    box["screened"] = [r["id"] for r in main_live]
    box["records_excluded"] = [k for k, (s, _) in ta.items() if s == "excluded"]
    no_abstract = [r["id"] for r in main_live if not r["abstract"]]
    box["sought"] = [k for k, (s, _) in ta.items() if s == "pass"] + no_abstract
    pending_ta = [k for k, (s, _) in ta.items() if s == "pending"]
    conflict_ta = [k for k, (s, _) in ta.items() if s == "conflict"]

    def column(ids):
        not_ret = [k for k in ids if rep.get(k, {}).get("notRetrieved")]
        unresolved = [k for k in ids if not rep.get(k, {}).get("notRetrieved") and not rep.get(k, {}).get("file")]
        assessed = [k for k in ids if rep.get(k, {}).get("file")]
        return not_ret, unresolved, assessed

    not_ret, wait_ret, assessed = column(box["sought"])
    box["not_retrieved"], box["assessed"] = not_ret, assessed
    box["other_identified"] = [r["id"] for r in other_live]
    o_not, o_wait, o_assessed = column(box["other_identified"])
    box["other_not_retrieved"], box["other_assessed"] = o_not, o_assessed

    ft = stage_state("ft", p, assessed + o_assessed)
    included, excl_main, excl_other = [], [], []
    other_set = set(box["other_identified"])
    for k, (s, why) in ft.items():
        if s == "pass":
            included.append(k)
        elif s == "excluded":
            (excl_other if k in other_set else excl_main).append(k)
            reasons[why or "unspecified"] = reasons.get(why or "unspecified", 0) + 1
    box["reports_excluded"], box["other_excluded"], box["reports_included"] = excl_main, excl_other, included
    box["studies_included"] = sorted({rep.get(k, {}).get("studyOf") or k for k in included})
    pending_ft = [k for k, (s, _) in ft.items() if s == "pending"]
    conflict_ft = [k for k, (s, _) in ft.items() if s == "conflict"]

    n = lambda k: len(box[k])
    if n("databases") + n("registers") != n("duplicates") + n("automation") + n("screened"):
        problems.append("identified does not equal duplicates plus removed by limits plus screened")
    if not (pending_ta or conflict_ta) and n("screened") != n("records_excluded") + n("sought"):
        problems.append("screened does not equal excluded plus sought")
    if not wait_ret and n("sought") != n("not_retrieved") + n("assessed"):
        problems.append("sought does not equal not retrieved plus assessed")
    if not (pending_ft or conflict_ft) and n("assessed") + n("other_assessed") != n("reports_excluded") + n("other_excluded") + n("reports_included"):
        problems.append("assessed does not equal excluded plus included")

    open_items = []
    # Plain words: the chat repeats these to the researcher. "reports with no
    # file and not marked not-retrieved" came out as "318 still without a
    # retrieval decision" and the researcher could not tell what it meant.
    for label, items in (("papers still to screen on title and abstract", pending_ta),
                         ("title/abstract conflicts to resolve (the two screeners disagree; the researcher decides)", conflict_ta),
                         ("papers with no PDF yet (none are excluded; each needs a PDF or a 'no PDF found' note)", wait_ret + o_wait),
                         ("papers with a PDF still to screen", pending_ft),
                         ("full-text conflicts to resolve (the two screeners disagree or a quote was not found; the researcher decides)", conflict_ft)):
        if items:
            open_items.append(f"{len(items)} {label}")
    # Fewer than reported is a gap; more is a live index growing while paged.
    partial = [s for s in searches if s.get("reported") is not None and s["imported"] < s["reported"]]
    abstract_only = [k for k in assessed + o_assessed if rep.get(k, {}).get("abstractOnly")]
    limit_reasons = {}
    for r in by_limits:
        why = limit_reason(r, p).split(":")[0].split(",")[0]
        why = "year" if why.startswith("published") else why
        limit_reasons[why] = limit_reasons.get(why, 0) + 1
    return {"box": box, "reasons": reasons, "problems": problems, "open": open_items, "partial": partial, "noAbstract": no_abstract,
            "automation": len(by_limits), "limitReasons": limit_reasons,
            "abstractOnly": abstract_only,
            "protocol": p, "searches": searches,
            "kappa": {st: cohen_kappa(decisions(st, "A"), decisions(st, "B")) for st in STAGES} if int(p.get("screeners", 2)) == 2 else None}


def cmd_status(args):
    need_review()
    p = protocol()
    if not p or not p.get("lockedAt"):
        print("Next: agree the protocol with the researcher, `protocol set`, then `protocol lock`.")
        return
    f = flow()
    n = {k: len(v) for k, v in f["box"].items()}
    no_pdf_yet = max(0, n["sought"] - n["not_retrieved"] - n["assessed"])
    in_words = [
        f"{n['screened']} papers after removing {n['duplicates']} duplicates"
        + (f" and {n['automation']} outside the protocol's limits (year, language or publication type)" if n.get("automation") else "")
        + f"; {n['records_excluded']} excluded on title and abstract; "
        f"{n['sought']} go on to full text.",
        f"Full texts: {n['assessed'] - len([k for k in f.get('abstractOnly', []) if k in set(f['box']['assessed'])])} have a full text, "
        f"{len([k for k in f.get('abstractOnly', []) if k in set(f['box']['assessed'])])} are judged on the abstract (no full text found), "
        f"{n['not_retrieved']} marked 'no PDF found', {no_pdf_yet} with no PDF yet (none of these are excluded).",
        f"Included so far: {n['reports_included']} papers ({n['studies_included']} studies).",
    ]
    print(json.dumps({"inWords": in_words, "counts": n, "reasons": f["reasons"], "open": f["open"], "problems": f["problems"],
                      "incompleteSearches": [s["id"] for s in f["partial"]], "kappa": f["kappa"], "deviations": len(p.get("deviations") or [])}, indent=1))


def cmd_estimate(args):
    """Credits measured with a mid-priced model on one small Cochrane review."""
    need_review()
    p = protocol() or {}
    records = len([r for r in live_records() if r["kind"] != "other" and r["abstract"] and in_limits(r, p)])
    who = int(p.get("screeners", 2))
    full = max(1, round(records * FULL_TEXT_SHARE)) if records else 0
    included = max(1, round(full * INCLUDED_SHARE)) if full else 0
    share = who / 2
    ta, ft, syn = records * CREDITS_PER_RECORD * share, full * CREDITS_PER_FULL_TEXT * share, included * CREDITS_PER_INCLUDED * share
    print(json.dumps({"isEstimate": True, "basis": "measured on one small review with a mid-priced model; a costlier model costs more", "recordsToScreen": records, "screeners": who,
                      "assumes": f"about {full} full texts (a tenth of records) and {included} included studies (a quarter of those); the real numbers are known as the review goes",
                      "credits": {"titleAbstract": round(ta), "fullText": round(ft), "extractionAndRiskOfBias": round(syn), "total": round(ta + ft + syn)}}, indent=1))


# ── the diagram ───────────────────────────

BOX_W, GAP_X, BOX_X0 = 300, 40, 90


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def layout(f):
    box, n = f["box"], lambda k: len(f["box"][k])
    per = {}
    for s in f["searches"]:
        if s["kind"] != "other":
            per[(s["kind"], s["source"])] = per.get((s["kind"], s["source"]), 0) + s["imported"]
    id_lines = ["Records identified from:", f"Databases (n = {n('databases')})"]
    id_lines += [f"   {src} (n = {c})" for (k, src), c in sorted(per.items()) if k == "database"]
    id_lines += [f"Registers (n = {n('registers')})"]
    id_lines += [f"   {src} (n = {c})" for (k, src), c in sorted(per.items()) if k == "register"]
    reason_text = {e["code"]: e["text"] for e in f["protocol"]["exclude"]}
    ex_lines = ["Reports excluded:"] + [f"{reason_text.get(c, c)} (n = {v})" for c, v in sorted(f["reasons"].items(), key=lambda kv: -kv[1])] if f["reasons"] else ["Reports excluded (n = 0)"]
    x1, x2 = BOX_X0, BOX_X0 + BOX_W + GAP_X
    rows = [
        ("databases", x1, id_lines),
        ("duplicates", x2, ["Records removed before screening:", f"Duplicate records removed (n = {n('duplicates')})",
                            f"Marked ineligible by automation tools (n = {f.get('automation', 0)})", f"Removed for other reasons (n = {f.get('other_removed', 0)})"]),
        ("screened", x1, [f"Records screened (n = {n('screened')})"]),
        ("records_excluded", x2, [f"Records excluded (n = {n('records_excluded')})"]),
        ("sought", x1, [f"Reports sought for retrieval (n = {n('sought')})"]),
        ("not_retrieved", x2, [f"Reports not retrieved (n = {n('not_retrieved')})"]),
        ("assessed", x1, [f"Reports assessed for eligibility (n = {n('assessed')})"]
         + ([f"   of which on title and abstract only, no full text (n = {len([k for k in f.get('abstractOnly', []) if k in set(box['assessed'])])})"]
            if f.get("abstractOnly") else [])),
        ("reports_excluded", x2, ex_lines),
    ]
    has_other = bool(box["other_identified"])
    x3 = x2 + BOX_W + GAP_X
    other = [("other_identified", ["Records identified from other methods", f"(citation searching, websites) (n = {n('other_identified')})"]),
             ("other_sought", [f"Reports sought for retrieval (n = {len(box.get('other_sought', box['other_identified']))})"]),
             ("other_not_retrieved", [f"Reports not retrieved (n = {n('other_not_retrieved')})"]),
             ("other_assessed", [f"Reports assessed for eligibility (n = {n('other_assessed')})"]),
             ("other_excluded", [f"Reports excluded (n = {n('other_excluded')})"])] if has_other else []
    included = ("studies_included", x1, [f"Studies included in review (n = {n('studies_included')})",
                                         f"Reports of included studies (n = {n('reports_included')})"])
    rows = [(k, x, fit(lines)) for k, x, lines in rows]
    other = [(k, fit(lines)) for k, lines in other]
    included = (included[0], included[1], fit(included[2]))
    return rows, other, included, x3


BOX_CHARS = 44   # what fits on one line of a box at 13 px


def fit(lines):
    """Wrap each line to the box, so no text runs over its border."""
    import textwrap
    out = []
    for t in lines:
        lead = t[:len(t) - len(t.lstrip())]
        if len(t) <= BOX_CHARS:
            out.append(t)
            continue
        keep = t.replace("(n = ", "(n\u00a0=\u00a0")   # a count never splits from its label's bracket
        out += [w.replace("\u00a0", " ") for w in textwrap.wrap(keep, BOX_CHARS, subsequent_indent=lead + "   ", break_on_hyphens=False)]
    return out


def box_height(lines):
    return 22 + 18 * len(lines)


def prisma_svg(f, draft):
    rows, other, included, x3 = layout(f)
    y, parts, tops = 70, [], {}
    width = (x3 + BOX_W + 30) if other else (BOX_X0 + 2 * BOX_W + GAP_X + 30)

    def rect(key, x, top, lines):
        h = box_height(lines)
        ids = len(f["box"].get(key, []))
        parts.append(f'<g id="{key}"><title>{esc(key)}: {ids} record(s). review.py trace {esc(key)} lists them.</title>'
                     f'<rect x="{x}" y="{top}" width="{BOX_W}" height="{h}" fill="#fff" stroke="#000" stroke-width="1.2"/>')
        for i, t in enumerate(lines):
            parts.append(f'<text x="{x + 10}" y="{top + 24 + 18 * i}" font-size="13" xml:space="preserve">{esc(t)}</text>')
        parts.append("</g>")
        return h

    def arrow(x1, y1, x2, y2):
        parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#000" stroke-width="1.2" marker-end="url(#a)"/>')

    bands, left_prev = [], None
    for i in range(0, len(rows), 2):
        lk, lx, ll = rows[i]
        rk, rx, rl = rows[i + 1]
        h = max(box_height(ll), box_height(rl))
        hl = rect(lk, lx, y, ll)
        hr = rect(rk, rx, y, rl)
        arrow(lx + BOX_W, y + min(hl, hr) // 2, rx - 2, y + min(hl, hr) // 2)
        if left_prev:
            arrow(lx + BOX_W // 2, left_prev, lx + BOX_W // 2, y - 2)
        left_prev = y + hl
        tops[lk] = (y, hl)
        bands.append((y, h))
        y += h + 34
    ik, ix, il = included
    column_end = None
    if other:
        oy = 70
        prev = None
        order = [o for o in other]
        ident = order[0]
        hr = rect(ident[0], x3, oy, ident[1])
        prev = oy + hr
        row_y = [b[0] for b in bands]
        s = order[1]
        hs = rect(s[0], x3, row_y[2], s[1])
        arrow(x3 + BOX_W // 2, prev, x3 + BOX_W // 2, row_y[2] - 2)
        hn = rect(order[2][0], x3, row_y[2] + hs + 16, order[2][1])
        arrow(x3 + BOX_W // 2, row_y[2] + hs, x3 + BOX_W // 2, row_y[2] + hs + 14)
        a_y = max(row_y[3], row_y[2] + hs + hn + 32)
        ha = rect(order[3][0], x3, a_y, order[3][1])
        arrow(x3 + BOX_W // 2, row_y[2] + hs + 16 + hn, x3 + BOX_W // 2, a_y - 2)
        he = rect(order[4][0], x3, a_y + ha + 16, order[4][1])
        arrow(x3 + BOX_W // 2, a_y + ha, x3 + BOX_W // 2, a_y + ha + 14)
        column_end = a_y + ha + 16 + he
        y = max(y, column_end + 20)
    hi = rect(ik, ix, y, il)
    arrow(ix + BOX_W // 2, left_prev, ix + BOX_W // 2, y - 2)
    if column_end is not None:
        # An elbow, so the line never crosses a box on its way to the included box.
        mid = x3 + BOX_W // 2
        parts.append(f'<line x1="{mid}" y1="{column_end}" x2="{mid}" y2="{y + hi // 2}" stroke="#000" stroke-width="1.2"/>')
        arrow(mid, y + hi // 2, ix + BOX_W + 2, y + hi // 2)
    bottom = y + hi + 24
    # The stage bands down the left side, as the PRISMA 2020 template has them.
    stage_rows = [("Identification", bands[0][0], bands[0][1]), ("Screening", bands[1][0], bands[3][0] + bands[3][1] - bands[1][0]),
                  ("Included", y, hi)]
    for label, top, h in stage_rows:
        cx = 45
        cy = top + h / 2
        parts.append(f'<rect x="30" y="{top}" width="30" height="{h}" fill="#e8eef7" stroke="#000" stroke-width="1"/>'
                     f'<text transform="translate({cx + 4},{cy}) rotate(-90)" text-anchor="middle" font-size="13" font-weight="bold">{label}</text>')
    head_w = BOX_W * 2 + GAP_X
    parts.insert(0, f'<rect x="{BOX_X0}" y="20" width="{head_w}" height="30" fill="#e8eef7" stroke="#000" stroke-width="1"/>'
                    f'<text x="{BOX_X0 + head_w / 2}" y="40" text-anchor="middle" font-size="13" font-weight="bold">Identification of studies via databases and registers</text>')
    if other:
        parts.insert(0, f'<rect x="{x3}" y="20" width="{BOX_W}" height="30" fill="#e8eef7" stroke="#000" stroke-width="1"/>'
                        f'<text x="{x3 + BOX_W / 2}" y="40" text-anchor="middle" font-size="13" font-weight="bold">Identification via other methods</text>')
    if draft:
        parts.append(f'<text x="{width - 20}" y="{bottom - 4}" text-anchor="end" font-size="13" font-weight="bold" fill="#b00020">DRAFT: review not finished</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {bottom}" width="{width}" height="{bottom}" font-family="Arial, Helvetica, sans-serif">'
            '<defs><marker id="a" markerWidth="9" markerHeight="7" refX="8" refY="3.5" orient="auto"><polygon points="0 0, 9 3.5, 0 7"/></marker></defs>'
            f'<rect width="{width}" height="{bottom}" fill="#fff"/>' + "".join(parts) + "</svg>")


def counts_flow(path):
    """A flow() stand-in from typed counts, for drawing a published review's numbers."""
    try:
        with open(path, encoding="utf-8") as fh:
            c = json.load(fh)
    except (OSError, ValueError) as e:
        fail(f"Could not read {path}: {e}")
    num = lambda v: sum(v.values()) if isinstance(v, dict) else int(v or 0)
    searches = []
    for kind, key in (("database", "databases"), ("register", "registers")):
        if isinstance(c.get(key), dict):
            searches += [{"kind": kind, "source": src, "imported": int(v)} for src, v in c[key].items()]
    reasons = {str(k): int(v) for k, v in (c.get("reports_excluded") or {}).items()} if isinstance(c.get("reports_excluded"), dict) else {}
    o = c.get("other") or {}
    counts = {"databases": num(c.get("databases")), "registers": num(c.get("registers")), "duplicates": num(c.get("duplicates")),
              "screened": num(c.get("screened")), "records_excluded": num(c.get("records_excluded")), "sought": num(c.get("sought")),
              "not_retrieved": num(c.get("not_retrieved")), "assessed": num(c.get("assessed")), "reports_excluded": num(c.get("reports_excluded")),
              "studies_included": num(c.get("studies_included")), "reports_included": num(c.get("reports_included", c.get("studies_included"))),
              "other_identified": num(o.get("identified")), "other_sought": num(o.get("sought", o.get("identified"))),
              "other_not_retrieved": num(o.get("not_retrieved")), "other_assessed": num(o.get("assessed")), "other_excluded": num(o.get("excluded"))}
    automation, other_removed = num(c.get("automation")), num(c.get("other_removed"))
    checks = []
    def same(label, got, want):
        if got != want:
            checks.append(f"{label} is {got}, but the boxes above give {want}")
    same("Records screened", counts["screened"], counts["databases"] + counts["registers"] - counts["duplicates"] - automation - other_removed)
    same("Reports sought", counts["sought"], counts["screened"] - counts["records_excluded"])
    same("Reports assessed", counts["assessed"], counts["sought"] - counts["not_retrieved"])
    if not o:
        same("Reports of included studies", counts["reports_included"], counts["assessed"] - counts["reports_excluded"])
    return {"box": {k: [None] * v for k, v in counts.items()}, "searches": searches, "protocol": {"exclude": []}, "reasons": reasons,
            "automation": automation, "other_removed": other_removed}, checks


def cmd_prisma(args):
    if opt(args, "--counts"):
        f, checks = counts_flow(opt(args, "--counts"))
        out = opt(args, "--out", "prisma-2020.svg")
        if not out.lower().endswith(".svg"):
            fail("--out takes a .svg path; the PNG is written beside it.")
        png = write_figure(out, prisma_svg(f, False))
        print(f"Wrote {out}" + (f" and {png}" if png else ""))
        for t in checks:
            print(f"Check: {t}. Draw what the source says, and say so in the caption if its numbers do not add up.")
        return
    need_review()
    f = flow()
    draft, accept = "--draft" in args, "--accept-partial" in args
    if f["problems"]:
        fail("Diagram refused, the record does not add up: " + "; ".join(f["problems"]) + ".")
    if f["open"] and not draft:
        fail("Diagram refused, the review is not finished: " + "; ".join(f["open"]) + ". Use --draft for a marked draft.")
    if f["partial"] and not (accept or draft):
        fail("Diagram refused, these searches were not imported in full: "
             + "; ".join(f"{s['id']} {s['source']} ({s['imported']} of {s['reported']})" for s in f["partial"])
             + ". Import the rest, or pass --accept-partial and report the shortfall in Methods.")
    svg = os.path.join(ROOT, "prisma-2020.svg")
    write_figure(svg, prisma_svg(f, draft or bool(f["open"])))
    write_json(os.path.join(ROOT, "prisma-counts.json"), {"generatedAt": now(), "draft": bool(draft and f["open"]), "counts": {k: len(v) for k, v in f["box"].items()},
                                                          "reasons": f["reasons"], "kappa": f["kappa"]})
    print(f"Wrote {svg}" + (" (DRAFT)" if draft and f["open"] else ""))


def cmd_trace(args):
    need_review()
    f = flow()
    if not args or args[0] not in f["box"]:
        usage("trace BOX, one of: " + ", ".join(sorted(f["box"])))
    by_id = {r["id"]: r for r in read_json(RECORDS, [])}
    for k in f["box"][args[0]]:
        r = by_id.get(k, {})
        print(f"{k}\t{r.get('year') or ''}\t{r.get('doi') or r.get('pmid') or ''}\t{r.get('title') or ''}")


def cmd_report(args):
    need_review()
    f = flow()
    p, c = f["protocol"], {k: len(v) for k, v in f["box"].items()}
    lines = ["# Systematic review: search and screening record", "", f"**Question:** {p['question']}", f"**Protocol locked:** {p['lockedAt']}", "",
             "## Searches", "", "| Source | Date | Query | Reported | Imported |", "|---|---|---|---|---|"]
    for s in f["searches"]:
        query = s["query"].replace("|", "\\|") or "(not recorded)"
        lines.append(f"| {s['source']} | {s['date']} | `{query}` | {s['reported'] if s['reported'] is not None else 'not recorded'} | {s['imported']} |")
    lines += ["", "## Screening", "",
              f"{c['databases'] + c['registers']} records were identified and {c['duplicates']} duplicates removed"
              + (f", and {c['automation']} were removed by the protocol's limits" if c.get("automation") else "") + f", leaving {c['screened']} records.",
              ] + ([limits_sentence(f)] if limits_sentence(f) else []) + [
              f"{c['records_excluded']} were excluded on title and abstract. {len(f['noAbstract'])} had no abstract and went straight to full-text assessment.",
              f"{c['sought']} reports were sought, {c['not_retrieved']} could not be retrieved, and {c['assessed']} were assessed.",
              ] + ([f"{len(f['abstractOnly'])} of the assessed reports had no free full text and were judged on their title and abstract "
                    "only, as the protocol set out; findings that rest on them are less certain."] if f.get("abstractOnly") else []) + [
              f"{c['studies_included']} studies ({c['reports_included']} reports) were included.", "",
              "## Use of AI", "",
              f"Screening was done by {'two independent' if int(p.get('screeners', 2)) == 2 else 'one'} AI screener(s) in Multilo, working from the locked criteria, with a researcher resolving disagreements."]
    if f["kappa"]:
        lines.append(f"Agreement between the AI screeners (Cohen's kappa): title and abstract {f['kappa']['ta']}, full text {f['kappa']['ft']}. This is agreement between two AI runs, not between people.")
    lines += ["The researcher is responsible for checking these decisions. State here how many AI exclusions were checked by a person.", "", "## Protocol deviations", ""]
    lines += [f"- {d['at']}: {d['reason']}" for d in p.get("deviations") or []] or ["None recorded."]
    if f["partial"]:
        lines += ["", "## Incomplete searches", ""] + [f"- {s['source']}: {s['imported']} of {s['reported']} imported." for s in f["partial"]]
    out = os.path.join(ROOT, "review-record.md")
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(out + ".tmp", out)
    print(f"Wrote {out}")


def main(argv):
    if argv and argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    argv = take_root(argv)
    if not argv:
        usage()
    cmd, args = argv[0], argv[1:]
    if cmd == "task":
        cmd = "show-batch"
    if cmd == "init":
        os.makedirs(os.path.join(ROOT, "screening", "ta"), exist_ok=True)
        os.makedirs(os.path.join(ROOT, "screening", "ft"), exist_ok=True)
        print(f"Review folder ready: {ROOT}/")
        return 0
    table = {"protocol": cmd_protocol, "import": cmd_import, "search": cmd_search, "probe": cmd_probe, "translate": cmd_translate, "dedupe": cmd_dedupe, "batches": cmd_batches, "work": cmd_work,
             "show-batch": cmd_show_batch, "paper": cmd_paper, "decide": cmd_decide, "conflicts": cmd_conflicts, "limits": cmd_limits, "repair-metadata": cmd_repair_years, "resolve": cmd_resolve, "status": cmd_status,
             "estimate": cmd_estimate, "prisma": cmd_prisma, "trace": cmd_trace, "report": cmd_report,
             "retrieve": cmd_retrieve, "attach-folder": cmd_attach_folder, "run": cmd_run, "config": cmd_config, "screen": cmd_screen,
             "repair-years": cmd_repair_years}
    if cmd in ("attach", "not-retrieved", "same-study"):
        cmd_reports(args, cmd)
    elif cmd in table:
        table[cmd](args)
    else:
        usage()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
