"""zotero.py — the user's Zotero library, through Zotero's own local API.

    python zotero.py status
    python zotero.py collections
    python zotero.py search "QUERY" [--collection KEY] [--limit 25] [--everything]
    python zotero.py export [--collection KEY] [--format bibtex|ris|csljson] [--out FILE]
    python zotero.py fulltext ITEM_KEY [--out FILE]
    python zotero.py import [--collection KEY | --items K1,K2] [--pdfs] [--name NAME] --yes
    python zotero.py import-file REFS.bib|.ris|.json [--name NAME] --yes

Zotero 7+ serves the library at http://127.0.0.1:23119/api/users/0 when
"Allow other applications on this computer to communicate with Zotero" is on
(Zotero → Settings → Advanced). Reading needs nothing else. This script only
ever talks to that address.

`import` and `import-file` write into the project's `library/`: a Markdown
bibliography (which Multilo indexes and can cite) and, with --pdfs, copies of
the attached PDFs. They refuse to run without --yes — pass it only after the
user agreed to the import.

Python standard library only. Exit 0 = done, 1 = failed, 2 = bad usage.
"""

import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("MULTILO_ZOTERO_BASE", "http://127.0.0.1:23119")  # tests point this at a mock
API = f"{BASE}/api/users/0"
MAX_REFS = 5000
ENABLE_HINT = ("Is Zotero 7 or later running? Turn on Zotero → Settings → Advanced → \"Allow other "
               "applications on this computer to communicate with Zotero\", then try again.")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def call(path, accept="application/json", follow=True):
    url = path if path.startswith("http") else f"{API}{path}"
    req = urllib.request.Request(url, headers={"Accept": accept, "Zotero-API-Version": "3"})
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    return opener.open(req, timeout=15)


def get_text(path, accept="application/json"):
    with call(path, accept) as r:
        return r.read().decode("utf-8", "replace")


def get_json(path):
    return json.loads(get_text(path))


def safe_key(k):
    return re.sub(r"[^A-Za-z0-9]", "", str(k or ""))


def fail(msg):
    print(f"FAILED: {msg}")
    sys.exit(1)


def reachable():
    try:
        get_text("/items?limit=1&format=json")
        return True, ""
    except urllib.error.HTTPError as e:
        return False, f"Zotero answered HTTP {e.code}. {ENABLE_HINT}"
    except Exception:
        return False, f"Could not reach Zotero at {BASE}. {ENABLE_HINT}"


# ── references (the app's own parsers, ported) ──────────────────────────────

def clamp(s, n):
    return re.sub(r"\s+", " ", str("" if s is None else s)).strip()[:n]


def strip_braces(s):
    return re.sub(r"\s+", " ", re.sub(r"[{}]", "", str(s or ""))).strip()


def normalize(r):
    authors = [{"family": clamp(a.get("family"), 120), "given": clamp(a.get("given"), 120)}
               for a in (r.get("authors") or []) if a and (a.get("family") or a.get("given"))][:50]
    y = re.search(r"\d{4}", clamp(r.get("year"), 12))
    return {"type": clamp(r.get("type"), 40) or "article", "title": clamp(r.get("title"), 400), "authors": authors,
            "year": y.group(0) if y else "", "doi": re.sub(r"^https?://(dx\.)?doi\.org/", "", clamp(r.get("doi"), 200), flags=re.I),
            "url": clamp(r.get("url"), 400), "container": clamp(r.get("container"), 200)}


def parse_authors(raw):
    out = []
    for a in re.split(r"\s+and\s+", str(raw or ""), flags=re.I):
        a = strip_braces(a)
        if not a:
            continue
        if "," in a:
            fam, _, giv = a.partition(",")
            out.append({"family": fam.strip(), "given": giv.strip()})
        else:
            parts = a.split()
            out.append({"family": parts[-1], "given": " ".join(parts[:-1])})
    return out


def bibtex_fields(body):
    fields, i, n = {}, body.find(","), len(body)
    if i < 0:
        return fields
    i += 1
    while i < n:
        while i < n and body[i] in " \t\r\n,":
            i += 1
        start = i
        while i < n and (body[i].isalnum() or body[i] in "_-"):
            i += 1
        name = body[start:i].lower()
        if not name:
            break
        while i < n and body[i] != "=":
            i += 1
        if i >= n:
            break
        i += 1
        while i < n and body[i].isspace():
            i += 1
        if i < n and body[i] == "{":
            depth, i, vs = 1, i + 1, i + 1
            while i < n and depth:
                depth += {"{": 1, "}": -1}.get(body[i], 0)
                if depth:
                    i += 1
            value, i = body[vs:i], i + 1
        elif i < n and body[i] == '"':
            vs = i + 1
            i = body.find('"', vs)
            i = n if i < 0 else i
            value, i = body[vs:i], i + 1
        else:
            vs = i
            while i < n and body[i] not in ",\n":
                i += 1
            value = body[vs:i].strip()
        fields[name] = value
    return fields


def parse_bibtex(text):
    refs = []
    for m in re.finditer(r"@(\w+)\s*\{", text):
        kind = m.group(1).lower()
        if kind in ("comment", "preamble", "string"):
            continue
        i, depth = m.end(), 1
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        f = bibtex_fields(text[m.end():i - 1])
        refs.append(normalize({"type": kind, "title": strip_braces(f.get("title")),
                               "authors": parse_authors(f.get("author") or f.get("editor")),
                               "year": strip_braces(f.get("year") or f.get("date")), "doi": strip_braces(f.get("doi")),
                               "url": strip_braces(f.get("url")),
                               "container": strip_braces(f.get("journal") or f.get("booktitle") or f.get("publisher"))}))
        if len(refs) >= MAX_REFS:
            break
    return refs


def parse_ris(text):
    refs, cur = [], None

    def done(c):
        f = c["f"]
        auth = []
        for a in c["a"]:
            if "," in a:
                fam, _, giv = a.partition(",")
                auth.append({"family": fam.strip(), "given": giv.strip()})
            else:
                p = a.split()
                auth.append({"family": p[-1] if p else "", "given": " ".join(p[:-1])})
        return normalize({"type": f.get("TY"), "title": f.get("TI") or f.get("T1") or f.get("CT"), "authors": auth,
                          "year": f.get("PY") or f.get("Y1") or f.get("DA"), "doi": f.get("DO"), "url": f.get("UR") or f.get("L1"),
                          "container": f.get("JO") or f.get("JF") or f.get("T2") or f.get("PB")})
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])\s\s-\s?(.*)$", line)
        if not m:
            if cur and cur["last"] and line.strip():
                cur["f"][cur["last"]] += " " + line.strip()
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur = {"f": {"TY": val}, "a": [], "last": None}
        elif tag == "ER":
            if cur:
                refs.append(done(cur))
                cur = None
        elif cur:
            if tag in ("AU", "A1", "A2", "A3"):
                cur["a"].append(val)
            else:
                cur["f"][tag], cur["last"] = val, tag
    if cur:
        refs.append(done(cur))
    return refs[:MAX_REFS]


def parse_csl(text):
    try:
        data = json.loads(text)
    except ValueError:
        return []
    items = data if isinstance(data, list) else (data.get("items") if isinstance(data, dict) and isinstance(data.get("items"), list) else [data])
    out = []
    for it in items[:MAX_REFS]:
        if not isinstance(it, dict):
            continue
        dp = (it.get("issued") or {}).get("date-parts")
        out.append(normalize({"type": it.get("type"), "title": it.get("title"),
                              "authors": [{"family": a.get("family") or a.get("literal"), "given": a.get("given")} for a in it.get("author") or []],
                              "year": str(dp[0][0]) if dp and dp[0] else "", "doi": it.get("DOI"), "url": it.get("URL"),
                              "container": it.get("container-title")}))
    return out


def detect_format(text, name=""):
    ext = os.path.splitext(name)[1].lower()
    if ext == ".bib":
        return "bibtex"
    if ext == ".ris":
        return "ris"
    if ext == ".json":
        return "csl-json"
    t = text.lstrip("﻿").lstrip()
    if re.match(r"^@\w+\s*\{", t):
        return "bibtex"
    if re.search(r"^TY\s\s-\s", t, re.M):
        return "ris"
    return "csl-json" if t[:1] in "[{" else "bibtex"


def to_markdown(refs, origin, title):
    lines = [f"# {title}", "", f"_Imported {len(refs)} reference(s) from {origin}._", ""]
    for r in refs:
        who = "; ".join(", ".join(x for x in (a["family"], a["given"]) if x) for a in r["authors"]) or "Unknown authors"
        meta = [who] + ([r["year"]] if r["year"] else []) + ([f"*{r['container']}*"] if r["container"] else [])
        line = f"- **{r['title'] or 'Untitled'}** — {'. '.join(m.rstrip('.') for m in meta)}."
        line += f" doi:{r['doi']}" if r["doi"] else (f" {r['url']}" if r["url"] else "")
        lines.append(line)
    return "\n".join(lines) + "\n"


def unique_path(folder, name, ext):
    base = re.sub(r"[^\w .,()-]", "", name).strip() or "references"
    path = os.path.join(folder, base + ext)
    n = 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{base} ({n}){ext}")
        n += 1
    return path


def library_dir():
    """The project library as it is on disk (`library`, or `Library` where
    only that exists), else `Library`, the name the app creates (a
    project may start without one). Same rule as find-papers."""
    if os.path.isdir("library"):
        return "library"
    return "Library"


def write_bibliography(refs, origin, name, folder=None):
    folder = folder or library_dir()
    refs = [r for r in refs if r["title"] or r["authors"]]
    if not refs:
        fail(f"no references found in {origin}.")
    os.makedirs(folder, exist_ok=True)
    path = unique_path(folder, name, ".md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(to_markdown(refs, origin, name))
    print(f"IMPORTED {len(refs)} reference(s) → {os.path.abspath(path)}\n"
          "  Multilo indexes it: the references show up in the library and in librarySearch shortly.")
    return path


# ── commands ────────────────────────────────────────────────────────────────

def item_line(it):
    d = it.get("data") or it
    creators = [c.get("lastName") or c.get("name") or "" for c in d.get("creators") or []]
    who = ", ".join(c for c in creators[:3] if c) + (" et al." if len(creators) > 3 else "")
    year = (re.search(r"\d{4}", str(d.get("date") or "")) or [""])[0] if re.search(r"\d{4}", str(d.get("date") or "")) else ""
    doi = f" doi:{d['DOI']}" if d.get("DOI") else ""
    return f"[{it.get('key') or d.get('key')}] {d.get('title') or '(untitled)'} — {who or 'no authors'}{', ' + year if year else ''}{doi}"


def opt(args, name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


VALUED = {"--collection", "--limit", "--format", "--out", "--items", "--name"}


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    positional = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in VALUED)]
    out = opt(args, "--out")

    if cmd == "import-file":
        if not positional:
            return 2
        src = positional[0]
        if "--yes" not in args:
            print("NOT IMPORTED: this writes into library/. Ask the user, then run again with --yes.")
            return 1
        with open(src, encoding="utf-8", errors="replace") as f:
            text = f.read()
        fmt = detect_format(text, src)
        refs = parse_bibtex(text) if fmt == "bibtex" else parse_ris(text) if fmt == "ris" else parse_csl(text)
        write_bibliography(refs, f"a {fmt} file ({os.path.basename(src)})", opt(args, "--name", "Imported references"))
        return 0

    ok, why = reachable()
    if cmd == "status":
        if not ok:
            print(f"ZOTERO NOT AVAILABLE: {why}")
            return 1
        try:
            total = call("/items/top?limit=1&format=json").headers.get("Total-Results")
        except Exception:
            total = None
        print(f"ZOTERO OK at {BASE}" + (f": {total} top-level item(s)." if total else "."))
        return 0
    if not ok:
        fail(why)

    if cmd == "collections":
        cols = get_json("/collections?format=json&limit=200")
        for c in cols:
            d = c.get("data") or {}
            print(f"[{c.get('key')}] {d.get('name')}" + (f"  (in {d['parentCollection']})" if d.get("parentCollection") else "")
                  + (f" — {c['meta']['numItems']} item(s)" if (c.get("meta") or {}).get("numItems") is not None else ""))
        if not cols:
            print("No collections.")
        return 0

    if cmd == "search":
        if not positional:
            return 2
        col = safe_key(opt(args, "--collection"))
        limit = max(1, min(100, int(opt(args, "--limit", 25))))
        path = (f"{'/collections/' + col if col else ''}/items/top?format=json&limit={limit}"
                f"&q={urllib.parse.quote(positional[0])}&qmode={'everything' if '--everything' in args else 'titleCreatorYear'}")
        items = get_json(path)
        print(f"{len(items)} item(s) for \"{positional[0]}\":")
        for it in items:
            print("  " + item_line(it))
        return 0

    if cmd == "export":
        fmt = opt(args, "--format", "bibtex")
        if fmt not in ("bibtex", "ris", "csljson"):
            return 2
        col = safe_key(opt(args, "--collection"))
        text = get_text(f"{'/collections/' + col if col else ''}/items?format={fmt}&limit={MAX_REFS}",
                        accept="application/json" if fmt == "csljson" else "text/plain")
        if out:
            with open(out, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"EXPORTED {fmt} → {os.path.abspath(out)}")
        else:
            print(text)
        return 0

    if cmd == "fulltext":
        if not positional:
            return 2
        key = safe_key(positional[0])
        keys = [key]
        try:
            keys += [c.get("key") for c in get_json(f"/items/{key}/children?format=json")
                     if (c.get("data") or {}).get("itemType") == "attachment"]
        except Exception:
            pass
        for k in keys:
            try:
                content = get_json(f"/items/{safe_key(k)}/fulltext").get("content")
            except Exception:
                continue
            if content:
                if out:
                    with open(out, "w", encoding="utf-8") as f:
                        f.write(content)
                    print(f"FULL TEXT ({len(content)} characters) → {os.path.abspath(out)}. Read it with Read.")
                else:
                    print(content)
                return 0
        fail(f"Zotero has no indexed full text for {key} (no attachment, or Zotero has not indexed it).")

    if cmd == "import":
        if "--yes" not in args:
            print("NOT IMPORTED: this writes into library/. Show the user what would come across "
                  "(search or collections), ask, then run again with --yes.")
            return 1
        col = safe_key(opt(args, "--collection"))
        wanted = [safe_key(k) for k in (opt(args, "--items") or "").split(",") if safe_key(k)]
        if wanted:
            text = get_text(f"/items?itemKey={','.join(wanted)}&format=csljson")
        else:
            text = get_text(f"{'/collections/' + col if col else ''}/items/top?format=csljson&limit={MAX_REFS}")
        name = opt(args, "--name", "Zotero library")
        write_bibliography(parse_csl(text), "Zotero", name)
        if "--pdfs" in args:
            copied, missing = 0, 0
            parents = wanted or [it.get("key") for it in get_json(
                f"{'/collections/' + col if col else ''}/items/top?format=json&limit={MAX_REFS}")]
            for key in parents:
                for c in get_json(f"/items/{safe_key(key)}/children?format=json"):
                    d = c.get("data") or {}
                    if d.get("contentType") != "application/pdf":
                        continue
                    src = attachment_path(c.get("key"))
                    if not src or not os.path.isfile(src):
                        missing += 1
                        continue
                    lib = library_dir()
                    os.makedirs(lib, exist_ok=True)   # a project may have no library yet
                    dest = unique_path(lib, os.path.splitext(os.path.basename(src))[0], ".pdf")
                    shutil.copyfile(src, dest)
                    copied += 1
            print(f"  copied {copied} PDF(s) into library/" + (f"; {missing} attachment(s) had no local file" if missing else ""))
        return 0

    print(f"unknown command {cmd!r}\n" + __doc__)
    return 2


def attachment_path(key):
    """Where Zotero keeps an attachment's file on this computer."""
    for path in (f"/items/{safe_key(key)}/file/view/url", f"/items/{safe_key(key)}/file"):
        try:
            with call(path, accept="text/plain", follow=False) as r:
                loc = r.headers.get("Location") or r.read().decode("utf-8", "replace").strip()
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location") if e.code in (301, 302, 303, 307, 308) else None
        except Exception:
            loc = None
        if loc and loc.startswith("file://"):
            return urllib.request.url2pathname(urllib.parse.urlparse(loc).path)
    return None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
