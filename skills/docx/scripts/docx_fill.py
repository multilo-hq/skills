"""docx_fill.py — fill in a Word template or form: {{placeholders}} and content controls.

    python docx_fill.py TEMPLATE.docx|.dotx OUT.docx --data values.json [--overwrite]
    python docx_fill.py TEMPLATE.docx OUT.docx --set name="Ada Lovelace" --set date=2026-10-30
    python docx_fill.py TEMPLATE.docx --list           what it asks for, without filling

values.json is an object: {"name": "Ada Lovelace", "date": "30 October 2026", …}.
- `{{name}}` anywhere — body, tables, headers, footers, footnotes, text boxes —
  is replaced, even when Word split it across differently formatted pieces;
  the replacement takes the formatting of the placeholder's first character.
  A value with line breaks becomes line breaks.
- A Word content control (Developer ▸ Controls) whose tag or title is a key
  gets that value; a checkbox control takes true/false.
- A table row whose placeholders are all `{{items.field}}` is repeated once
  per entry of "items": [{"field": …}, …] — a results table, an invoice.
- A .dotx (or .dotm) comes out as a normal document (.docx / .docm).

It never invents a value: a placeholder with no value is left as it is and
listed, and the command fails, so you can ask the user for the missing ones.
Then: python check_office.py OUT.docx --render DIR, and look.
"""

import argparse
import copy
import json
import os
import re
import sys
import zipfile

from office_unpack import lxml

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
XML_NS = "http://www.w3.org/XML/1998/namespace"
PARTS = re.compile(r"^word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$")
FIELD = re.compile(r"\{\{\s*([A-Za-z_][\w.-]*)\s*\}\}")
MAIN_CT = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml":
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    "application/vnd.ms-word.template.macroEnabledTemplate.main+xml":
        "application/vnd.ms-word.document.macroEnabled.main+xml",
}


def q(tag, ns=W):
    return f"{{{ns}}}{tag}"


def fail(msg, code=1):
    print(f"FAILED: {msg}")
    sys.exit(code)


def lookup(values, key):
    """'a.b' looks inside nested objects; None when absent."""
    cur = values
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def as_text(v):
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return "" if v is None else str(v)


# ── {{placeholders}} ────────────────────────────────────────────────────────

def texts(p):
    """The <w:t> of a paragraph that belong to it (not to a nested text box),
    outside deleted text."""
    out = []
    for t in p.iter(q("t")):
        if next(t.iterancestors(q("p")), None) is not p:
            continue
        if any(a.tag in (q("del"), q("moveFrom")) for a in t.iterancestors()):
            continue
        out.append(t)
    return out


def set_text(etree, t, text):
    """Put text into a <w:t>, turning newlines into <w:br/> in its run."""
    lines = text.split("\n")
    t.text = lines[0]
    if t.text != t.text.strip():
        t.set(q("space", XML_NS), "preserve")
    after = t
    for line in lines[1:]:
        br = etree.Element(q("br"))
        after.addnext(br)
        nt = etree.Element(q("t"))
        nt.text = line
        nt.set(q("space", XML_NS), "preserve")
        br.addnext(nt)
        after = nt


def fill_paragraph(etree, p, value_of, seen):
    ts = texts(p)
    full = "".join(t.text or "" for t in ts)
    if "{{" not in full:
        return 0
    n = 0
    for m in reversed(list(FIELD.finditer(full))):  # from the end: offsets stay right
        key = m.group(1)
        seen.setdefault(key, 0)
        seen[key] += 1
        value = value_of(key)
        if value is None:
            continue
        start, end = m.span()
        pos, first = 0, None
        for t in ts:
            s = t.text or ""
            a, b = pos, pos + len(s)
            pos = b
            if b <= start or a >= end:
                continue
            lo, hi = max(start, a) - a, min(end, b) - a
            if first is None:
                first, head, tail = t, s[:lo], s[hi:]  # the value goes between
            else:
                t.text = s[:lo] + s[hi:]
        set_text(etree, first, head + as_text(value) + tail)
        n += 1
    return n


def repeat_rows(etree, root, values, seen):
    """A row whose every placeholder is {{list.field}} repeats per list entry."""
    n = 0
    for tr in list(root.iter(q("tr"))):
        keys = FIELD.findall("".join(t.text or "" for t in tr.iter(q("t"))))
        lists = {k.split(".", 1)[0] for k in keys}
        if not keys or len(lists) != 1 or any("." not in k for k in keys):
            continue
        name = lists.pop()
        items = values.get(name)
        if not isinstance(items, list):
            continue
        for item in items:
            row = copy.deepcopy(tr)
            for p in row.iter(q("p")):
                fill_paragraph(etree, p, lambda k: lookup({name: item}, k) if k.startswith(name + ".") else None, {})
            tr.addprevious(row)
        tr.getparent().remove(tr)
        for k in keys:
            seen[k] = 0  # filled by the repeat, not left over
        n += len(items)
    return n


# ── Content controls ────────────────────────────────────────────────────────

def fill_controls(etree, root, values, seen):
    n = 0
    for sdt in list(root.iter(q("sdt"))):
        pr = sdt.find(q("sdtPr"))
        if pr is None:
            continue
        names = [el.get(q("val")) for el in (pr.find(q("tag")), pr.find(q("alias"))) if el is not None]
        key = next((k for k in names if k and lookup(values, k) is not None), None)
        if not key:
            for k in names:
                if k:
                    seen.setdefault(f"control:{k}", 0)
            continue
        seen.setdefault(key, 0)  # used: not "not in the template"
        value = lookup(values, key)
        content = sdt.find(q("sdtContent"))
        box = pr.find(q("checkbox", W14))
        if box is not None and content is not None:
            on = value is True or str(value).lower() in ("true", "yes", "1", "x")
            checked = box.find(q("checked", W14))
            if checked is not None:
                checked.set(q("val", W14), "1" if on else "0")
            ts = list(content.iter(q("t")))
            if ts:
                ts[0].text = "☒" if on else "☐"
            n += 1
            continue
        for ph in pr.findall(q("showingPlcHdr")):
            pr.remove(ph)
        ts = list(content.iter(q("t"))) if content is not None else []
        if not ts:
            continue
        set_text(etree, ts[0], as_text(value))
        for t in ts[1:]:
            t.text = ""
        # The placeholder's grey "Click here to enter text" style goes with it.
        for rs in content.iter(q("rStyle")):
            if rs.get(q("val")) == "PlaceholderText":
                rs.getparent().remove(rs)
        n += 1
    return n


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Fill {{placeholders}} and content controls in a Word template.")
    ap.add_argument("template")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--data")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args()

    if not os.path.exists(a.template):
        fail(f"{a.template} does not exist.")
    if not zipfile.is_zipfile(a.template):
        fail(f"{a.template} is not a Word file (not a zip). A .doc must be converted first (office_convert.py).")
    values = {}
    if a.data:
        try:
            values = json.load(open(a.data, encoding="utf-8"))
        except (OSError, ValueError) as e:
            fail(f"cannot read {a.data} as JSON ({e}).")
        if not isinstance(values, dict):
            fail("--data must hold a JSON object of name: value.")
    for kv in a.set:
        k, sep, v = kv.partition("=")
        if not sep:
            fail(f"--set takes KEY=VALUE, not {kv!r}.")
        values[k.strip()] = v

    etree = lxml()
    src = zipfile.ZipFile(a.template)
    parsed = {}
    for name in src.namelist():
        if PARTS.match(name):
            parsed[name] = etree.fromstring(src.read(name))

    if a.list:
        keys, controls = {}, []
        for root in parsed.values():
            for p in root.iter(q("p")):
                for m in FIELD.finditer("".join(t.text or "" for t in texts(p))):
                    keys[m.group(1)] = keys.get(m.group(1), 0) + 1
            for sdt in root.iter(q("sdt")):
                pr = sdt.find(q("sdtPr"))
                for el in ((pr.find(q("tag")), pr.find(q("alias"))) if pr is not None else ()):
                    if el is not None and el.get(q("val")):
                        controls.append(el.get(q("val")))
                        break
        print("PLACEHOLDERS: " + (", ".join(f"{{{{{k}}}}}" + (f" ×{n}" if n > 1 else "") for k, n in keys.items()) or "none"))
        print("CONTENT CONTROLS: " + (", ".join(dict.fromkeys(controls)) or "none"))
        return

    if not a.out:
        fail("give OUT.docx (or --list to see what the template asks for).", 2)
    ext_in, ext_out = os.path.splitext(a.template)[1].lower(), os.path.splitext(a.out)[1].lower()
    if ext_out not in (".docx", ".docm"):
        fail("OUT must end in .docx (or .docm for a macro template).")
    if os.path.abspath(a.out) == os.path.abspath(a.template):
        fail("write the filled copy to a NEW file; the template stays as it is.")
    if os.path.exists(a.out) and not a.overwrite:
        fail(f"{a.out} exists. Pass --overwrite only if the user asked to replace it.")

    seen, filled = {}, 0
    for root in parsed.values():
        filled += repeat_rows(etree, root, values, seen)
        filled += fill_controls(etree, root, values, seen)
        for p in root.iter(q("p")):
            filled += fill_paragraph(etree, p, lambda k: lookup(values, k), seen)

    with zipfile.ZipFile(a.out + ".tmp", "w") as out:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename in parsed:
                data = etree.tostring(parsed[info.filename], xml_declaration=True, encoding="UTF-8", standalone=True)
            elif info.filename == "[Content_Types].xml" and ext_in in (".dotx", ".dotm"):
                text = data.decode("utf-8")
                for old, new in MAIN_CT.items():
                    text = text.replace(old, new)
                data = text.encode("utf-8")
            out.writestr(info, data)
    os.replace(a.out + ".tmp", a.out)

    missing = sorted(k for k, n in seen.items() if n and lookup(values, k) is None and not k.startswith("control:"))
    used = {k.split(".", 1)[0] for k in seen}
    unused = sorted(k for k in values if k not in used and not any(s.endswith(f":{k}") for s in seen))
    print(f"FILLED {filled} place(s) → {os.path.abspath(a.out)}"
          + (" (a template, saved as a document)" if ext_in in (".dotx", ".dotm") else ""))
    if unused:
        print("  not in the template (not used): " + ", ".join(unused))
    if missing:
        print("INCOMPLETE: no value for " + ", ".join(f"{{{{{k}}}}}" for k in missing)
              + " — still in the document as written. Ask the user for these; never make them up.")
        sys.exit(1)
    print(f"Next: python check_office.py {json.dumps(a.out)} --render, and look at it.")


if __name__ == "__main__":
    main()
