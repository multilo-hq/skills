"""literature.py — search the scholarly literature, fetch records, get open PDFs.

    python literature.py search "QUERY" [--limit 10] [--sources openalex,crossref,pubmed,arxiv,europepmc]
                                        [--from 2015] [--to 2024 | --last 5 | --last 7d] [--abstracts] [--json] [--out FILE]
                                        --from/--to take a year, YYYY-MM or YYYY-MM-DD; --last N years or 7d/2w/3m
                                        (a day or month window prints each paper's date). Default sources: the
                                        first four. A source-specific query passes as written to that source alone:
                                        --sources pubmed '"sleep deprivation"[MeSH] AND adolescen*[tiab]',
                                        --sources europepmc 'TITLE_ABS:"screen time" AND SRC:PPR' (preprints)
    python literature.py table "QUERY" [--from Y --to Y | --last N] [--limit 1000] [--out FILE.xlsx]
                                        up to 5,000 papers from PubMed, Europe PMC and OpenAlex, deduplicated,
                                        ranked against the question, as a spreadsheet (titles, authors, abstracts, links)
    python literature.py author "NAME" [--affiliation TEXT | --orcid 0000-… | --id A123] [--from Y --to Y | --last N]
                                        [--sort recent|cited] [--limit 50] [--abstracts] [--json] [--out FILE]
                                        a researcher's publications (OpenAlex): picks the person, lists their works
    python literature.py trials "QUERY" [--status recruiting|completed|…] [--from Y --to Y | --last N] [--limit 20] [--json]
                                        registered clinical trials (ClinicalTrials.gov): status, phase, enrolment, sponsor
    python literature.py fetch ID [ID …] [--json]   ID = a DOI, arXiv id or PMID (quote DOIs: '10.1016/s0005-7967(99)00091-1');
                                        several at once: each record with its abstract and citation count
    python literature.py report ID [ID …] [--dates]   the answer's paper table for the papers you keep, in your
                                        order: Paper, Journal, Year, Cited filled from the records; Design, N and
                                        Key finding left for you, with each abstract
    python literature.py check-authors ID "Family, Given; Family, Given" [ID "…" …]   against the record
    python literature.py check-reference ID [--authors "…"] [--year Y] [--volume V] [--issue I] [--pages P] [ID …]
                                        every field as written against the record, and what kind of source it is
    python literature.py journals "FIELD" [--min-if 3] [--max-if 7] [--sort impact|popular] [--oa] [--limit 10]
    python literature.py download ID [--dir library]  the open-access PDF, into the project library
    python literature.py bibtex ID [ID …] [--append library/references.bib]
    python literature.py citations ID [--limit 25] [--sort cited|recent] [--json]   papers that cite it (forward snowballing)
    python literature.py references ID [--limit 50] [--sort cited|recent] [--json]  papers it cites (backward snowballing)
    python literature.py retractions ID [ID …] [--file FILE] [--library]
                                        retraction, expression of concern and correction notices (Crossref + Retraction Watch);
                                        --file reads every DOI in a .bib/.ris/.md/.txt file, --library the project library's records

Python standard library only. Engines: OpenAlex, Crossref, PubMed (NCBI
E-utilities) and arXiv, identified as Multilo (mailto:support@multilo.com), NCBI paced at
3 requests/s and arXiv at one per 3 s as their terms ask. A search merges the
engines, removes duplicates (DOI, then title) and ranks by how many engines
agree (reciprocal-rank fusion) and how much of the query each record mentions.
Europe PMC (PubMed plus preprints and PMC full text) is a fifth source on
request (--sources …,europepmc); ClinicalTrials.gov answers `trials`.

Impact factors here are OpenAlex's 2-year mean citedness — an open-data
analogue of the Journal Impact Factor, NOT Clarivate's JCR figure. Say so
whenever you report one.

The engines are asked at once, each request waits at most 10 s, and a whole
command stops at 30 s (MULTILO_LITERATURE_DEADLINE): an engine still silent is
named and the others' records come back — OpenAlex also covers arXiv's
preprints. The NCBI and arXiv pacing is shared by every search running on this
computer (a lock in the temp folder), so parallel searches stay within arXiv's
one request per 3 s instead of all being refused. `--json` saves the full
records to a file and prints the compact list with its path.

Retractions come from Crossref, which carries the Retraction Watch database
(`updated-by` notices, source "retraction-watch" or "publisher"), and from
OpenAlex's `is_retracted`. A record that is retracted prints RETRACTED first.
Citations / references are OpenAlex's citation graph (`filter=cites:` and
`filter=cited_by:`), most cited first.

PubMed runs keyless at 3 requests/s (10/s with your own NCBI_API_KEY). If PubMed
or OpenAlex refuses this network's free requests, the search continues through
Multilo's access while you are signed in. Your own keys win when set.

Exit 0 = done (an engine that failed is named, the rest still answer),
1 = nothing could be done, 2 = bad usage.
"""

import calendar
import datetime
import gzip
import html
import ipaddress
import json
import math
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

CONTACT = "support@multilo.com"
UA = f"Multilo (mailto:{CONTACT})"
UNPAYWALL_EMAIL = os.environ.get("MULTILO_UNPAYWALL_EMAIL", CONTACT).strip() or CONTACT
TIMEOUT = 10             # one request, connect + read
# Hosts that answer slowly as a rule (Europe PMC: 6-10 s per search page).
SLOW_HOSTS = {"www.ebi.ac.uk": 25}
DEADLINE = float(os.environ.get("MULTILO_LITERATURE_DEADLINE") or 30)   # a whole command
_T0 = time.monotonic()
ENGINES = ("openalex", "crossref", "pubmed", "arxiv")
CEILING = 100            # per engine per request
RRF_K, FUSION_W, LEXICAL_W = 60, 0.6, 0.4

# Per-host pacing: (requests, window seconds). NCBI allows 10/s with the
# user's own key (NCBI_API_KEY), 3/s without.
NCBI_KEY = os.environ.get("NCBI_API_KEY", "").strip()
PACE = {"eutils.ncbi.nlm.nih.gov": (10, 1.1) if NCBI_KEY else (3, 1.1), "export.arxiv.org": (1, 3.0)}
PACE_DIR = os.path.join(tempfile.gettempdir(), "multilo-literature-pace")
_starts = {}
_local = {host: threading.Lock() for host in PACE}   # this process's threads, per host


def remaining():
    """Seconds left of this command's deadline."""
    return DEADLINE - (time.monotonic() - _T0)


class Busy(Exception):
    """A host's pace or the command's deadline leaves no time for a request."""


def _locked(path, wall):
    """An exclusive lock shared by every process on this computer: a
    directory, since mkdir is atomic everywhere. A lock older than 30 s is a
    crashed holder's and is taken over."""
    while True:
        try:
            os.mkdir(path)
            return True
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(path) > 30:
                    os.rmdir(path)
                    continue
            except OSError:
                pass
            if remaining() < wall:
                return False
            time.sleep(0.05)
        except OSError:
            return None     # no shared folder: pace this process only


def pace(url):
    host = urllib.parse.urlparse(url).hostname or ""
    if host not in PACE:
        return
    n, window = PACE[host]
    lock = os.path.join(PACE_DIR, host + ".lock")
    stamps = os.path.join(PACE_DIR, host + ".json")
    try:
        os.makedirs(PACE_DIR, exist_ok=True)
        got = _locked(lock, 1.0)
    except OSError:
        got = None
    if got is False:
        raise Busy(f"{host} is busy with other searches on this computer (one request per {window:g} s)")
    with _local[host]:
        try:
            if got:
                try:
                    with open(stamps, encoding="utf-8") as f:
                        starts = [float(t) for t in json.load(f)]
                except (OSError, ValueError):
                    starts = []
            else:
                starts = _starts.get(host, [])
            now = time.time()
            starts = [t for t in starts if t > now - window]
            wait = max(0.0, starts[-n] + window - now) if len(starts) >= n else 0.0
            if wait > remaining() - 1:
                raise Busy(f"{host} is busy with other searches on this computer (one request per {window:g} s)")
            time.sleep(wait)
            starts.append(time.time())
            if got:
                with open(stamps, "w", encoding="utf-8") as f:
                    json.dump(starts[-n:], f)
            else:
                _starts[host] = starts[-n:]
        finally:
            if got:
                try:
                    os.rmdir(lock)
                except OSError:
                    pass


# ── Multilo's access, while the user is signed in ───────────────────────────
# PubMed continues through it after a 429, and the citation graph and `author`
# when this network's free OpenAlex allowance is spent. The user's own key wins.

class RelayError(Exception):
    def __init__(self, code, message, kind=""):
        super().__init__(message)
        self.code = code
        self.kind = kind   # the server's error id, e.g. unknown_source from a server without this request kind


def scholar_relay():
    url, token = os.environ.get("MULTILO_SCHOLAR_URL"), os.environ.get("MULTILO_SCHOLAR_TOKEN")
    return (url, token) if url and token else None


def relay_post(payload, as_text=False):
    url, token = scholar_relay()
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
        "User-Agent": UA, "Content-Type": "application/json", "Accept-Encoding": "gzip", "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=max(2.0, min(2 * TIMEOUT, remaining()))) as r:
            raw = r.read()
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                raw = gzip.decompress(raw)
            text = raw.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)   # {"error": {"code", "message"}, "code", "message"}
            msg, kind = str(parsed.get("message") or ""), str(parsed.get("code") or "")
        except (ValueError, AttributeError):
            msg, kind = "", ""
        raise RelayError(e.code, msg or f"HTTP {e.code}", kind)
    return text if as_text else json.loads(text)


_ncbi_relay = {"on": False}   # this process saw a keyless 429: the rest go through Multilo


def eutils_via_relay(url):
    parts = urllib.parse.urlparse(url)
    params = {k: v[-1] for k, v in urllib.parse.parse_qs(parts.query).items() if k not in ("tool", "email", "api_key")}
    return relay_post({"source": "pubmed", "path": parts.path.rsplit("/", 1)[-1], "params": params}, as_text=True)


def get(url, accept="application/json", binary=False, retries=1):
    ncbi = urllib.parse.urlparse(url).hostname == "eutils.ncbi.nlm.nih.gov"
    if ncbi and not NCBI_KEY and not binary and _ncbi_relay["on"] and scholar_relay():
        return eutils_via_relay(url)
    if ncbi:
        url += ("&" if "?" in url else "?") + f"tool=multilo&email={urllib.parse.quote(CONTACT)}"
        if NCBI_KEY:
            url += f"&api_key={urllib.parse.quote(NCBI_KEY)}"
    for attempt in range(retries + 1):
        if remaining() < 1:
            raise Busy(f"no time left within {DEADLINE:g} s")
        pace(url)
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
        try:
            limit = SLOW_HOSTS.get(urllib.parse.urlparse(url).hostname or "", TIMEOUT)
            with urllib.request.urlopen(req, timeout=max(1.0, min(limit, remaining()))) as r:
                data = r.read()
                return data if binary else data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            # NCBI's keyless 3/s is per IP address (a university's shared one
            # runs out for everyone): straight to Multilo's key, no waiting.
            if ncbi and e.code == 429 and not NCBI_KEY and not binary and scholar_relay():
                _ncbi_relay["on"] = True
                return eutils_via_relay(url)
            wait = min(5.0, float(e.headers.get("Retry-After") or 1.5 * (attempt + 1)))
            if e.code in (429, 500, 502, 503, 504) and attempt < retries and wait < remaining() - 2:
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, socket.timeout):
            if attempt < retries and remaining() > 3:
                time.sleep(1.0)
                continue
            raise


def get_json(url):
    return json.loads(get(url))


# ── record helpers ──────────────────────────────────────────────────────────

def strip_tags(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(s or ""))).strip())


def clean_doi(doi):
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", str(doi or "").strip(), flags=re.I)
    s = re.sub(r"^doi:\s*", "", s, flags=re.I).strip().lower()
    return s if s.startswith("10.") else ""


CORPORATE = re.compile(
    r"\b(?:University|Universities|College|Institute|Institution|Society|Association|Foundation|Agency"
    r"|Administration|Authority|Bureau|Centers?|Commission|Committee|Council|Department|Ministry|Office"
    r"|Organization|Organisation|Programme|Program|Project|Working\s+Group|Task\s+Force|Group|Service"
    r"|Corporation|Company|Inc\.?|Ltd\.?|LLC|WHO|UNESCO|UNICEF|NASA|CDC|FDA|NIH|EU|OECD|IPCC|IEEE|ACM|ISO)\b",
    re.I)


def name_given_first(display):
    raw = str(display or "").strip()
    if not raw:
        return None
    if CORPORATE.search(raw) or re.search(r"\([A-Z][A-Z.]*\)\s*$", raw):
        return {"family": raw, "literal": raw}
    parts = raw.split()
    return {"family": parts[-1], "given": " ".join(parts[:-1])} if len(parts) > 1 else {"family": parts[0]}


def name_pubmed(name):
    m = re.match(r"^(.+?)\s+([A-Za-z]{1,4})$", str(name or "").strip())
    return {"family": m.group(1), "given": " ".join(m.group(2))} if m else name_given_first(name)


def record(**kw):
    base = {"source": "", "title": "", "authors": [], "year": "", "container": "", "volume": "",
            "issue": "", "pages": "", "doi": "", "url": "", "citedByCount": 0, "openAccess": False,
            "pdfUrl": "", "abstract": "", "arxivId": "", "pmid": "", "type": ""}
    base.update({k: v for k, v in kw.items() if v is not None})
    return base


def openalex_abstract(inv):
    if not isinstance(inv, dict):
        return ""
    words = {}
    for word, positions in inv.items():
        for p in positions or []:
            words[p] = word
    return " ".join(words[i] for i in sorted(words))


# ── engines ─────────────────────────────────────────────────────────────────

def years_filter(lo, hi):
    if lo and hi:
        return f"{lo}-{hi}"
    return f"{lo}-" if lo else (f"-{hi}" if hi else "")


# --from/--to take a year (2015), a month (2015-06) or a day (2015-06-30), as
# Crossref's from-pub-date does; each engine gets its own date filter.
DATE_RE = re.compile(r"^(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?$")


def parse_date(s):
    """A --from/--to value normalised (YYYY, YYYY-MM or YYYY-MM-DD), or None
    when it is not a real date."""
    m = DATE_RE.match(str(s or "").strip())
    if not m:
        return None
    y, mo, d = int(m.group(1)), m.group(2), m.group(3)
    try:
        if d:
            return datetime.date(y, int(mo), int(d)).isoformat()
        if mo:
            return datetime.date(y, int(mo), 1).isoformat()[:7]
    except ValueError:
        return None
    return f"{y:04d}"


def is_year(s):
    return bool(s) and len(str(s)) == 4


def full_date(s, end=False):
    """YYYY / YYYY-MM / YYYY-MM-DD as a datetime.date: the first day of that
    span, or with end=True its last."""
    parts = [int(x) for x in str(s).split("-")]
    y = parts[0]
    mo = parts[1] if len(parts) > 1 else (12 if end else 1)
    d = parts[2] if len(parts) > 2 else (calendar.monthrange(y, mo)[1] if end else 1)
    return datetime.date(y, mo, d)


def last_span(n, today=None):
    """--last N (years, this one included) or a span the way PubMed's
    reldate and the date pickers take it: 7d, 2w, 3m, 1y. (lo, hi) or None."""
    today = today or datetime.date.today()
    m = re.match(r"^(\d+)\s*([dwmy]?)$", str(n or "").strip().lower())
    if not m or int(m.group(1)) < 1:
        return None
    k, unit = int(m.group(1)), m.group(2)
    if not unit:
        return str(today.year - k + 1), str(today.year)
    if unit == "y":
        unit, k = "m", k * 12
    if unit == "m":
        y, mo = divmod(today.year * 12 + today.month - 1 - k, 12)
        lo = datetime.date(y, mo + 1, min(today.day, calendar.monthrange(y, mo + 1)[1]))
    else:
        lo = today - datetime.timedelta(days=k * (7 if unit == "w" else 1))
    return lo.isoformat(), today.isoformat()


def date_range(args):
    """(lo, hi, error) from --from/--to/--last."""
    lo, hi = opt(args, "--from"), opt(args, "--to")
    for name, v in (("--from", lo), ("--to", hi)):
        if v and not parse_date(v):
            return None, None, f"{name} needs a year, a month or a day: 2015, 2015-06 or 2015-06-30 (got \"{v}\")"
    lo, hi = parse_date(lo) if lo else None, parse_date(hi) if hi else None
    if opt(args, "--last"):
        span = last_span(opt(args, "--last"))
        if not span:
            return None, None, "--last needs a number of years, e.g. --last 5, or a span: --last 7d, 2w, 3m"
        lo, hi = span
    return lo, hi, None


def search_openalex(q, limit, lo=None, hi=None):
    url = (f"https://api.openalex.org/works?search={urllib.parse.quote(q)}&per-page={limit}"
           f"&mailto={urllib.parse.quote(CONTACT)}")
    if (lo and not is_year(lo)) or (hi and not is_year(hi)):
        # OpenAlex's day filters: from_publication_date / to_publication_date.
        df = ([f"from_publication_date:{full_date(lo)}"] if lo else []) + ([f"to_publication_date:{full_date(hi, True)}"] if hi else [])
        url += "&filter=" + ",".join(df)
    elif years_filter(lo, hi):
        url += f"&filter=publication_year:{years_filter(lo, hi)}"
    out = [openalex_record(w) for w in get_json(url).get("results") or []]
    add_impact_factors(out)
    return out


def openalex_record(w):
    b = w.get("biblio") or {}
    pages = f"{b['first_page']}-{b['last_page']}" if b.get("first_page") and b.get("last_page") else str(b.get("first_page") or "")
    src = (w.get("primary_location") or {}).get("source") or {}
    ids = w.get("ids") or {}
    return record(
        source="openalex", title=str(w.get("display_name") or w.get("title") or "").strip(),
        authors=[a for a in (name_given_first((x.get("author") or {}).get("display_name")) for x in w.get("authorships") or []) if a],
        year=str(w.get("publication_year") or ""), date=str(w.get("publication_date") or ""),
        container=str(src.get("display_name") or "").strip(),
        volume=str(b.get("volume") or ""), issue=str(b.get("issue") or ""), pages=pages,
        doi=clean_doi(w.get("doi")), url=(f"https://doi.org/{clean_doi(w.get('doi'))}" if w.get("doi") else str(w.get("id") or "")),
        citedByCount=int(w.get("cited_by_count") or 0), openAccess=bool((w.get("open_access") or {}).get("is_oa")),
        pdfUrl=str((w.get("best_oa_location") or {}).get("pdf_url") or (w.get("primary_location") or {}).get("pdf_url")
                   or (w.get("open_access") or {}).get("oa_url") or "").strip(),
        abstract=openalex_abstract(w.get("abstract_inverted_index")),
        type=str(w.get("type") or ""),
        retracted=bool(w.get("is_retracted")),
        pmid=re.sub(r"\D", "", str(ids.get("pmid") or "")),
        sourceId=(re.search(r"S\d+", str(src.get("id") or "")) or [None])[0] if src.get("id") else None)


def add_impact_factors(records):
    ids = sorted({r.get("sourceId") for r in records if r.get("sourceId")})
    if not ids:
        return
    try:
        url = (f"https://api.openalex.org/sources?filter=openalex_id:{urllib.parse.quote('|'.join(ids))}"
               f"&select=id,summary_stats&per-page=200&mailto={urllib.parse.quote(CONTACT)}")
        table = {}
        for s in get_json(url).get("results") or []:
            sid = (re.search(r"S\d+", str(s.get("id") or "")) or [None])[0]
            mean = (s.get("summary_stats") or {}).get("2yr_mean_citedness")
            if sid and isinstance(mean, (int, float)):
                table[sid] = round(mean, 2)
        for r in records:
            if r.get("sourceId") in table:
                r["impactFactorAnalogue"] = table[r["sourceId"]]
    except Exception:
        pass  # best effort: the papers still come back


def crossref_record(it, source="crossref"):
    authors = []
    for a in it.get("author") or []:
        if not a.get("family") and not a.get("given") and a.get("name"):
            authors.append({"family": a["name"], "literal": a["name"]})
        elif a.get("family") or a.get("given"):
            authors.append({"family": str(a.get("family") or "").strip(), "given": str(a.get("given") or "").strip()})
    title = it.get("title")
    cont = it.get("container-title")
    doi = clean_doi(it.get("DOI"))
    return record(source=source, title=strip_tags(title[0] if isinstance(title, list) and title else title),
                  authors=authors, year=str(((it.get("issued") or {}).get("date-parts") or [[""]])[0][0] or ""),
                  date=crossref_date(it),
                  container=strip_tags(cont[0] if isinstance(cont, list) and cont else cont),
                  volume=str(it.get("volume") or ""), issue=str(it.get("issue") or ""), pages=str(it.get("page") or ""),
                  doi=doi, url=f"https://doi.org/{doi}" if doi else "",
                  citedByCount=int(it.get("is-referenced-by-count") or 0), abstract=strip_tags(it.get("abstract")),
                  type=str(it.get("subtype") or it.get("type") or ""),
                  articleNumber=str(it.get("article-number") or ""),
                  notices=crossref_notices(it))


def crossref_date(it):
    """The fullest date Crossref gives (published online first, as OpenAlex's
    publication_date): "2026-12-10", "2026-12" or "2026"."""
    for k in ("published-online", "published", "issued", "published-print"):
        parts = ((it.get(k) or {}).get("date-parts") or [[None]])[0]
        if parts and parts[0]:
            return "-".join(f"{int(x):02d}" if i else str(x) for i, x in enumerate(parts[:3]))
    return ""


RETRACTION_KINDS = ("retraction", "withdrawal", "removal")


def crossref_notices(it):
    """Crossref's `updated-by` notices on a work: retractions, expressions of
    concern, corrections — with Retraction Watch's (source "retraction-watch")
    alongside the publisher's own. Newest first."""
    out = []
    for u in it.get("updated-by") or []:
        kind = re.sub(r"[\s-]+", "_", str(u.get("type") or "").lower())
        parts = ((u.get("updated") or {}).get("date-parts") or [[None]])[0]
        date = "-".join(f"{int(p):02d}" if i else str(p) for i, p in enumerate(parts) if p) if parts and parts[0] else ""
        out.append({"type": kind, "label": str(u.get("label") or kind.replace("_", " ")),
                    "date": date, "doi": clean_doi(u.get("DOI")), "source": str(u.get("source") or "")})
    return sorted(out, key=lambda n: n["date"], reverse=True)


def retraction_of(r):
    """The retraction notice of a record (Crossref), True for OpenAlex's bare
    flag, or None."""
    for n in r.get("notices") or []:
        if n["type"] in RETRACTION_KINDS:
            return n
    return True if r.get("retracted") else None


def notice_words(n):
    bits = [n["label"]] + ([f"on {n['date']}"] if n.get("date") else []) + ([f"notice doi:{n['doi']}"] if n.get("doi") else [])
    if n.get("source") == "retraction-watch":
        bits.append("data from Retraction Watch")
    return " ".join(bits[:2]) + ("; " + "; ".join(bits[2:]) if bits[2:] else "")


def search_crossref(q, limit, lo=None, hi=None):
    url = (f"https://api.crossref.org/works?query={urllib.parse.quote(q)}&rows={limit}"
           "&select=DOI,title,author,issued,container-title,volume,issue,page,is-referenced-by-count,abstract,updated-by"
           f"&mailto={urllib.parse.quote(CONTACT)}")
    filters = ([f"from-pub-date:{lo}"] if lo else []) + ([f"until-pub-date:{hi}"] if hi else [])
    if filters:
        url += "&filter=" + ",".join(filters)
    return [crossref_record(it) for it in (get_json(url).get("message") or {}).get("items") or []]


EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def pubmed_abstracts(ids):
    out = {}
    try:
        xml = get(f"{EUTILS}/efetch.fcgi?db=pubmed&retmode=xml&rettype=abstract&id={','.join(ids)}", accept="application/xml")
        for art in xml.split("<PubmedArticle>")[1:]:
            m = re.search(r"<PMID[^>]*>(\d+)</PMID>", art)
            parts = [html.unescape(strip_tags(p)) for p in re.findall(r"<AbstractText[^>]*>([\s\S]*?)</AbstractText>", art)]
            if m and parts:
                out[m.group(1)] = " ".join(p for p in parts if p)
    except Exception:
        pass  # abstracts are a bonus; the records stand without them
    return out


def pubmed_records(ids, with_abstracts=True):
    if not ids:
        return []
    summ = get_json(f"{EUTILS}/esummary.fcgi?db=pubmed&retmode=json&id={','.join(ids)}").get("result") or {}
    abstracts = pubmed_abstracts(ids) if with_abstracts else {}
    out = []
    for pid in ids:
        r = summ.get(pid)
        if not r or not r.get("title"):
            continue
        doi = clean_doi(next((a.get("value") for a in r.get("articleids") or [] if a.get("idtype") == "doi"), ""))
        out.append(record(
            source="pubmed", title=strip_tags(r.get("title")),
            authors=[({"family": a["name"], "literal": a["name"]} if a.get("authtype") == "CollectiveName" else name_pubmed(a["name"]))
                     for a in r.get("authors") or [] if a.get("name")],
            year=(re.search(r"\d{4}", str(r.get("pubdate") or "")) or [""])[0] if re.search(r"\d{4}", str(r.get("pubdate") or "")) else "",
            container=str(r.get("fulljournalname") or r.get("source") or "").strip(),
            volume=str(r.get("volume") or ""), issue=str(r.get("issue") or ""), pages=str(r.get("pages") or ""),
            doi=doi, url=f"https://doi.org/{doi}" if doi else f"https://pubmed.ncbi.nlm.nih.gov/{pid}/",
            date=re.sub(r"^(\d{4})/(\d{2})/(\d{2}).*$", r"\1-\2-\3", str(r.get("sortpubdate") or "")) if re.match(r"\d{4}/\d{2}/\d{2}", str(r.get("sortpubdate") or "")) else "",
            abstract=abstracts.get(pid, ""), pmid=pid,
            # The eLocator ("e0123456"): the article number when there are no pages.
            articleNumber=("" if r.get("pages") else next((x.rstrip(".") for x in re.split(r"\s+", str(r.get("elocationid") or ""))
                                                             if re.match(r"^e?\d+\.?$", x, re.I)), ""))))
    return out


def search_pubmed(q, limit, lo=None, hi=None):
    term = q
    if lo or hi:
        # [dp] takes YYYY, YYYY/MM or YYYY/MM/DD on either side of the colon.
        term += f" AND ({str(lo or 1800).replace('-', '/')}:{str(hi or 3000).replace('-', '/')}[dp])"
    ids = (get_json(f"{EUTILS}/esearch.fcgi?db=pubmed&retmode=json&sort=relevance&retmax={limit}"
                    f"&term={urllib.parse.quote(term)}").get("esearchresult") or {}).get("idlist") or []
    return pubmed_records(ids)


def arxiv_entries(xml):
    out = []
    for e in xml.split("<entry>")[1:]:
        block = e.split("</entry>")[0]

        def tag(t):
            m = re.search(rf"<{t}[^>]*>([\s\S]*?)</{t}>", block)
            return html.unescape(strip_tags(m.group(1))) if m else ""
        title = tag("title")
        # arXiv answers a query it cannot read with one entry titled "Error".
        if not title or "/api/errors" in tag("id"):
            continue
        aid = (re.search(r"abs/([\w./-]+)", tag("id")) or [None, ""])[1]
        doi = clean_doi(tag("arxiv:doi"))
        authors = [name_given_first(html.unescape(strip_tags(n)))
                   for n in re.findall(r"<author[^>]*>\s*<name[^>]*>([\s\S]*?)</name>", block)]
        bare = re.sub(r"v\d+$", "", aid)
        out.append(record(source="arxiv", title=title, authors=[a for a in authors if a],
                          year=tag("published")[:4], date=tag("published")[:10], container="arXiv", doi=doi,
                          url=f"https://doi.org/{doi}" if doi else f"https://arxiv.org/abs/{aid}",
                          openAccess=True, pdfUrl=f"https://arxiv.org/pdf/{bare}" if bare else "",
                          abstract=tag("summary"), arxivId=bare))
    return out


ARXIV_FIELD = re.compile(r"^(?:ti|au|abs|co|jr|cat|rn|id|all):", re.I)


def arxiv_query(q):
    """The query as arXiv's own search reads one: every word must appear.
    arXiv's API joins bare words with OR ("screen time" matched 775,000
    papers with "time" in them); its website, and every other engine here,
    asks for all of them. Quoted phrases stay phrases; filler words and
    abbreviations (e.g., U.S.) go. A term with a field (ti:, au:) is kept, and
    only then are AND / OR / ANDNOT operators; elsewhere they are words ("OR
    nurses"). Nothing searchable: "" (no request)."""
    q = str(q or "").strip()
    toks = re.findall(r'(?:\w+:)?"[^"]*"|\S+', q)
    fielded = any(ARXIV_FIELD.match(t) for t in toks)
    out, kept_any = [], []
    for t in toks:
        if fielded and t in ("AND", "OR", "ANDNOT"):
            if out and out[-1] not in ("AND", "OR", "ANDNOT"):
                out.append(t)
            continue
        if fielded and ARXIV_FIELD.match(t):
            term = t
        elif t.startswith('"'):
            phrase = " ".join(re.findall(r"[^\W_][\w\-.']*", t))
            term = f'all:"{phrase.lower()}"' if phrase else ""
        else:
            words = []
            for w in re.findall(r"[^\W_][\w\-.']*", t):
                w = w.strip(".-'").lower()
                if re.fullmatch(r"(?:[^\W\d_]{1,2}\.)+[^\W\d_]{0,2}", w + "."):
                    w = w.replace(".", "")          # U.S. -> us; e.g. -> eg (dropped below)
                if not w or w in ("eg", "ie", "etc"):
                    continue
                kept_any.append(f'all:"{w}"' if re.search(r"[-.']", w) else f"all:{w}")
                if w not in STOP:
                    words.append(kept_any[-1])
            term = " AND ".join(words)
        if not term:
            continue
        if out and out[-1] not in ("AND", "OR", "ANDNOT"):
            out.append("AND")
        out.append(term)
    while out and out[-1] in ("AND", "OR", "ANDNOT"):
        out.pop()
    if not out and kept_any:
        out = [" AND ".join(dict.fromkeys(kept_any))]     # only filler words: ask for them all
    return " ".join(out)


def search_arxiv(q, limit, lo=None, hi=None):
    built = arxiv_query(q)
    if not built:
        return []
    query = urllib.parse.quote(built)
    if lo or hi:
        # Bracketed, so the date applies to the whole query, not its last term.
        a, b = full_date(lo or "1991"), full_date(hi or "2999", True)
        query = urllib.parse.quote("(") + query + urllib.parse.quote(f") AND submittedDate:[{a:%Y%m%d}0000 TO {b:%Y%m%d}2359]")
    xml = get(f"https://export.arxiv.org/api/query?search_query={query}&max_results={limit}"
              "&sortBy=relevance&sortOrder=descending", accept="application/atom+xml")
    return arxiv_entries(xml)


EUROPEPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def europepmc_record(r):
    authors = []
    for a in ((r.get("authorList") or {}).get("author") or []):
        if a.get("collectiveName"):
            authors.append({"family": a["collectiveName"], "literal": a["collectiveName"]})
        elif a.get("lastName"):
            authors.append({"family": str(a["lastName"]).strip(), "given": str(a.get("firstName") or a.get("initials") or "").strip()})
    j = r.get("journalInfo") or {}
    doi = clean_doi(r.get("doi"))
    pdf = next((u.get("url") for u in ((r.get("fullTextUrlList") or {}).get("fullTextUrl") or [])
                if u.get("documentStyle") == "pdf" and u.get("availabilityCode") in ("OA", "F")), "")
    return record(source="europepmc", title=strip_tags(r.get("title")).rstrip("."), authors=authors,
                  # The year of the date the window filters on (FIRST_PDATE), so the
                  # coverage line never shows a year outside the window asked.
                  year=str(r.get("firstPublicationDate") or "")[:4] or str(r.get("pubYear") or ""),
                  date=str(r.get("firstPublicationDate") or ""),
                  container=str((j.get("journal") or {}).get("title") or r.get("bookOrReportDetails", {}).get("publisher") or "").strip(),
                  volume=str(j.get("volume") or ""), issue=str(j.get("issue") or ""), pages=str(r.get("pageInfo") or ""),
                  doi=doi, url=f"https://doi.org/{doi}" if doi else f"https://europepmc.org/article/{r.get('source', 'MED')}/{r.get('id', '')}",
                  citedByCount=int(r.get("citedByCount") or 0), openAccess=r.get("isOpenAccess") == "Y", pdfUrl=pdf or "",
                  abstract=strip_tags(r.get("abstractText")), pmid=str(r.get("pmid") or ""),
                  type="preprint" if r.get("source") == "PPR" else "")


def search_europepmc(q, limit, lo=None, hi=None):
    """Europe PMC: PubMed plus preprints, PMC full text and Agricola. Takes its
    own query syntax (TITLE_ABS:"…", AUTH:"…") as written."""
    term = q
    if lo or hi:
        term = f"({q}) AND FIRST_PDATE:[{full_date(lo or '1800'):%Y-%m-%d} TO {full_date(hi or '2999', True):%Y-%m-%d}]"
    page = get_json(f"{EUROPEPMC}?query={urllib.parse.quote(term)}&format=json&resultType=core&pageSize={limit}")
    return [europepmc_record(r) for r in (page.get("resultList") or {}).get("result") or []]


SEARCH = {"openalex": search_openalex, "crossref": search_crossref, "pubmed": search_pubmed, "arxiv": search_arxiv,
          "europepmc": search_europepmc}
SHOW_DATES = {"on": False}

STOP = set("""a an and are as at be by can do does for from has have how in is it its me of on or that the their them
then there these they this to use used using was we were what when which who why will with you your paper papers study
studies article articles research find search related about literature review reviews""".split())


def query_terms(q):
    terms = []
    for raw in re.split(r"[^a-z0-9]+", q.lower()):
        if len(raw) < 3 or raw in STOP or raw.isdigit():
            continue
        stem = raw[:-2] if len(raw) > 5 and raw.endswith("es") else (
            raw[:-1] if len(raw) > 4 and raw.endswith("s") and not raw.endswith("ss") else raw)
        if stem not in terms:
            terms.append(stem)
    return terms


def merge(lists, q):
    by_doi, by_title, out, fusion = {}, {}, [], {}
    for lst in lists:
        for rank, r in enumerate(lst):
            if not r.get("title"):
                continue
            tkey = re.sub(r"[^a-z0-9]+", "", r["title"].lower())[:80]
            existing = (r["doi"] and by_doi.get(r["doi"])) or by_title.get(tkey)
            target = existing or r
            st = fusion.setdefault(id(target), {"rrf": 0.0, "sources": []})
            st["rrf"] += 1 / (RRF_K + rank + 1)
            if r["source"] not in st["sources"]:
                st["sources"].append(r["source"])
            if existing:
                for k in ("abstract", "pdfUrl", "pmid", "arxivId", "doi", "date"):
                    if not existing.get(k) and r.get(k):
                        existing[k] = r[k]
                # An engine with surnames only gives way to one with given names.
                if not any(a.get("given") for a in existing["authors"]) and any(a.get("given") for a in r["authors"]):
                    existing["authors"] = r["authors"]
                existing["citedByCount"] = max(existing["citedByCount"], r["citedByCount"])
                existing["openAccess"] = existing["openAccess"] or r["openAccess"]
                # Any engine's retraction sticks; Crossref's notices carry the date.
                if r.get("retracted"):
                    existing["retracted"] = True
                if r.get("notices") and not existing.get("notices"):
                    existing["notices"] = r["notices"]
                if "impactFactorAnalogue" not in existing and "impactFactorAnalogue" in r:
                    existing["impactFactorAnalogue"] = r["impactFactorAnalogue"]
                continue
            out.append(r)
            if r["doi"]:
                by_doi[r["doi"]] = r
            by_title[tkey] = r
    terms = query_terms(q)
    best = max((s["rrf"] for s in fusion.values()), default=0) or 1
    for r in out:
        st = fusion.get(id(r), {"rrf": 0, "sources": [r["source"]]})
        title = r["title"].lower()
        body = f"{r.get('abstract', '')} {r.get('container', '')}".lower()
        in_title = [t for t in terms if t in title]
        in_body = [t for t in terms if t not in in_title and t in body]
        lexical = min(1.0, (2 * len(in_title) + len(in_body)) / (2 * len(terms) or 1))
        r["relevance"] = round(100 * (FUSION_W * st["rrf"] / best + LEXICAL_W * lexical))
        r["foundBy"] = st["sources"]
        r.pop("source", None)
        r.pop("sourceId", None)
    out.sort(key=lambda r: (-r["relevance"], -r["citedByCount"]))
    return out


# ── identifiers ─────────────────────────────────────────────────────────────

def detect(raw):
    s = str(raw or "").strip()
    m = re.match(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/\S+)$", s, re.I)
    if m:
        return "doi", m.group(1)
    m = re.match(r"^(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:\s*)?(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:\.pdf)?$", s, re.I)
    if m:
        return "arxiv", m.group(1)
    m = re.match(r"^(?:pmid:\s*|https?://pubmed\.ncbi\.nlm\.nih\.gov/)?(\d{6,9})/?$", s, re.I)
    if m:
        return "pmid", m.group(1)
    return None, None


_works = {}


def openalex_work(doi):
    """OpenAlex's work for a DOI (kept: a download reads its locations), or
    None."""
    if doi not in _works:
        try:
            _works[doi] = get_json(f"https://api.openalex.org/works/doi:{urllib.parse.quote(doi)}"
                                   f"?mailto={urllib.parse.quote(CONTACT)}")
        except Exception:
            _works[doi] = None
    return _works[doi]


def fetch(raw):
    kind, ident = detect(raw)
    if kind == "doi":
        # Crossref registers most DOIs; DataCite's (Zenodo, figshare, Dryad…)
        # are not there, and OpenAlex has both.
        doi = clean_doi(ident)
        try:
            rec, failure = crossref_record(get_json(f"https://api.crossref.org/works/{urllib.parse.quote(doi)}"
                                                    f"?mailto={urllib.parse.quote(CONTACT)}").get("message") or {}), None
        except Exception as e:
            rec, failure = None, (None if getattr(e, "code", 0) == 404 else e)
        # OpenAlex fills what Crossref leaves out: the abstract, OA status, a PDF.
        w = openalex_work(doi)
        if w and not (rec and rec["title"]):
            rec = openalex_record(w)
        elif w:
            rec["abstract"] = rec["abstract"] or openalex_abstract(w.get("abstract_inverted_index"))
            rec["openAccess"] = bool((w.get("open_access") or {}).get("is_oa"))
            rec["pdfUrl"] = str((w.get("best_oa_location") or {}).get("pdf_url") or (w.get("open_access") or {}).get("oa_url") or "")
            rec["citedByCount"] = max(rec["citedByCount"], int(w.get("cited_by_count") or 0))
            rec["retracted"] = bool(w.get("is_retracted"))
            # Crossref often lacks both page and article-number for article-number
            # journals; OpenAlex's biblio.first_page carries that number.
            b = w.get("biblio") or {}
            if not rec.get("pages") and not rec.get("articleNumber") and b.get("first_page"):
                fp, lp = str(b["first_page"]), str(b.get("last_page") or "")
                if lp and lp != fp:
                    rec["pages"] = f"{fp}-{lp}"
                else:
                    rec["articleNumber"] = fp
        if not rec or not rec["title"]:
            if failure and not w:
                raise failure    # not "not found": neither could be asked
            return None
        rec.pop("source", None)
        rec.pop("sourceId", None)
        return rec
    if kind == "arxiv":
        found = arxiv_entries(get(f"https://export.arxiv.org/api/query?id_list={urllib.parse.quote(ident)}",
                                  accept="application/atom+xml"))
    elif kind == "pmid":
        found = pubmed_records([ident])
    else:
        return None
    if found:
        found[0].pop("source", None)
    return found[0] if found else None


# ── output ──────────────────────────────────────────────────────────────────

def author_name(a):
    """"Family, Given" as the record has it. A printed list of surnames alone
    made the model add initials of its own (real paper, working DOI, invented
    name), so the given names reach the output whenever the record has them."""
    return a.get("literal") or (f"{a['family']}, {a['given']}" if a.get("given") else a.get("family", ""))


def authors_line(authors, n=6):
    known = [a for a in authors if a and a.get("family")]
    line = "; ".join(author_name(a) for a in known[:n])
    if len(known) > n:
        line += f"; et al. ({len(known)} authors)"
    if any(not a.get("given") and not a.get("literal") for a in known[:n]):
        line += " [given names not in this record: do not add any]"
    return line


# What kind of source a record is. A one-page item in a special or
# supplement issue is usually a meeting abstract, which Crossref still types
# "journal-article". Said so the reference can be labelled, never guessed silently.
KIND = {"journal-article": "journal article", "article": "journal article", "proceedings-article": "conference paper",
        "posted-content": "preprint (not peer reviewed)", "preprint": "preprint (not peer reviewed)",
        "book-chapter": "book chapter", "book": "book", "monograph": "book", "edited-book": "book",
        "dissertation": "thesis", "report": "report", "dataset": "dataset", "peer-review": "peer review",
        "review": "review", "letter": "letter", "editorial": "editorial", "erratum": "correction", "paratext": "front/back matter"}


def single_page(pages):
    p = str(pages or "").strip()
    if not p:
        return False
    if "-" in p or "–" in p:
        a, b = re.split(r"[-–]", p, maxsplit=1)
        return a.strip() == b.strip()
    return True


def source_kind(r):
    """What a record is, in words, and whether it looks like a meeting abstract."""
    kind = KIND.get(str(r.get("type") or "").lower(), str(r.get("type") or "").replace("-", " ") or "unknown")
    issue, volume, title = str(r.get("issue") or ""), str(r.get("volume") or ""), str(r.get("title") or "")
    special = re.search(r"suppl|special|abstract|meeting|congress|^s\d", f"{issue} {volume}", re.I)
    # A single page alone is not enough: an article number (PLOS's e0319347)
    # looks like one page. Only in a special or supplement issue.
    if kind == "journal article" and (re.search(r"\babstracts?\b", title, re.I)
                                      or (single_page(r.get("pages")) and special)):
        return f"{kind}, possibly a meeting abstract (one page" + (f", in issue '{issue}'" if issue else "") + ")"
    return kind


# A printed list stays under this size; longer output goes to a file.
INLINE_BUDGET = 28000


def listing_of(head, recs, abstracts):
    """head + one entry per record, abstracts shortened evenly so the whole
    list fits inline: 700 characters each when it fits, down to 200."""
    cap, upto = 700, len(recs)
    if abstracts:
        bare = sum(len(show(i, r, False)) + 1 for i, r in enumerate(recs, 1)) + sum(len(h) + 1 for h in head) + 120
        n = sum(1 for r in recs if r.get("abstract"))
        if n:
            cap = max(200, min(700, (INLINE_BUDGET - bare) // n - 8))
            if cap == 200:
                # Not even 200 each: the best-ranked papers keep theirs.
                room, upto = INLINE_BUDGET - bare, 0
                for r in recs:
                    room -= (cap + 8) if r.get("abstract") else 0
                    if room < 0:
                        break
                    upto += 1
    lines = list(head)
    if abstracts and recs and upto == 0:
        lines.append(f"No room for abstracts in a list of {len(recs)}: search with a smaller --limit, "
                     "or `fetch` the papers you need.")
    elif abstracts and upto < len(recs):
        lines.append(f"Abstracts for the first {upto} only, cut to {cap} characters, so the list fits; "
                     "`fetch` gives any paper's abstract in full.")
    elif abstracts and cap < 700:
        lines.append(f"Abstracts cut to {cap} characters so the list fits; `fetch` gives one in full.")
    return "\n".join(lines + [show(i, r, abstracts and i <= upto, cap=cap) for i, r in enumerate(recs, 1)])


def show(i, r, abstracts, n_authors=6, cap=700):
    # Volume(issue) and pages or article number too, so a reference can be
    # written from this line.
    vol = (str(r.get("volume") or "") + (f"({r['issue']})" if r.get("issue") else "")) if r.get("volume") else ""
    where = str(r.get("pages") or "") or (f"article {r['articleNumber']}" if r.get("articleNumber") else "")
    # A window in days or months ("--last 7d") shows each paper's date, so the
    # answer can say it is inside the window without re-checking by hand.
    when = r.get("date") if SHOW_DATES["on"] and r.get("date") else r.get("year")
    bits = [x for x in (r.get("container"), when, vol, where) if x]
    ident = (f"doi:{r['doi']}" if r.get("doi") else f"arXiv:{r['arxivId']}" if r.get("arxivId")
             else f"PMID:{r['pmid']}" if r.get("pmid") else r.get("url", ""))
    flags = [f"cited {r['citedByCount']}"] if r.get("citedByCount") else []
    if r.get("impactFactorAnalogue") is not None:
        flags.append(f"venue IF-analogue {r['impactFactorAnalogue']}")
    if r.get("pdfUrl"):
        flags.append("open PDF")
    elif r.get("openAccess"):
        flags.append("open access")
    if r.get("foundBy"):
        flags.append("found by " + "+".join(r["foundBy"]))
    kind = source_kind(r) if r.get("type") else ""
    if kind and kind != "journal article":
        flags.insert(0, kind)
    retr = retraction_of(r)
    if retr:
        flags.insert(0, "RETRACTED" + (f" ({notice_words(retr)})" if isinstance(retr, dict) else " (OpenAlex)")
                     + ": do not cite it as evidence; say it was retracted if you mention it")
    concern = next((n for n in r.get("notices") or [] if n["type"] == "expression_of_concern"), None)
    if concern and not retr:
        flags.insert(0, f"EXPRESSION OF CONCERN ({notice_words(concern)})")
    lines = [f"{i}. {r['title']}",
             f"   {authors_line(r['authors'], n_authors)}{' — ' if bits else ''}{', '.join(bits)}  [{ident}]",
             f"   {'; '.join(flags)}" + (f"; relevance {r['relevance']}" if "relevance" in r else "")]
    if abstracts and r.get("abstract"):
        lines.append("   " + r["abstract"][:cap] + ("…" if len(r["abstract"]) > cap else ""))
    return "\n".join(lines)


def plain(s):
    """Lower case without accents, for comparing names across databases."""
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower())


def parse_written_authors(text):
    """A reference's authors as written: "Family, Given; Family, Given",
    APA's "Family, G. H., Family, G., & Family, G.", or "Given Family; …"."""
    text = re.sub(r"\bet al\.?", "", str(text or "")).strip()
    apa = re.findall(r"([^,;&]+?),\s*((?:[^\W\d_]\.[\s-]*)+)", text)
    if apa:
        return [{"family": f.strip(" &"), "given": g.strip()} for f, g in apa]
    out = []
    for part in re.split(r"\s*;\s*|\s+&\s+", text):
        part = part.strip(" ,.")
        if not part:
            continue
        if "," in part:
            family, given = part.split(",", 1)
            out.append({"family": family.strip(), "given": given.strip()})
        else:
            out.append(name_given_first(part))
    return out


def check_authors(written, record_authors):
    """What differs between a written author list and the record: a surname the
    record does not have, or a first initial that is not the record's. A list
    cut short ("et al.") is fine; the names it does give must be right."""
    known = [a for a in record_authors if a and a.get("family")]
    problems = []
    for i, a in enumerate(parse_written_authors(written)):
        family = plain(a.get("family"))
        same = [k for k in known if plain(k.get("family")) == family or plain(k.get("literal")) == family]
        if not same:
            problems.append(f"\"{a.get('family')}\" is not an author on the record")
            continue
        at_place = known[i] if i < len(known) and known[i] in same else same[0]
        given, real = plain(a.get("given"))[:1], plain(at_place.get("given"))[:1]
        if given and real and given != real:
            problems.append(f"\"{a.get('family')}, {a.get('given')}\" should be \"{author_name(at_place)}\"")
        elif given and not real and not at_place.get("literal"):
            problems.append(f"\"{a.get('family')}, {a.get('given')}\": the record has no given name to confirm this")
    return problems


def alnum(s):
    """Letters and digits only, lower case: "Vol. 40" and "40" differ, "40 " and "40" do not."""
    return re.sub(r"[^0-9a-z]", "", unicodedata.normalize("NFKD", str(s or "")).lower())


def norm_pages(p):
    """Pages as compared: digits and letters only, a range to its two ends."""
    parts = [re.sub(r"[^0-9a-z]", "", x.lower()) for x in re.split(r"[-–—]", str(p or "")) if x.strip()]
    return "-".join(x for x in parts if x)


# "Volume 19", "Vol. 19", "No. 3", "Issue 3" as written = 19 / 3.
LABEL_RE = re.compile(r"^\s*(?:volume|vol|issue|iss|number|num|no|nr)\b\.?\s*", re.I)


def unlabel(s):
    return LABEL_RE.sub("", str(s or "").strip())


def check_reference(written, rec):
    """What differs between a reference as written and its record: authors
    (check_authors), year, volume, issue, pages or article number. A field
    the record lacks is said, never assumed right."""
    problems = []
    if written.get("authors"):
        problems += check_authors(written["authors"], rec.get("authors") or [])
    for field, label in (("year", "year"), ("volume", "volume"), ("issue", "issue")):
        w, r = str(written.get(field) or "").strip(), str(rec.get(field) or "").strip()
        if not w:
            continue
        if not r:
            problems.append(f"{label} \"{w}\": the record has no {label} to confirm it")
        elif alnum(unlabel(w)).lstrip("0") != alnum(unlabel(r)).lstrip("0"):
            problems.append(f"{label} is \"{w}\", the record says \"{r}\"")
    w = str(written.get("pages") or "").strip()
    if w:
        r_pages, r_art = str(rec.get("pages") or ""), str(rec.get("articleNumber") or "")
        if not (r_pages or r_art):
            problems.append(f"pages \"{w}\": the record has no pages or article number to confirm them")
        elif norm_pages(w) not in {norm_pages(r_pages), norm_pages(r_art)} - {""}:
            said = f"pages {r_pages}" if r_pages else ""
            said += (" / " if said and r_art else "") + (f"article {r_art}" if r_art else "")
            problems.append(f"pages are \"{w}\", the record says {said}")
    # "PLOS ONE. https://doi.org/…" must not pass just because a field left out
    # is never compared. When the reference's details are being checked (any
    # field beyond authors), one the record has and the reference lacks is named.
    if any(str(written.get(k) or "").strip() for k in ("year", "volume", "issue", "pages")):
        art = rec.get("articleNumber")
        for field, label, have in (("volume", "volume", rec.get("volume")), ("issue", "issue", rec.get("issue")),
                                   ("pages", "article number" if art and not rec.get("pages") else "pages", rec.get("pages") or art)):
            if have and not str(written.get(field) or "").strip():
                problems.append(f"{label} left out: the record has \"{have}\", and a full reference gives it")
    return problems


def ask_engines(engines, q, limit, lo, hi):
    """Every engine at once, within the deadline. Returns (record lists,
    failures). Daemon threads: one still waiting when the deadline passes does
    not hold the answer back."""
    results = {}

    def work(e):
        try:
            results[e] = ("ok", SEARCH[e](q, limit, lo, hi))
        except Exception as ex:
            results[e] = ("failed", str(ex)[:100] or type(ex).__name__)

    threads = [threading.Thread(target=work, args=(e,), daemon=True) for e in engines]
    for t in threads:
        t.start()
    for t in threads:
        t.join(max(0.0, remaining()))
    lists, failed = [], []
    for e in engines:
        status, value = results.get(e, ("failed", f"no answer within {DEADLINE:g} s"))
        if status == "ok":
            lists.append(value)
        else:
            failed.append(f"{e} ({value})")
    return lists, failed


def save_json(data, out, what, listing):
    """`--json`: the full records go to a file — `--out`, or the chat's
    scratchpad folder — and the compact list is printed with its path."""
    path = out
    if not path:
        folder = os.path.join(tempfile.gettempdir(), "multilo-scratchpad", "literature")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{what}-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, indent=1, ensure_ascii=False))
    print(listing)
    print(f"\nFull records (JSON, {os.path.getsize(path) // 1024} KB): {os.path.abspath(path)} — "
          "Grep or Read only the fields you need; do not read it whole.")


def emit(text, out):
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"Wrote {os.path.abspath(out)}. Read it with Read.")
    else:
        print(text)


# ── download ────────────────────────────────────────────────────────────────

def blocked_ip(ip):
    """Refused: loopback, private
    LANs, link-local and cloud metadata, CGNAT, multicast. Proxy "fake-IP"
    ranges (198.18/15, as VPN apps use) are allowed — they are not a network
    a download could reach into."""
    s = str(ip).lower()
    if ":" in s:
        m = re.search(r"::ffff:(\d+\.\d+\.\d+\.\d+)", s)
        if m:
            return blocked_ip(m.group(1))
        return s in ("::1", "::") or s.startswith(("fe80", "fec0", "fc", "fd"))
    try:
        a, b = [int(x) for x in s.split(".")][:2]
    except ValueError:
        return True
    return (a in (0, 10, 127) or (a == 169 and b == 254) or (a == 172 and 16 <= b <= 31)
            or (a == 192 and b == 168) or (a == 100 and 64 <= b <= 127) or a >= 224)


def public_url(url):
    """Refuse a URL that points inside this machine or its network."""
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        addrs = {info[4][0] for info in socket.getaddrinfo(p.hostname, None)}
    except socket.gaierror:
        return False
    return bool(addrs) and not any(blocked_ip(a) for a in addrs)


class CheckedRedirect(urllib.request.HTTPRedirectHandler):
    """A public URL can redirect into the LAN: check every hop."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_url(newurl):
            raise urllib.error.URLError(f"redirect to a non-public address refused: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# A publisher's site is asked as a browser asks — HTML or a PDF, cookies kept
# across its redirects — by a client that names itself as the APIs above do: a
# "Mozilla/5.0 (compatible…)" name gets a bot check from HAL and others. It
# tries the open locations Unpaywall and OpenAlex know, then the article page's
# `citation_pdf_url` (the Google Scholar tag nearly
# every publisher sets).
PAGE_ACCEPT = "application/pdf,text/html;q=0.9,*/*;q=0.8"
PAGE_TIMEOUT = 20        # one page or PDF, connect + each read
DOWNLOAD_BUDGET = 60     # seconds of trying copies; none is started after it
PAGE_BYTES = 3 << 20     # an article page is read up to this much
PDF_BYTES = 300 << 20


def page_opener():
    import http.cookiejar
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), CheckedRedirect)


def get_page(opener, url):
    """(final URL, content type, body): a PDF whole, a page's first 3 MB. One
    retry on 429/503 when the site says how long to wait (bioRxiv does)."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": PAGE_ACCEPT, "Accept-Language": "en"})
    pace(url)
    for attempt in range(2):
        try:
            with opener.open(req, timeout=PAGE_TIMEOUT) as r:
                head = r.read(65536)
                kind = (r.headers.get("Content-Type") or "").lower()
                is_pdf = b"%PDF" in head[:1024]
                rest = r.read((PDF_BYTES if is_pdf else PAGE_BYTES) - len(head))
                return r.geturl(), kind, head + rest
        except urllib.error.HTTPError as e:
            wait = float(e.headers.get("Retry-After") or 0) if str(e.headers.get("Retry-After") or "").isdigit() else 3.0
            if e.code in (429, 503) and attempt == 0 and wait <= 5:
                time.sleep(wait)
                continue
            raise


def pdf_links(page, base):
    """Where an article page says its PDF is: the `citation_pdf_url` meta tag,
    a `<link rel=alternate type=application/pdf>`, an OJS download link (the
    viewer page OJS journals point `citation_pdf_url` at), a repository's PDF
    file (Zenodo, figshare), and a redirect the page makes by meta refresh or a form field (Elsevier's linkinghub)."""
    text = page[:PAGE_BYTES].decode("utf-8", "replace")
    found = []
    for tag in re.findall(r"<meta\b[^>]*>", text, re.I):
        if re.search(r"""name\s*=\s*["']citation_pdf_url["']""", tag, re.I):
            m = re.search(r"""content\s*=\s*["']([^"']+)["']""", tag, re.I)
            found += [m.group(1)] if m else []
        elif re.search(r"""http-equiv\s*=\s*["']refresh["']""", tag, re.I):
            m = re.search(r"""url\s*=\s*'?([^"'>]+)""", tag, re.I)
            found += [m.group(1)] if m else []
    for tag in re.findall(r"<link\b[^>]*>", text, re.I):
        if re.search(r"application/pdf", tag, re.I) and re.search(r"rel\s*=\s*[\"']?alternate", tag, re.I):
            m = re.search(r"""href\s*=\s*["']([^"']+)["']""", tag, re.I)
            found += [m.group(1)] if m else []
    found += re.findall(r"""href\s*=\s*["']([^"']*/article/download/\d+/\d+[^"']*)["']""", text, re.I)
    found += re.findall(r"""href\s*=\s*["']([^"']*/files/[^"'?]+\.pdf(?:\?download=1)?)["']""", text, re.I)
    found += [urllib.parse.unquote(v) for v in re.findall(r"""name=["']redirectURL["'][^>]*value=["']([^"']+)["']""", text, re.I)]
    out = []
    for u in found:
        u = urllib.parse.urljoin(base, html.unescape(u.strip()))
        if u.startswith(("http://", "https://")) and u not in out:
            out.append(u)
    return out


def pmc_ids(urls):
    """The PMC ids in these links — OpenAlex and Unpaywall write them with and
    without the "PMC" (…/pmc/articles/7480520)."""
    out = []
    for u in urls:
        u = str(u or "")
        m = re.search(r"\bPMC(\d{4,9})\b", u) or re.search(r"(?:ncbi\.nlm\.nih\.gov/pmc|pmc\.ncbi\.nlm\.nih\.gov)/articles/(\d{4,9})\b", u)
        if m and f"PMC{m.group(1)}" not in out:
            out.append(f"PMC{m.group(1)}")
    return out


def pmc_pdf(pmcid):
    """PubMed Central's open-access copy from NCBI's own article dataset on
    AWS (PMC's web pages answer scripts with a bot check): the newest version's
    PDF. None when the article is not in the open subset."""
    try:
        listing = get(f"https://pmc-oa-opendata.s3.amazonaws.com/?list-type=2&prefix={pmcid}.&delimiter=/",
                      accept="application/xml")
    except Exception:
        return None
    versions = re.findall(rf"<Prefix>({pmcid}\.(\d+))/</Prefix>", listing)
    if not versions:
        return None
    key = max(versions, key=lambda v: int(v[1]))[0]
    return f"https://pmc-oa-opendata.s3.amazonaws.com/{key}/{key}.pdf"


def open_pdf_urls(raw, rec):
    """Every place an open copy may be, best first: arXiv; the PDF links
    Unpaywall and OpenAlex know; PubMed Central's copy; then the article pages
    (theirs and the DOI's), whose `citation_pdf_url` is read when one is
    fetched."""
    pdfs, pages, pmcids = [], [], []
    kind, ident = detect(raw)
    if kind == "arxiv" or rec.get("arxivId"):
        bare = re.sub(r"v\d+$", "", rec.get("arxivId") or ident)
        pdfs.append(f"https://arxiv.org/pdf/{bare}")
    doi = rec.get("doi") or (clean_doi(ident) if kind == "doi" else "")
    if doi:
        try:
            u = get_json(f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi)}?email={urllib.parse.quote(UNPAYWALL_EMAIL)}")
            for loc in [u.get("best_oa_location") or {}] + list(u.get("oa_locations") or []):
                pdfs.append(loc.get("url_for_pdf"))
                pages.append(loc.get("url_for_landing_page") or loc.get("url"))
        except Exception:
            pass
        w = openalex_work(doi) or {}
        for loc in [w.get("best_oa_location") or {}, w.get("primary_location") or {}] + list(w.get("locations") or []):
            if loc.get("is_oa") is False:
                continue
            pdfs.append(loc.get("pdf_url"))
            pages.append(loc.get("landing_page_url"))
        pmcids.append((w.get("ids") or {}).get("pmcid"))
    if rec.get("pdfUrl"):
        pdfs.append(rec["pdfUrl"])
    pmc = [x for x in (pmc_pdf(p) for p in pmc_ids(pmcids + pdfs + pages)[:2]) if x][:1]
    if doi:
        pages.append(f"https://doi.org/{urllib.parse.quote(doi, safe='/')}")
    out = []
    for u in pdfs + pmc + pages:
        if u and u not in out:
            out.append(u)
    return out


def safe_name(rec):
    first = (rec["authors"][0].get("family") if rec.get("authors") else "") or "Unknown"
    title = re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", "", rec.get("title", "")))[:70].strip() or "paper"
    name = f"{first} {rec.get('year') or 'n.d.'} - {title}"
    return re.sub(r"[^\w .,-]", "", name).strip() + ".pdf"


def library_dir():
    """The project library folder as it is on disk: `library`, or
    `Library` where only that exists — a scaffolded project on a
    case-sensitive file system, where the two are different folders and Multilo
    indexes the one that exists. On macOS and Windows they are the same."""
    if os.path.isdir("library"):
        return "library"
    if os.path.isdir("Library"):
        return "Library"
    # Neither yet (a project made without "Create Library and Results
    # folders"): create it as the app does, `Library` (Multilo reaches it as
    # `library` where the disk ignores case, and finds `Library` where not).
    return "Library"


def results_dir():
    """Results/ as it is on disk (any case), else `Results`, as the app names it."""
    for name in ("Results", "results"):
        if os.path.isdir(name):
            return name
    return "Results"


def landing_url(rec):
    return f"https://doi.org/{rec['doi']}" if rec.get("doi") else (rec.get("url") or "")


def fetch_open_pdf(urls, dest, budget=None):
    """Try these open locations in order, following an article page to its PDF
    link, until one gives a PDF, saved to `dest` (temp file + rename). Only
    public addresses, every redirect checked. {"ok", "kb", "tried", "refused"}:
    `refused` is the first URL that answered 401/403/429 (a site that refuses
    scripts). Also used by the systematic-review skill's `retrieve`."""
    budget = DOWNLOAD_BUDGET if budget is None else budget
    opener, started = page_opener(), time.monotonic()
    queue, seen, tried, refused = list(urls), set(), [], None
    while queue and time.monotonic() - started < budget:
        u = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        if not public_url(u):
            tried.append(f"{u} (not a public address)")
            continue
        try:
            final, kind, data = get_page(opener, u)
        except Exception as e:
            if not refused and getattr(e, "code", 0) in (401, 403, 429):
                refused = u
            tried.append(f"{u} ({str(e)[:80] or type(e).__name__})")
            continue
        if b"%PDF" in data[:1024]:
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            with open(dest + ".part", "wb") as f:
                f.write(data[data.index(b"%PDF"):])
            os.replace(dest + ".part", dest)
            return {"ok": True, "kb": len(data) // 1024, "tried": tried, "refused": refused}
        links = [x for x in pdf_links(data, final) if x not in seen] if "html" in kind or data.lstrip()[:1] == b"<" else []
        queue[:0] = links
        tried.append(f"{u} (" + (f"an article page; its PDF link is next" if links else "an article page without a PDF link") + ")")
    if queue:
        tried.append(f"{len(queue)} more not tried: {budget} s of trying is the limit")
    return {"ok": False, "kb": 0, "tried": tried, "refused": refused}


def download(raw, folder):
    try:
        rec = fetch(raw)
    except Exception as e:
        print(f"FAILED: could not look up {raw} ({str(e)[:100] or type(e).__name__}). Try again in a minute.")
        return 1
    if not rec:
        print(f"FAILED: {raw} was not found (DOI, arXiv id or PMID expected).")
        return 1
    urls = open_pdf_urls(raw, rec)
    if not urls:
        print(f"NO OPEN PDF: no open-access copy of \"{rec['title']}\" is known (Unpaywall, OpenAlex, arXiv). "
              "Do not look for one elsewhere; tell the user, who may have institutional access.")
        return 1
    dest = os.path.join(folder, safe_name(rec))
    if os.path.exists(dest):
        print(f"ALREADY IN LIBRARY: {os.path.abspath(dest)}")
        return 0
    got = fetch_open_pdf(urls, dest)
    if got["ok"]:
        print(f"DOWNLOADED {got['kb']} KB → {os.path.abspath(dest)}\n  {rec['title']} ({rec.get('year', '')})\n"
              "  Multilo indexes the project library; it shows up in the library and in librarySearch shortly.")
        return 0
    tried, refused = got["tried"], got["refused"]
    print("NO PDF DOWNLOADED. Tried:\n  " + "\n  ".join(tried))
    # The in-app browser is a browser the publisher serves, and a PDF it
    # downloads goes into the project library.
    target = refused or landing_url(rec)
    print(f"\n\"{rec['title']}\" is open access, but "
          + ("its site refuses downloads that do not come from a web browser. " if refused
             else "no copy could be fetched automatically. ")
          + f"Open {target} with openBrowserPage: Multilo's browser saves a PDF it downloads into the project "
          "library, and the page's Recent events say where. If the site shows a browser check or CAPTCHA, ask the "
          "user to complete it in that page — never solve it yourself. Do not look for a copy elsewhere.")
    return 1


# ── commands ────────────────────────────────────────────────────────────────


def year_coverage(recs, lo, hi):
    """Which years the results cover, next to the years asked for, so a list
    that only reaches part of the range says so (and the model searches again)."""
    years = sorted(int(r["year"]) for r in recs if str(r.get("year") or "").isdigit())
    if not years:
        return []
    per = {}
    for y in years:
        per[y] = per.get(y, 0) + 1
    line = "Years in these results: " + ", ".join(f"{y} ({c})" for y, c in sorted(per.items())) + "."
    if lo or hi:
        if (lo and not is_year(lo)) or (hi and not is_year(hi)):
            line = f"Dates asked: {lo or 'any'} to {hi or 'now'}. " + line
        else:
            line = f"Years asked: {lo or 'any'}-{hi or 'now'}. " + line
        want = set(range(int(str(lo)[:4]), int(str(hi)[:4]) + 1)) if lo and hi else set()
        gaps = sorted(want - set(per))
        if gaps:
            line += (f" No results from {', '.join(map(str, gaps))}: search those years on their own "
                     "(--from Y --to Y) or raise --limit before saying the list covers the range.")
    return [line]

VALUED = {"--limit", "--sources", "--from", "--to", "--last", "--out", "--dir", "--append", "--min-if", "--max-if", "--sort", "--file",
          "--affiliation", "--orcid", "--id", "--status"}


def opt(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default



# ── table: a big, ranked paper list as a spreadsheet ─────────────────────────
#
# A request for "an excel sheet with up to 5000 research articles" cannot be
# met by `search`, a ranked sample of about 10 per engine. `table` pulls up
# to --limit records from PubMed, Europe PMC and OpenAlex (through Multilo's
# access, or the user's own key), removes duplicates, ranks them against the
# question, and writes an .xlsx the editor opens. It never cuts the list down
# by hand: the count found is the count given.

REVIEW_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "systematic-review", "scripts", "review.py")
TABLE_SOURCES = ("pubmed", "europepmc", "openalex")
TABLE_MAX = 5000
STOPWORDS = set("a an and are as at be by for from in into is of on or the their this to with without what which how does do "
                "effect effects study studies review".split())


def review_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("multilo_review", REVIEW_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def terms_of(q):
    return [t for t in re.findall(r"[a-z0-9][a-z0-9-]+", q.lower()) if t not in STOPWORDS and len(t) > 1]


def rank_bm25(recs, q):
    """BM25 over title (counted twice) and abstract against the question's
    words, plus a little for being found by more than one database. A guide
    to order, not a judgement of relevance."""
    qt = terms_of(q)
    docs = []
    for r in recs:
        words = re.findall(r"[a-z0-9][a-z0-9-]+", f"{r.get('title') or ''} {r.get('title') or ''} {r.get('abstract') or ''}".lower())
        docs.append(words)
    n = len(docs) or 1
    avg = sum(len(d) for d in docs) / n or 1
    df = {t: sum(1 for d in docs if t in set(d)) for t in qt}
    for r, d in zip(recs, docs):
        tf = {}
        for w in d:
            if w in df:
                tf[w] = tf.get(w, 0) + 1
        score = 0.0
        for t in qt:
            if tf.get(t):
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(d) / avg))
        r["relevance"] = round(score + 0.5 * (len(r.get("foundIn") or []) - 1), 3)
    return sorted(recs, key=lambda r: (-r["relevance"], -(int(r.get("year") or 0))))


def cmd_table(args, positional):
    if not positional:
        print('usage: literature.py table "QUERY" [--from Y --to Y | --last N] [--limit 1000] [--sources pubmed,europepmc,openalex] [--out FILE.xlsx]')
        return 2
    q = positional[0]
    limit = max(1, min(TABLE_MAX, int(opt(args, "--limit", 1000))))
    sources = [x.strip() for x in opt(args, "--sources", ",".join(TABLE_SOURCES)).split(",") if x.strip()]
    if any(x not in TABLE_SOURCES for x in sources):
        print(f"--sources: choose from {', '.join(TABLE_SOURCES)}")
        return 2
    lo, hi = opt(args, "--from"), opt(args, "--to")
    if opt(args, "--last"):
        n = opt(args, "--last")
        if not str(n).isdigit() or int(n) < 1:
            print("--last needs a number of years, e.g. --last 5 (table takes years; for days use search --last 7d)")
            return 2
        hi = str(time.localtime().tm_year)
        lo = str(int(hi) - int(n) + 1)
    if any(v and not re.match(r"^\d{4}$", str(v)) for v in (lo, hi)):
        print("table takes years for --from/--to (e.g. 2015); for a range of days use search --from 2026-11-01")
        return 2
    if not os.path.exists(REVIEW_SCRIPT):
        print("FAILED: the systematic-review skill's search code is missing.")
        return 1
    R = review_module()

    class SourceFailed(Exception):
        pass

    def refuse(msg):
        raise SourceFailed(msg)
    # review.py's fail() prints and exits; here one database failing must name
    # its reason and leave the others to answer.
    R.fail = refuse
    found, failed, totals = {}, [], {}
    for src in sources:
        fn = {"pubmed": R.search_pubmed, "europepmc": R.search_europepmc, "openalex": R.search_openalex}[src]
        try:
            recs, total = fn(q, lo, hi, cap=limit)
        except SourceFailed as e:
            failed.append(f"{R.SOURCE_NAMES[src]}: {str(e)[:220]}")
            continue
        except Exception as e:
            failed.append(f"{R.SOURCE_NAMES[src]}: {str(e)[:120] or type(e).__name__}")
            continue
        totals[R.SOURCE_NAMES[src]] = total
        for r in recs:
            key = r.get("doi") or ("pmid:" + r["pmid"] if r.get("pmid") else "t:" + R.norm_title(r.get("title")))
            if not key or key == "t:":
                continue
            if key in found:
                have = found[key]
                have["foundIn"].append(R.SOURCE_NAMES[src])
                for k in ("abstract", "journal", "year", "pmid", "doi"):
                    if not have.get(k) and r.get(k):
                        have[k] = r[k]
                if len(r.get("authors") or []) > len(have.get("authors") or []):
                    have["authors"] = r["authors"]
            else:
                found[key] = dict(r, foundIn=[R.SOURCE_NAMES[src]])
    # A record can carry a DOI from one database and only a PMID from another.
    by_pmid = {}
    for k, r in list(found.items()):
        if r.get("pmid"):
            if r["pmid"] in by_pmid and by_pmid[r["pmid"]] is not r:
                keep = by_pmid[r["pmid"]]
                keep["foundIn"] = sorted(set(keep["foundIn"] + r["foundIn"]))
                del found[k]
            else:
                by_pmid[r["pmid"]] = r
    recs = list(found.values())
    if lo or hi:
        recs = [r for r in recs if not r.get("year") or (int(lo or 0) <= int(r["year"]) <= int(hi or 9999))]
    if not recs:
        print("FAILED: nothing found" + (f" ({'; '.join(failed)})" if failed else "") + ". Try other words.")
        return 1
    ranked = rank_bm25(recs, q)[:limit]
    slug = re.sub(r"[^a-z0-9]+", "-", q.lower()).strip("-")[:50] or "papers"
    # Results/ is where generated outputs go; made on first use when the
    # project was created without it (never a loose file in the project root).
    out = opt(args, "--out") or os.path.join(results_dir(), f"papers-{slug}{f'-{lo}-{hi}' if lo or hi else ''}.xlsx")
    if not out.lower().endswith(".xlsx"):
        out += ".xlsx"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    rows = [["Rank", "Title", "Authors", "Year", "Journal", "Link", "Abstract", "Found in", "Relevance"]]
    for i, r in enumerate(ranked, 1):
        au = r.get("authors") or []
        rows.append([i, r.get("title"), "; ".join(au[:10]) + ("; et al." if len(au) > 10 else ""), r.get("year") or "", r.get("journal") or "",
                     R.doi_link(r), r.get("abstract") or "(no abstract in the databases)", ", ".join(r["foundIn"]), r["relevance"]])
    years = sorted({int(r["year"]) for r in ranked if str(r.get("year") or "").isdigit()})
    about = [["About this list"], [f"Question: {q}"], [f"Years: {lo or 'any'} to {hi or 'now'}"],
             [f"Searched {time.strftime('%Y-%m-%d')}: " + "; ".join(f"{k} reported {v}" for k, v in totals.items())],
             [f"{len(recs)} unique records after removing duplicates; the {len(ranked)} best matches are listed."],
             ["Ranked by how well the title and abstract match the question's words (BM25), plus a little for being in more than one "
              "database. A guide to order, not a judgement: read before you rely on it."],
             ["Not screened. For a systematic review, use the systematic-review skill: it searches every record and screens them."]]
    if failed:
        about.append(["Not searched: " + "; ".join(failed)])
    R.write_xlsx(out, [("Papers", rows), ("About", about)])
    # The same list as a .papertable, which Multilo opens as a table tab beside
    # the chat (filter, abstracts, CSV/BibTeX/RIS export). Kept under .multilo/
    # so the user's folders hold only the sheet they asked for. The BM25 score
    # is not put in `relevance`: that column means a 0-100 relevance-model
    # score, and this is only an ordering.
    table = os.path.join(".multilo", "papertables", f"papers-{slug}.papertable")
    try:
        os.makedirs(os.path.dirname(table), exist_ok=True)
        trows = []
        for r in ranked:
            au = r.get("authors") or []
            trows.append({"title": r.get("title") or "", "authors": "; ".join(au[:10]) + ("; et al." if len(au) > 10 else ""),
                          "year": str(r.get("year") or ""), "venue": r.get("journal") or "", "doi": r.get("doi") or "",
                          "pmid": r.get("pmid") or "", "url": R.doi_link(r) or "", "abstract": r.get("abstract") or "",
                          "foundBySources": list(r.get("foundIn") or []), "via": "literature"})
        with open(table + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"version": 1, "query": q, "createdAt": int(time.time() * 1000), "rows": trows}, f, ensure_ascii=False, indent=1)
        os.replace(table + ".tmp", table)
        table = os.path.abspath(table)
    except OSError:
        table = None
    per_year = {y: sum(1 for r in ranked if str(r.get("year")) == str(y)) for y in years}
    gaps = [y for y in range(int(lo), int(hi) + 1) if y not in per_year] if lo and hi else []
    print(json.dumps({"file": out, "found": len(recs), "listed": len(ranked), "reported": totals, "notSearched": failed,
                      "years": per_year, "noResultsFrom": gaps, "top": [f"{r.get('year') or ''} {r.get('title')}"[:140] for r in ranked[:10]],
                      **({"table": table} if table else {}),
                      "say": "Give the real counts: found, listed, per database. Do not trim the list by hand; the sheet is the answer."
                             + (" End your answer with the table path on its own line, so it opens as a table beside the chat." if table else "")},
                     indent=1, ensure_ascii=False))
    return 0


# ── author: a researcher's publications ─────────────────────────────────────

# OpenAlex is the only source of a researcher's list: when it refuses, a
# keyword search cannot stand in (it finds papers ABOUT the name, misses
# others, and costs far more), so the answer says the list is unavailable.
OPENALEX_SPENT = ("FAILED: OpenAlex refused (its free daily allowance on this network is used up). A researcher's "
                  "publication list comes only from OpenAlex: tell the user it is unavailable right now and to try "
                  "again later or open their ORCID or Google Scholar profile. Do not rebuild it from keyword searches.")

def author_line(a):
    inst = [i.get("display_name") for i in (a.get("last_known_institutions") or []) if i.get("display_name")]
    orcid = re.sub(r"^https?://orcid.org/", "", str(a.get("orcid") or ""))
    aid = re.sub(r"^https?://openalex.org/", "", str(a.get("id") or ""))
    return (f"{a.get('display_name')} — {', '.join(inst[:2]) or 'institution not known'}; "
            f"{a.get('works_count', 0)} works, cited {a.get('cited_by_count', 0)}"
            + (f"; ORCID {orcid}" if orcid else "") + f"  [--id {aid}]")


NO_REBUILD = "Do not rebuild the list from keyword searches."
OPENALEX_REFUSED = (401, 403, 409, 429)   # keyless OpenAlex: this network's free allowance is used up


def choose_author(found, name, aff):
    """(person, past, 0) for one clear person. Otherwise prints NOT FOUND or a
    short list to choose from and returns (None, "", exit code): never merges two people."""
    past = ""
    if aff:
        def now(a):
            return " ".join(i.get("display_name") or "" for i in a.get("last_known_institutions") or []).lower()

        def ever(a):
            return " ".join(((x.get("institution") or {}).get("display_name") or "") for x in a.get("affiliations") or []).lower()
        # Where they are now first; anywhere they have been only when no one is there now.
        current = [a for a in found if aff in now(a)]
        past = "" if current else f" (\"{aff}\" is a past affiliation, not a current one: say so)"
        found = current or [a for a in found if aff in ever(a)]
    if not found:
        print(f"NOT FOUND: no author matching \"{name}\"" + (f" at \"{aff}\"" if aff else "") + " in OpenAlex.")
        return None, "", 1
    top = found[0]
    close = [a for a in found[1:4] if (a.get("works_count") or 0) >= 0.25 * (top.get("works_count") or 1)]
    if aff:
        close = found[1:4]
    if close:
        print(f"{len(found)} people match \"{name}\"" + (f" at \"{aff}\"" if aff else "")
              + ". Pick one with --id (or narrow with --affiliation / --orcid), and say which you chose:")
        for a in [top] + close:
            print("  - " + author_line(a))
        return None, "", 0
    return top, past, 0


def author_head(person, past, works, total, sort, lo, hi, cut_short, via=""):
    return [f"{author_line(person)}{past}",
            f"{len(works)} of {total if total is not None else '?'} work(s) listed, {'most cited' if sort.startswith('cited') else 'newest'} first"
            + (f", {lo or '…'} to {hi or '…'}" if lo or hi else "") + "." + via
            + (" Raise --limit for more." if total and total > len(works) and not cut_short else "") + cut_short
            + " OpenAlex groups a person's papers by name and institution: say if one looks like someone else's."]


def author_done(person, works, head, args, as_json, out):
    add_impact_factors(works)
    for w in works:
        w["foundBy"] = ["openalex"]
    listing = listing_of(head, works, "--abstracts" in args)
    if as_json:
        save_json({"author": person, "results": works}, out, "author", listing)
        return 0
    emit(listing, out)
    return 0


def cmd_author(args, positional, as_json, out):
    name = positional[0] if positional else ""
    orcid, aid, aff = opt(args, "--orcid"), opt(args, "--id"), (opt(args, "--affiliation") or "").lower()
    if not (name or orcid or aid) or "--help" in args or "-h" in args:
        print('usage: literature.py author "NAME" [--affiliation TEXT | --orcid 0000-0000-0000-0000 | --id A123] '
              '[--from Y --to Y | --last N] [--sort recent|cited] [--limit 50] [--json] [--out FILE]')
        return 2
    lo, hi, bad = date_range(args)
    if bad:
        print(bad)
        return 2
    limit = max(1, min(1000, int(opt(args, "--limit", 50))))
    sort = "cited_by_count:desc" if opt(args, "--sort") == "cited" else "publication_date:desc"
    SHOW_DATES["on"] = bool((lo and not is_year(lo)) or (hi and not is_year(hi)))
    # An id or ORCID as typed or pasted (a profile URL, lower case): the bare id.
    a_id = re.search(r"A\d{3,12}", aid or "", re.I)
    o_id = re.search(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", orcid or "", re.I)
    key = ((a_id.group(0).upper() if a_id else aid.strip()) if aid
           else "orcid:" + (o_id.group(0).upper() if o_id else orcid.strip()) if orcid else "")
    mail = f"mailto={urllib.parse.quote(CONTACT)}"
    past = ""
    try:
        if key:
            person = get_json(f"https://api.openalex.org/authors/{urllib.parse.quote(key)}?{mail}")
        else:
            found = get_json(f"https://api.openalex.org/authors?search={urllib.parse.quote(name)}&per-page=15&{mail}").get("results") or []
            person, past, rc = choose_author(found, name, aff)
            if not person:
                return rc
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            print(f"NOT FOUND: OpenAlex has no author {aid or orcid or name}. Check the id, or search by name.")
            return 1
        if e.code in OPENALEX_REFUSED and scholar_relay():
            return author_via_relay(args, as_json, out, name, aff, key, None, "", lo, hi, sort, limit)
        print(OPENALEX_SPENT if e.code in OPENALEX_REFUSED else
              f"FAILED: could not look up the author (HTTP {e.code}). Try again in a minute.")
        return 1
    except Exception as e:
        print(f"FAILED: could not look up the author ({str(e)[:100] or type(e).__name__}). Try again in a minute.")
        return 1
    pid = re.sub(r"^https?://openalex.org/", "", str(person.get("id") or ""))
    flt = [f"author.id:{pid}"]
    if (lo and not is_year(lo)) or (hi and not is_year(hi)):
        flt += ([f"from_publication_date:{full_date(lo):%Y-%m-%d}"] if lo else []) + ([f"to_publication_date:{full_date(hi, True):%Y-%m-%d}"] if hi else [])
    elif years_filter(lo, hi):
        flt.append(f"publication_year:{years_filter(lo, hi)}")
    # Page numbers, not a cursor: OpenAlex now asks for an API key to page
    # by cursor, while page=N answers keyless for the first 10,000 results.
    works, total, cut_short, n = [], None, "", 1
    per = min(200, limit)   # one page size throughout: page N starts at (N-1)·per
    try:
        while len(works) < limit:
            page = get_json(f"https://api.openalex.org/works?filter={','.join(flt)}&sort={sort}"
                            f"&per-page={per}&page={n}&{mail}")
            total = (page.get("meta") or {}).get("count", total)
            got = page.get("results") or []
            works += [openalex_record(w) for w in got]
            if len(got) < per:
                break
            n += 1
    except Exception as e:
        if not works and getattr(e, "code", 0) in OPENALEX_REFUSED and scholar_relay() and re.match(r"^A\d+$", pid):
            return author_via_relay(args, as_json, out, name, aff, pid, person, past, lo, hi, sort, limit)
        if not works:
            print(OPENALEX_SPENT if getattr(e, "code", 0) in OPENALEX_REFUSED else
                  f"FAILED: could not list the works ({str(e)[:100] or type(e).__name__}). Try again in a minute.")
            return 1
        cut_short = f" OpenAlex stopped answering after {len(works)} ({str(e)[:60] or type(e).__name__}): the list is incomplete; say so."
    works = works[:limit]
    return author_done(person, works, author_head(person, past, works, total, sort, lo, hi, cut_short), args, as_json, out)


def author_via_relay(args, as_json, out, name, aff, key, person, past, lo, hi, sort, limit):
    """The same list through Multilo's OpenAlex access when this network's free
    allowance is spent: the same people to choose from,
    then one person's works page by page."""
    works, total, cut_short = [], None, ""
    try:
        if not key:
            found = relay_post({"source": "openalex-author", "search": name}).get("authors") or []
            person, past, rc = choose_author(found, name, aff)
            if not person:
                return rc
            key = re.sub(r"^https?://openalex.org/", "", str(person.get("id") or ""))
        day = (lo and not is_year(lo)) or (hi and not is_year(hi))
        frm = (f"{full_date(lo):%Y-%m-%d}" if day else lo) if lo else None
        to = (f"{full_date(hi, True):%Y-%m-%d}" if day else hi) if hi else None
        cursor = "*"
        while len(works) < limit and cursor:
            try:
                page = relay_post({"source": "openalex-author", "author": key, "sort": "cited" if sort.startswith("cited") else "recent",
                                   "from": frm, "to": to, "cursor": cursor, "perPage": min(200, limit - len(works))})
            except Exception as e:   # a later page: keep what was listed
                if not works:
                    raise
                cut_short = f" OpenAlex stopped answering after {len(works)} ({str(e)[:60] or type(e).__name__}): the list is incomplete; say so."
                break
            person = page.get("author") or person
            total = (page.get("meta") or {}).get("count", total)
            got = page.get("results") or []
            works += [openalex_record(w) for w in got]
            cursor = (page.get("meta") or {}).get("next_cursor") if got else None
    except RelayError as e:
        if e.kind == "unknown_source":
            print(OPENALEX_SPENT)   # a server without this request kind
        elif e.code == 404:
            print(f"NOT FOUND: OpenAlex has no author {key or name}. Check the id, or search by name.")
        elif e.code == 401:
            print("FAILED: OpenAlex's free allowance on this network is used up, and the app's sign-in for searching has ended. "
                  "Try again in a minute (the app renews it).")
        else:
            print(f"FAILED: the researcher's list through the app's OpenAlex access: {e} {NO_REBUILD}")
        return 1
    except Exception as e:
        print(f"FAILED: could not list the works ({str(e)[:100] or type(e).__name__}). Try again in a minute. {NO_REBUILD}")
        return 1
    works = works[:limit]
    via = " Listed through Multilo's OpenAlex access (this network's free allowance is used up)."
    return author_done(person or {}, works, author_head(person or {}, past, works, total, sort, lo, hi, cut_short, via), args, as_json, out)


# ── trials: ClinicalTrials.gov ──────────────────────────────────────────────

CTGOV = "https://clinicaltrials.gov/api/v2/studies"


def trial_record(st):
    p = st.get("protocolSection") or {}
    ident, status, design = p.get("identificationModule") or {}, p.get("statusModule") or {}, p.get("designModule") or {}
    nct = ident.get("nctId") or ""
    return {"nctId": nct, "title": ident.get("briefTitle") or ident.get("officialTitle") or "",
            "status": status.get("overallStatus") or "", "start": (status.get("startDateStruct") or {}).get("date") or "",
            "completion": (status.get("completionDateStruct") or {}).get("date") or "",
            "phases": design.get("phases") or [], "studyType": design.get("studyType") or "",
            "enrollment": (design.get("enrollmentInfo") or {}).get("count"),
            "conditions": (p.get("conditionsModule") or {}).get("conditions") or [],
            "sponsor": ((p.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name") or "",
            "hasResults": bool(st.get("hasResults")), "url": f"https://clinicaltrials.gov/study/{nct}"}


def cmd_trials(args, positional, as_json, out):
    if not positional or "--help" in args or "-h" in args:
        print('usage: literature.py trials "QUERY" [--status recruiting|completed|active_not_recruiting|terminated|…] '
              '[--from Y --to Y | --last N] [--limit 20] [--json] [--out FILE]')
        return 2
    q = positional[0]
    limit = max(1, min(1000, int(opt(args, "--limit", 20))))
    lo, hi, bad = date_range(args)
    if bad:
        print(bad)
        return 2
    params = {"query.term": q, "pageSize": str(min(100, limit)), "format": "json", "countTotal": "true"}
    if opt(args, "--status"):
        params["filter.overallStatus"] = ",".join(re.sub(r"[\s-]+", "_", x.strip()).upper() for x in opt(args, "--status").split(",") if x.strip())
    if lo or hi:
        params["filter.advanced"] = "AREA[StartDate]RANGE[" + (f"{full_date(lo):%Y-%m-%d}" if lo else "MIN") + "," + (f"{full_date(hi, True):%Y-%m-%d}" if hi else "MAX") + "]"
    trials, total, token = [], None, None
    try:
        while len(trials) < limit:
            url = CTGOV + "?" + urllib.parse.urlencode({**params, **({"pageToken": token} if token else {})})
            page = get_json(url)
            if total is None:
                total = page.get("totalCount")
            trials += [trial_record(x) for x in page.get("studies") or []]
            token = page.get("nextPageToken")
            if not token or not page.get("studies"):
                break
    except urllib.error.HTTPError as e:
        if not trials and e.code == 400:
            print("BAD REQUEST: ClinicalTrials.gov refused the query or --status. Statuses: recruiting, not_yet_recruiting, "
                  "active_not_recruiting, enrolling_by_invitation, completed, suspended, terminated, withdrawn, unknown.")
            return 2
        if not trials:
            print(f"FAILED: ClinicalTrials.gov did not answer (HTTP {e.code}). Try again in a minute.")
            return 1
    except Exception as e:
        if not trials:
            print(f"FAILED: ClinicalTrials.gov did not answer ({str(e)[:100] or type(e).__name__}). Try again in a minute.")
            return 1
    trials = trials[:limit]
    lines = [f"{len(trials)} of {total if total is not None else '?'} registered trial(s) for \"{q}\" on ClinicalTrials.gov"
             + (f", started {lo or '…'} to {hi or '…'}" if lo or hi else "") + ". A registration is a plan, not a result: "
             "cite published results, and say when a trial has none."]
    for i, t in enumerate(trials, 1):
        meta = [t["status"].replace("_", " ").lower(), "/".join(x.replace("EARLY_PHASE", "early phase ").replace("PHASE", "phase ") for x in t["phases"] if x != "NA"),
                f"n={t['enrollment']}" if t["enrollment"] else "", f"started {t['start']}" if t["start"] else "",
                "results posted" if t["hasResults"] else ""]
        lines.append(f"{i}. {t['title']}\n   {t['nctId']} — {'; '.join(x for x in meta if x)}"
                     + (f"\n   {', '.join(t['conditions'][:4])}" if t["conditions"] else "")
                     + (f" — sponsor {t['sponsor']}" if t["sponsor"] else "") + f"\n   {t['url']}")
    listing = "\n".join(lines)
    if as_json:
        save_json({"query": q, "total": total, "results": trials}, out, "trials", listing)
        return 0
    emit(listing, out)
    return 0


# ── report: the answer's paper table ────────────────────────────────────────

REPORT_DESIGN, REPORT_FINDING = "‹design›", "‹finding›"


def md_cell(text):
    """One Markdown table cell: no pipes or line breaks to break the row, no
    stray emphasis or link brackets from a title or name."""
    t = re.sub(r"\s+", " ", str(text or "")).strip().rstrip("\\").strip()
    t = re.sub(r"([\\*_`|])", r"\\\1", t)
    return t.replace("[", "(").replace("]", ")")


def md_url(url):
    """A link target that cannot end the link or split the row early."""
    return re.sub(r"[|() <>]", lambda m: "%{:02X}".format(ord(m.group(0))), str(url or "").strip())


def report_table(recs, dates=False):
    """The fixed part of the answer's table, built from the records, so the
    headings, journal, year and citation count are the same every time. Only
    the two judgement cells are left for the writer (‹design›, ‹finding›).
    A column most rows cannot fill is left out and said so."""
    n = len(recs)
    has_abs = sum(1 for r in recs if r.get("abstract"))
    # A count is known when the paper was looked up by DOI (Crossref and
    # OpenAlex carry one, 0 included); arXiv ids and PMIDs never do.
    has_cited = sum(1 for r in recs if r.get("countKnown"))
    with_design = has_abs * 2 >= n
    with_cited = has_cited * 2 >= n
    head = ["Paper", "Journal", "Year"] + (["Design, N"] if with_design else []) + ["Key finding"] + (["Cited"] if with_cited else [])
    rows = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in recs:
        fam = [a.get("family") or a.get("literal") for a in r.get("authors") or [] if a.get("family") or a.get("literal")]
        who = (f"{fam[0]} et al." if len(fam) > 1 else fam[0]) if fam else ""
        title = md_cell(r.get("title"))
        url = md_url(r.get("url") or (f"https://doi.org/{r['doi']}" if r.get("doi") else ""))
        paper = (f"[{title}]({url})" if url else title) + (f", {md_cell(who)}" if who else "")
        venue = md_cell(r.get("container"))
        kind = source_kind(r) if r.get("type") else ""
        if "preprint" in kind or r.get("arxivId") and venue.lower() in ("", "arxiv"):
            venue = f"{venue} (preprint)" if venue else ("arXiv (preprint)" if r.get("arxivId") else "Preprint")
        if retraction_of(r):
            venue = f"{venue} — RETRACTED" if venue else "RETRACTED"
        when = (r.get("date") if dates and r.get("date") else r.get("year")) or "—"
        cells = [paper, venue or "—", md_cell(when)]
        if with_design:
            cells.append(REPORT_DESIGN if r.get("abstract") else "—")
        cells.append(REPORT_FINDING)
        if with_cited:
            cells.append(str(int(r.get("citedByCount") or 0)) if r.get("countKnown") else "—")
        rows.append("| " + " | ".join(cells) + " |")
    notes = []
    if not with_design:
        notes.append(f"Design, N left out: abstracts for {has_abs} of {n} papers.")
    if not with_cited:
        notes.append(f"Cited left out: citation counts for {has_cited} of {n} papers.")
    return "\n".join(rows), notes


def cmd_report(args, positional):
    if not positional:
        print('usage: literature.py report ID [ID …] [--dates]   the papers you are reporting, in your order')
        return 2
    # The same paper given twice (a DOI and its doi.org link) is one row.
    ids, seen, repeated = [], set(), []
    for ident in positional:
        kind, key = detect(ident)
        key = (kind, clean_doi(key) if kind == "doi" else str(key or ident).strip().lower())
        if key in seen:
            repeated.append(ident)
            continue
        seen.add(key)
        ids.append(ident)
    over = len(ids) > 40
    ids = ids[:40]
    found, missing = {}, []

    def one(ident):
        try:
            rec = fetch(ident)
            if rec:
                rec["countKnown"] = detect(ident)[0] == "doi"
            return ident, rec, None
        except Exception as e:
            return ident, None, str(e)[:80] or type(e).__name__
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for ident, rec, err in pool.map(one, ids):
            if rec:
                found[ident] = rec
            else:
                missing.append(f"{ident} ({'failed: ' + err if err else 'not found'})")
    recs = [found[i] for i in ids if i in found]
    if not recs:
        print("NOT FOUND: none of these could be looked up: " + "; ".join(missing))
        return 1
    table, notes = report_table(recs, dates="--dates" in args)
    out = [f"The table for {len(recs)} paper(s). Put it in your answer as printed, after your two or three "
           f"sentences, and replace each {REPORT_DESIGN} and {REPORT_FINDING} with your words from that paper's "
           "abstract below (Design, N: the study type and sample size; Key finding: one sentence, with its number). "
           "Keep the headings and every other cell. A field the user asked about goes in a column after these.",
           *notes, "", table, "", "Abstracts:"]
    for i, r in enumerate(recs, 1):
        a = re.sub(r"\s+", " ", r.get("abstract") or "").strip()
        out.append(f"{i}. {r.get('title')}: " + (a[:900] + ("…" if len(a) > 900 else "") if a else
                   f"no abstract in any open source. Write {REPORT_FINDING} from the title only if it states a finding; otherwise —."))
    if over:
        out.append("Only the first 40 papers are in the table.")
    if repeated:
        out.append("Given twice, shown once: " + "; ".join(repeated))
    if missing:
        out.append("Not in the table (could not be looked up): " + "; ".join(missing))
    print("\n".join(out))
    return 0


def command_help(cmd):
    """The header's usage lines for one command (its line and the indented
    lines under it), or None for a command the header does not list."""
    lines, keep = [], False
    for line in __doc__.splitlines():
        if line.startswith("    python literature.py "):
            keep = line.split()[2] == cmd
        elif not line.startswith("                ") and line.strip():
            keep = False
        if keep:
            lines.append(line.replace("    python literature.py ", "usage: literature.py ", 1))
    return "\n".join(lines) or None


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    # Every command answers --help the same way, before any network call.
    if "--help" in args or "-h" in args:
        usage = command_help(cmd)
        print(usage or f"unknown command: {cmd}\n\n{__doc__}")
        return 0 if usage else 2
    as_json = "--json" in args
    out = opt(args, "--out")
    positional = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in VALUED)]
    if cmd == "table":
        return cmd_table(args, positional)
    if cmd == "author":
        return cmd_author(args, positional, as_json, out)
    if cmd == "trials":
        return cmd_trials(args, positional, as_json, out)
    if cmd == "report":
        return cmd_report(args, positional)
    if cmd == "search":
        if not positional:
            print("usage: literature.py search \"QUERY\" …")
            return 2
        q = positional[0]
        # 10 per database by default (≈40 merged records a query): plenty for a
        # chat answer. A deep search asks for more with --limit.
        limit = max(1, min(CEILING, int(opt(args, "--limit", 10))))
        engines = [e.strip() for e in opt(args, "--sources", ",".join(ENGINES)).split(",") if e.strip()]
        bad = [e for e in engines if e not in SEARCH]
        if bad:
            print(f"unknown source(s): {', '.join(bad)}; choose from {', '.join(SEARCH)}")
            return 2
        # "the last 5 years" = this year and the four before it, said out
        # loud. "--last 7d" = the past week, to
        # the day, as PubMed's reldate=7 and Crossref's from-pub-date take it.
        lo, hi, bad_date = date_range(args)
        if bad_date:
            print(bad_date)
            return 2
        SHOW_DATES["on"] = bool((lo and not is_year(lo)) or (hi and not is_year(hi)))
        lists, failed = ask_engines(engines, q, limit, lo, hi)
        if not lists:
            print("FAILED: no source answered: " + "; ".join(failed))
            return 1
        merged = merge(lists, q)
        answered = [e for e in engines if not any(f.startswith(e) for f in failed)]
        head = [f"{len(merged)} result(s) for \"{q}\" from {', '.join(answered)}"
                + (f" (failed: {'; '.join(failed)})" if failed else "") + ". Ranked by agreement across engines and query coverage."]
        if any(f.startswith("arxiv") for f in failed) and "openalex" in answered:
            head.append("(arXiv's preprints are also in OpenAlex, which answered.)")
        head.extend(year_coverage(merged, lo, hi))
        listing = listing_of(head, merged, "--abstracts" in args)
        if as_json:
            save_json({"query": q, "failed": failed, "results": merged}, out, "search", listing)
            return 0
        emit(listing, out)
        return 0
    if cmd == "fetch":
        if not positional or "--help" in args or "-h" in args:
            print("usage: literature.py fetch ID [ID …] [--json] [--out FILE]   ID = a DOI, arXiv id or PMID (quote a DOI: "
                  "'10.1016/s0005-7967(99)00091-1'); up to 50 IDs in one call")
            return 0 if positional or args else 2
        # Several IDs in one call: the papers a table needs abstracts and
        # citation counts for come in one step, not one command each.
        SHOW_DATES["on"] = True   # a record's full publication date, not just the year
        one = len(positional) == 1
        recs, lines, failed = [], [], []
        for n, ident in enumerate(positional[:50], 1):
            num = "" if one else f"{n}. "
            try:
                rec = fetch(ident)
            except Exception as e:
                failed.append({"id": ident, "error": f"FAILED: {str(e)[:100] or type(e).__name__}"})
                lines.append(f"{num}FAILED: could not look up {ident} ({str(e)[:100] or type(e).__name__}). Try again in a minute.")
                continue
            if not rec:
                failed.append({"id": ident, "error": "NOT FOUND"})
                lines.append(f"{num}NOT FOUND: {ident} (a DOI, arXiv id or PMID expected).")
                continue
            recs.append(rec)
            lines.append(show(n, rec, True, 30))
        if len(positional) > 50:
            lines.append(f"Only the first 50 of {len(positional)} IDs were looked up: run the rest separately.")
        if one and not recs:
            print(lines[0])          # the error itself, with or without --json
            return 1
        if as_json:
            # One ID: its record. Several: the records and which IDs failed.
            emit(json.dumps(recs[0] if one else {"records": recs, "failed": failed}, indent=1, ensure_ascii=False), out)
        else:
            emit("\n".join(lines), out)
        return 0 if recs else 1
    if cmd == "check-authors":
        if not positional or len(positional) % 2:
            print('usage: literature.py check-authors ID "Family, Given; Family, Given" [ID "…" …]')
            return 2
        lines, clean = [], True
        for ident, written in zip(positional[::2], positional[1::2]):
            try:
                rec = fetch(ident)
            except Exception as e:
                rec, why = None, str(e)[:100] or type(e).__name__
            else:
                why = "no record found"
            if not rec:
                lines.append(f"COULD NOT CHECK {ident}: {why}. Tell the user this reference's authors are unchecked.")
                clean = False
                continue
            problems = check_authors(written, rec["authors"])
            if problems:
                clean = False
                lines.append(f"MISMATCH {ident}: " + "; ".join(problems) + f". The record says: {authors_line(rec['authors'], 30)}")
            else:
                lines.append(f"OK {ident}")
        print("\n".join(lines))
        return 0 if clean else 1
    if cmd == "check-reference":
        refs, cur = [], None
        it = iter(args)
        for a in it:
            if a in ("--authors", "--year", "--volume", "--issue", "--pages"):
                if cur is None:
                    print("usage: literature.py check-reference ID [--authors \"…\"] [--year Y] [--volume V] [--issue I] [--pages P] [ID …]")
                    return 2
                cur[a[2:]] = next(it, "")
            elif not a.startswith("-"):
                cur = {"id": a}
                refs.append(cur)
        if not refs:
            print("usage: literature.py check-reference ID [--authors \"…\"] [--year Y] [--volume V] [--issue I] [--pages P] [ID …]")
            return 2
        lines, clean = [], True
        for ref in refs:
            try:
                rec = fetch(ref["id"])
            except Exception as e:
                rec, why = None, str(e)[:100] or type(e).__name__
            else:
                why = "no record found"
            if not rec:
                lines.append(f"COULD NOT CHECK {ref['id']}: {why}. Tell the user this reference is unchecked.")
                clean = False
                continue
            kind = source_kind(rec)
            where = ", ".join(x for x in (rec.get("container"), rec.get("year"),
                                          f"{rec['volume']}" + (f"({rec['issue']})" if rec.get("issue") else "") if rec.get("volume") else "",
                                          rec.get("pages") or (f"article {rec['articleNumber']}" if rec.get("articleNumber") else "")) if x)
            problems = check_reference(ref, rec)
            if problems:
                clean = False
                lines.append(f"MISMATCH {ref['id']}: " + "; ".join(problems) + f". The record: {where}. Kind: {kind}.")
            else:
                lines.append(f"OK {ref['id']} — {where}. Kind: {kind}.")
            if kind != "journal article":
                lines.append(f"  LABEL IT: this is a {kind}; say so in the reference or the text, as APA and Vancouver do.")
        print("\n".join(lines))
        return 0 if clean else 1
    if cmd == "journals":
        field = positional[0] if positional else ""
        filters = ["type:journal"]
        if opt(args, "--min-if"):
            filters.append(f"summary_stats.2yr_mean_citedness:>{float(opt(args, '--min-if'))}")
        if opt(args, "--max-if"):
            filters.append(f"summary_stats.2yr_mean_citedness:<{float(opt(args, '--max-if'))}")
        if "--oa" in args:
            filters.append("is_oa:true")
        sort = "summary_stats.2yr_mean_citedness:desc" if opt(args, "--sort") == "impact" else "works_count:desc"
        url = (f"https://api.openalex.org/sources?filter={urllib.parse.quote(','.join(filters), safe=':,')}&sort={sort}"
               f"&per-page={max(1, min(50, int(opt(args, '--limit', 10))))}"
               "&select=id,display_name,issn_l,host_organization_name,summary_stats,works_count,cited_by_count,is_oa,homepage_url"
               f"&mailto={urllib.parse.quote(CONTACT)}" + (f"&search={urllib.parse.quote(field)}" if field else ""))
        rows = []
        for s in get_json(url).get("results") or []:
            mean = (s.get("summary_stats") or {}).get("2yr_mean_citedness")
            rows.append({"name": s.get("display_name"), "issn": s.get("issn_l"), "publisher": s.get("host_organization_name"),
                         "impactFactorAnalogue": round(mean, 2) if isinstance(mean, (int, float)) else None,
                         "works": s.get("works_count"), "openAccess": bool(s.get("is_oa")), "homepage": s.get("homepage_url")})
        lines = [f"{len(rows)} journal(s){' for ' + repr(field) if field else ''}. "
                 "IF-analogue = OpenAlex 2-year mean citedness, NOT Clarivate's Journal Impact Factor."]
        for i, j in enumerate(rows, 1):
            lines.append(f"{i}. {j['name']} — {j['publisher'] or 'publisher unknown'}; ISSN {j['issn'] or '?'}; "
                         f"IF-analogue {j['impactFactorAnalogue']}; {j['works']} works"
                         + ("; open access" if j["openAccess"] else "") + (f"; {j['homepage']}" if j["homepage"] else ""))
        if as_json:
            save_json(rows, out, "journals", "\n".join(lines))
            return 0
        emit("\n".join(lines), out)
        return 0
    if cmd == "download":
        if not positional:
            return 2
        return download(positional[0], opt(args, "--dir", library_dir()))
    if cmd == "bibtex":
        if not positional:
            return 2
        entries, failed = [], []
        for raw in positional:
            kind, ident = detect(raw)
            doi = clean_doi(ident) if kind == "doi" else (fetch(raw) or {}).get("doi")
            if not doi:
                failed.append(raw)
                continue
            try:
                entries.append(get(f"https://doi.org/{urllib.parse.quote(doi, safe='/')}", accept="application/x-bibtex").strip())
            except Exception:
                failed.append(raw)
        text = "\n\n".join(entries) + "\n"
        target = opt(args, "--append")
        if target:
            os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
            with open(target, "a", encoding="utf-8") as f:
                f.write(("\n" if os.path.getsize(target) else "") + text if os.path.exists(target) else text)
            print(f"APPENDED {len(entries)} entr(y/ies) to {os.path.abspath(target)}"
                  + (f"; not found: {', '.join(failed)}" if failed else ""))
        else:
            print(text + (f"% not found: {', '.join(failed)}" if failed else ""))
        return 0 if entries else 1
    if cmd in ("citations", "references"):
        return cmd_graph(cmd, args, positional, as_json, out)
    if cmd == "retractions":
        return cmd_retractions(args, positional, as_json, out)
    print(f"unknown command {cmd!r}\n" + __doc__)
    return 2


# ── citation graph (OpenAlex) ───────────────────────────────────────────────

GRAPH_SELECT = ("id,doi,display_name,title,publication_year,authorships,primary_location,biblio,cited_by_count,"
                "open_access,best_oa_location,abstract_inverted_index,is_retracted,type,ids")


def openalex_id_for(raw):
    """OpenAlex's work for a DOI / arXiv id / PMID / W-id → (id, record) or (None, None)."""
    s = str(raw or "").strip()
    m = re.match(r"^(?:https?://openalex\.org/)?(W\d{3,12})$", s, re.I)
    if m:
        path = m.group(1).upper()
    else:
        kind, ident = detect(s)
        if kind == "doi":
            path = "doi:" + urllib.parse.quote(clean_doi(ident))
        elif kind == "pmid":
            path = "pmid:" + ident
        elif kind == "arxiv":
            path = "doi:" + urllib.parse.quote(f"10.48550/arxiv.{ident.split('v')[0]}")
        else:
            return None, None
    w = get_json(f"https://api.openalex.org/works/{path}?select=id,display_name,publication_year,cited_by_count,"
                 f"referenced_works_count,is_retracted,doi&mailto={urllib.parse.quote(CONTACT)}")
    wid = (re.search(r"W\d+", str(w.get("id") or "")) or [None])[0]
    return wid, w


def cmd_graph(cmd, args, positional, as_json, out):
    """Forward (citations) or backward (references) snowballing from one paper,
    from OpenAlex's citation graph."""
    if not positional:
        print(f"usage: literature.py {cmd} ID [--limit N] [--sort cited|recent] [--json]   ID = a DOI, PMID, arXiv id or OpenAlex W-id")
        return 2
    limit = max(1, min(200, int(opt(args, "--limit", 25 if cmd == "citations" else 50))))
    sort = "publication_date:desc" if opt(args, "--sort") == "recent" else "cited_by_count:desc"
    try:
        wid, seed = openalex_id_for(positional[0])
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"NOT FOUND: OpenAlex does not know {positional[0]}.")
            return 1
        if e.code in (401, 403, 409, 429) and scholar_relay():
            return graph_via_relay(cmd, args, positional, as_json, out, limit, sort, None)
        return graph_failed(e)
    except Exception as e:
        return graph_failed(e)
    if not wid:
        print(f"NOT FOUND: {positional[0]} (a DOI, PMID, arXiv id or OpenAlex W-id expected).")
        return 1
    filt = f"cites:{wid}" if cmd == "citations" else f"cited_by:{wid}"
    # Page numbers, not a cursor: keyless cursor paging past page 1 is refused (401).
    recs, total, cut_short, n = [], None, "", 1
    per = min(200, limit)   # one page size throughout: page N starts at (N-1)·per
    try:
        while len(recs) < limit:
            page = get_json(f"https://api.openalex.org/works?filter={filt}&sort={sort}&per-page={per}&page={n}"
                            f"&select={GRAPH_SELECT}&mailto={urllib.parse.quote(CONTACT)}")
            total = (page.get("meta") or {}).get("count", total)
            got = page.get("results") or []
            recs.extend(openalex_record(w) for w in got)
            if len(got) < per:
                break
            n += 1
    except Exception as e:
        if not recs and getattr(e, "code", 0) in (401, 403, 409, 429) and scholar_relay():
            return graph_via_relay(cmd, args, positional, as_json, out, limit, sort, wid)
        if not recs:
            return graph_failed(e)
        cut_short = f" OpenAlex stopped answering after {len(recs)}: the list is incomplete; say so."
    recs = recs[:limit]
    add_impact_factors(recs)
    title = str(seed.get("display_name") or positional[0])
    what = "papers citing" if cmd == "citations" else "references of"
    head = [f"{total if total is not None else len(recs)} {what}: {title} ({seed.get('publication_year') or '?'}) [OpenAlex {wid}]"
            + (" — THIS PAPER IS RETRACTED" if seed.get("is_retracted") else ""),
            f"Showing {len(recs)}, {'most recent' if 'publication_date' in sort else 'most cited'} first."
            + (" Raise --limit for more." if total and total > len(recs) and not cut_short else "") + cut_short]
    if cmd == "references" and not recs:
        head.append("OpenAlex lists no references for this paper (publishers do not always deposit them).")
    listing = listing_of(head, recs, "--abstracts" in args)
    if as_json:
        save_json({"seed": {"openalex": wid, "title": title, "doi": clean_doi(seed.get("doi"))}, "direction": cmd,
                   "total": total, "results": recs}, out, cmd, listing)
        return 0
    emit(listing, out)
    return 0


def graph_via_relay(cmd, args, positional, as_json, out, limit, sort, wid):
    """The same lists through Multilo's OpenAlex access, page by page."""
    work = wid
    if not work:
        kind, ident = detect(positional[0])
        if kind == "doi":
            work = "doi:" + clean_doi(ident)
        elif kind == "arxiv":
            work = "doi:" + f"10.48550/arxiv.{ident.split('v')[0]}"
        else:
            m = re.match(r"^(?:https?://openalex\.org/)?(W\d{3,12})$", str(positional[0]).strip(), re.I)
            work = m.group(1).upper() if m else None
    if not work:
        print("FAILED: OpenAlex's free daily budget on this network is used up, and Multilo's access needs a DOI or OpenAlex id (not a PMID).")
        return 1
    recs, total, cursor, seed = [], None, "*", None
    try:
        while len(recs) < limit and cursor:
            page = relay_post({"source": "openalex-graph", "work": work, "direction": "citedBy" if cmd == "citations" else "references",
                               "sort": "recent" if "publication_date" in sort else "cited", "cursor": cursor, "perPage": min(200, limit - len(recs))})
            seed = seed or page.get("seed")
            total = (page.get("meta") or {}).get("count", total)
            recs.extend(openalex_record(w) for w in page.get("results") or [])
            cursor = (page.get("meta") or {}).get("next_cursor") if page.get("results") else None
    except RelayError as e:
        if not recs:
            if e.code == 404:
                print(f"NOT FOUND: OpenAlex does not know {positional[0]}.")
            elif e.code == 401:
                print("FAILED: OpenAlex's free budget on this network is used up, and the app's Multilo sign-in for searching has ended. Try again in a minute (the app renews it).")
            else:
                print(f"FAILED: OpenAlex through Multilo: {e}")
            return 1
    except Exception as e:
        if not recs:
            return graph_failed(e)
    seed = seed or {}
    title = str(seed.get("title") or positional[0])
    what = "papers citing" if cmd == "citations" else "references of"
    head = [f"{total if total is not None else len(recs)} {what}: {title} ({seed.get('year') or '?'}) [OpenAlex {seed.get('id') or work}]"
            + (" — THIS PAPER IS RETRACTED" if seed.get("is_retracted") else ""),
            f"Showing {len(recs)}, {'most recent' if 'publication_date' in sort else 'most cited'} first, through Multilo's OpenAlex access "
            f"(this network's free allowance is used up)."
            + (" Raise --limit for more." if total and total > len(recs) else "")]
    listing = listing_of(head, recs, "--abstracts" in args)
    if as_json:
        save_json({"seed": seed, "direction": cmd, "total": total, "results": recs}, out, cmd, listing)
        return 0
    emit(listing, out)
    return 0


def graph_failed(e):
    code = getattr(e, "code", 0)
    if code == 429:
        print("FAILED: OpenAlex refused (its free daily budget for this network is used up). Try again later; "
              "Multilo's own Citations / References lists use Multilo's access.")
    else:
        print(f"FAILED: OpenAlex did not answer ({str(e)[:100] or type(e).__name__}). Try again in a minute.")
    return 1


# ── retractions ─────────────────────────────────────────────────────────────

DOI_IN_TEXT = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>{}\]\[,;]+")


def dois_in(text):
    out = []
    for m in DOI_IN_TEXT.finditer(str(text or "")):
        d = clean_doi(m.group(0).rstrip(").:"))
        if d and d not in out:
            out.append(d)
    return out


def library_records():
    """{doi: title} from the project library's records (.multilo/library-meta.json)."""
    root = os.path.dirname(os.path.abspath(library_dir()))
    for base in (root, os.getcwd()):
        p = os.path.join(base, ".multilo", "library-meta.json")
        if os.path.isfile(p):
            try:
                files = (json.load(open(p, encoding="utf-8")) or {}).get("files") or {}
            except Exception:
                return {}
            return {clean_doi(e.get("doi")): e.get("title") or name for name, e in files.items()
                    if isinstance(e, dict) and e.get("doi")}
    return {}


def cmd_retractions(args, positional, as_json, out):
    titles = {}
    dois = [clean_doi(detect(p)[1]) for p in positional if detect(p)[0] == "doi"]
    path = opt(args, "--file")
    if path:
        try:
            dois += dois_in(open(path, encoding="utf-8", errors="replace").read())
        except OSError as e:
            print(f"FAILED: cannot read {path} ({e.strerror}).")
            return 1
    if "--library" in args:
        titles = library_records()
        if not titles:
            print("NOTE: no library records with a DOI were found (.multilo/library-meta.json); Multilo resolves them as papers are added.")
        dois += list(titles)
    dois = list(dict.fromkeys(d for d in dois if d))
    if not dois:
        print("usage: literature.py retractions DOI [DOI …] [--file FILE] [--library]   (no DOI found)")
        return 2
    notices, asked, failed = {}, set(), []
    for i in range(0, len(dois), 20):
        chunk = dois[i:i + 20]
        try:
            page = get_json("https://api.crossref.org/works?filter=" + urllib.parse.quote(",".join(f"doi:{d}" for d in chunk), safe=":,")
                            + f"&select=DOI,title,updated-by&rows={len(chunk)}&mailto={urllib.parse.quote(CONTACT)}")
            for it in (page.get("message") or {}).get("items") or []:
                d = clean_doi(it.get("DOI"))
                notices[d] = crossref_notices(it)
                t = it.get("title")
                titles.setdefault(d, strip_tags(t[0] if isinstance(t, list) and t else t))
            asked.update(chunk)
        except Exception as e:
            failed.append(f"Crossref ({str(e)[:60] or type(e).__name__})")
    # DOIs Crossref does not register (DataCite…): OpenAlex's flag only.
    rest = [d for d in dois if d in asked and d not in notices]
    flagged = set()
    for i in range(0, len(rest), 100):
        try:
            page = get_json("https://api.openalex.org/works?filter=doi:" + urllib.parse.quote("|".join(rest[i:i + 100]), safe="|")
                            + f"&select=doi,display_name,is_retracted&per-page=100&mailto={urllib.parse.quote(CONTACT)}")
            for w in page.get("results") or []:
                if w.get("is_retracted"):
                    flagged.add(clean_doi(w.get("doi")))
        except Exception as e:
            failed.append(f"OpenAlex ({str(e)[:60] or type(e).__name__})")
    lines, counts, rows = [], {"retracted": 0, "concern": 0, "corrected": 0}, []
    for d in dois:
        ns = notices.get(d) or []
        retr = next((n for n in ns if n["type"] in RETRACTION_KINDS), None)
        concern = next((n for n in ns if n["type"] == "expression_of_concern"), None)
        fixes = [n for n in ns if n["type"] in ("correction", "erratum", "corrigendum")]
        name = f" — {titles[d]}" if titles.get(d) else ""
        if retr or d in flagged:
            counts["retracted"] += 1
            lines.append(f"RETRACTED doi:{d}{name}: " + (notice_words(retr) if retr else "flagged by OpenAlex"))
        elif concern:
            counts["concern"] += 1
            lines.append(f"EXPRESSION OF CONCERN doi:{d}{name}: {notice_words(concern)}")
        elif fixes:
            counts["corrected"] += 1
            lines.append(f"CORRECTED doi:{d}{name}: " + "; ".join(notice_words(n) for n in fixes[:3]))
        elif d not in asked:
            lines.append(f"COULD NOT CHECK doi:{d}{name}")
        elif d not in notices:
            lines.append(f"OK doi:{d}{name} (not a Crossref DOI; OpenAlex has no retraction)")
        else:
            lines.append(f"OK doi:{d}{name}")
        rows.append({"doi": d, "title": titles.get(d, ""), "notices": ns, "retracted": bool(retr or d in flagged)})
    head = (f"{len(dois)} DOI(s) checked: {counts['retracted']} retracted, {counts['concern']} with an expression of concern, "
            f"{counts['corrected']} corrected. Sources: Crossref (with Retraction Watch) and OpenAlex."
            + (f" Failed: {'; '.join(failed)}." if failed else ""))
    listing = "\n".join([head] + lines)
    if as_json:
        save_json({"checked": len(dois), "results": rows, "failed": failed}, out, "retractions", listing)
        return 0
    emit(listing, out)
    return 0 if not failed or asked else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
