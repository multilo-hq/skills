"""wordcount.py — how long a draft is, section by section, against its targets.

    python wordcount.py DRAFT.md [--target N]

Counts the words of a Markdown draft under each heading (# to ###). The
targets live in the draft's front matter, which the editor and the exported
document don't show, keyed by heading text:

    ---
    title: Sleep and working memory
    targets:
      Introduction: 400
      Competing accounts of X: 600
    ---

An HTML comment on the line after a heading (`<!-- target: 600 -->`) is still
read, for older drafts, but the editor shows such comments as code.

Citation markers ([@key], [1], (Smith, 2020)), comments, tables' pipes,
images and the reference list (a heading named References, Bibliography or
Works cited, and everything after it) are not counted, so the number is the
prose a reader reads. --target is the whole draft's goal; without it, the sum
of the section targets is used.

Chinese and Japanese are counted the way Word counts them, one word per
character; Thai, Lao, Khmer and Burmese, written without spaces, are estimated
at one word per four letters. Without this a whole paragraph in those scripts
counted as one word and a section never reached its target.

Prints JSON: total, target, percent, every section with its words and target,
`next` — the first section still under 90% of its target, which is where
writing continues — and `duplicates`, pairs of headings that look like the same
section twice ("Introduction to X" and "Overview of X") — and
`abstractCitations`, the citations found under an Abstract heading, each with
its text. An abstract summarises the paper's own work and cites nothing (APA,
ICMJE and most journals), so this must be 0 before the draft is handed over.
Exit 0 = counted, 1 = failed, 2 = bad usage.
"""

import json
import re
import sys

REFS = re.compile(r"^(references|bibliography|works cited|reference list)\b", re.I)
HEAD = re.compile(r"^(#{1,3})\s+(.*?)\s*#*\s*$")
TARGET = re.compile(r"<!--\s*target:\s*(\d+)\s*-->", re.I)
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f]")
UNSPACED = re.compile(r"[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]+")   # Thai, Lao, Myanmar, Khmer
# The Abstract heading itself ("Abstract", "2. Abstract", "Structured abstract"),
# not any heading that contains the word ("Abstract reasoning task").
ABSTRACT = re.compile(r"^\s*(?:\d+[.)]?\s*)?(?:structured\s+)?abstract\s*[:.]?\s*$", re.I)
MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|spring|summer|autumn|fall|winter"
CITATION = re.compile(
    r"\[[^\]]*\]?\]\(#ref-[^)]*\)"                                     # [(Smith, 2020)](#ref-smith) — citeInsert
    r"|\[@[^\]]+\]"                                                    # [@smith2020]
    r"|\[\d{1,3}(?:\s*[,–-]\s*\d{1,3})*\]"                                # [1], [2-4], [1, 3]
    r"|\((?:(?:see|e\.g\.,?|cf\.)\s+)?(?!(?i:" + MONTHS + r")\b)"        # (Smith, 2020), (see Smith et al., 2020, p. 4)
    r"(?:[A-Z][\w'’-]+|(?:van|von|de|der|da|di|le|la)\s)[^()]{0,60}?(?:et al\.)?,?\s"
    r"(?:(?:19|20)\d\d[a-z]?|n\.d\.)(?:,\s*pp?\.\s*\d+(?:[–-]\d+)?)?(?:;[^()]*)?\)"
    r"|[A-Z][\w'’-]+(?: (?:et al\.|and|&) ?[A-Z]?[\w'’-]*)? \((?:19|20)\d\d[a-z]?\)")
# Not a citation, though shaped like one: a phase, a trial registration, a
# date range, a count ("(Phase II, 2021)", "(NCT01234567, 2024)", "(N = 80; 2023)").
NOT_CITATION = re.compile(r"^\((?:(?:phase|wave|cohort|clinicaltrials|covid|uk|us|eu)\b|nct\d|isrctn|actrn|drks|n\s*=)", re.I)


def abstract_citations(text):
    """Citations in an abstract's text; a bracketed pair after "CI" is an interval."""
    body = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    out = []
    for m in CITATION.finditer(body):
        c = m.group(0)
        if NOT_CITATION.match(c):
            continue
        if c.startswith("[") and "](" not in c and re.search(r"(?:\bCI|interval|range)\W{0,4}$", body[:m.start()], re.I):
            continue
        out.append(c)
    return out
FILLER = re.compile(r"\b(introduction|intro|overview|of|to|the|a|an|on|in|and|for|about|basics?)\b", re.I)


def words(text):
    t = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)                 # images
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)              # links keep their text
    t = re.sub(r"\[@[^\]]+\]|\[\d+(?:[,–-]\s*\d+)*\]", " ", t)  # [@key], [1], [2-4]
    t = re.sub(r"\(([A-Z][^()]{0,80}?,?\s(?:19|20)\d\d[a-z]?(?:;[^()]*)?)\)", " ", t)  # (Smith, 2020)
    t = re.sub(r"[|*_`>#~]", " ", t)
    n = len(CJK.findall(t))
    t = CJK.sub(" ", t)
    n += sum(max(1, round(len(m) / 4)) for m in UNSPACED.findall(t))
    t = UNSPACED.sub(" ", t)
    return n + len(re.findall(r"[^\W\d_][\w'’-]*|\d+(?:[.,]\d+)*", t))


def duplicates(headings):
    """Pairs of headings that are the same section twice (Draft Writer's outline check)."""
    seen, out = [], []
    for h in headings:
        core = set(re.sub(r"[^\w\s]", " ", FILLER.sub(" ", h.lower())).split())
        for prev, pc in seen:
            if core and pc and len(core & pc) / len(core | pc) >= 0.8:
                out.append([prev, h])
                break
        seen.append((h, core))
    return out


def front_matter(lines):
    """(targets by lower-cased heading, number of lines the block takes)."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    for end in range(1, len(lines)):
        if lines[end].strip() in ("---", "..."):
            break
    else:
        return {}, 0
    targets, inside = {}, False
    for line in lines[1:end]:
        if re.match(r"^targets\s*:\s*$", line):
            inside = True
            continue
        if inside:
            m = re.match(r"^\s+[\"']?(.+?)[\"']?\s*:\s*(\d+)\s*$", line)
            if m:
                targets[m.group(1).strip().lower()] = int(m.group(2))
                continue
            if line.strip() and not line[0].isspace():
                inside = False
    return targets, end + 1


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    path = argv[0]
    goal = None
    if "--target" in argv:
        try:
            goal = int(argv[argv.index("--target") + 1])
        except (IndexError, ValueError):
            print("--target needs a number of words")
            return 2
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
    except OSError as e:
        print(f"FAILED: cannot read {path}: {e}")
        return 1
    fm_targets, skip = front_matter(lines)
    lines = lines[skip:]
    sections, cur, in_refs = [], {"heading": "(before the first heading)", "level": 0, "target": None, "text": []}, False
    for line in lines:
        h = HEAD.match(line)
        if h:
            if in_refs:
                continue
            sections.append(cur)
            if REFS.match(h.group(2).strip()):
                in_refs = True
                cur = None
                continue
            name = h.group(2).strip()
            cur = {"heading": name, "level": len(h.group(1)), "target": fm_targets.get(name.lower()), "text": []}
            continue
        if in_refs or cur is None:
            continue
        m = TARGET.search(line)
        if m and cur["target"] is None and not "".join(cur["text"]).strip():
            cur["target"] = int(m.group(1))
        cur["text"].append(line)
    if cur is not None and not in_refs:
        sections.append(cur)
    out, abstract_cites, in_abstract = [], [], None
    for s in sections:
        # A structured abstract's parts (### Background, ### Results) belong to it
        # until a heading at its own level or higher.
        if in_abstract is not None and s["level"] <= in_abstract:
            in_abstract = None
        if ABSTRACT.match(s["heading"]):
            in_abstract = s["level"]
        if in_abstract is not None:
            abstract_cites += abstract_citations("\n".join(s["text"]))
        n = words("\n".join(s["text"]))
        if s["level"] == 0 and n == 0:
            continue
        out.append({"heading": s["heading"], "level": s["level"], "words": n, "target": s["target"]})
    total = sum(s["words"] for s in out)
    summed = sum(s["target"] or 0 for s in out)
    target = goal or (summed or None)
    nxt = next((s["heading"] for s in out if s["target"] and s["words"] < 0.9 * s["target"]), None)
    report = {
        "file": path, "total": total, "target": target,
        "percent": round(100 * total / target) if target else None,
        "sections": out, "next": nxt,
        "duplicates": duplicates([s["heading"] for s in out if s["level"] >= 1]),
        "abstractCitations": abstract_cites,
        "done": bool(target) and total >= 0.9 * target and nxt is None,
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
