"""voice_stats.py — measurable features of someone's writing, as evidence for a voice profile.

    python voice_stats.py FILE [FILE …] [--json]

Reads plain text or Markdown (convert a .docx first with the word-document
skill's read_office.py --out, and take a PDF's text with Read). Prints what can
be counted rather than guessed: sentence length and its spread, paragraph
length, first person vs "we" vs impersonal, a passive-voice estimate, hedges
and boosters, the connectives the author leans on, recurring phrases, and a
few representative paragraphs to quote. Python standard library only.
"""

import collections
import json
import os
import re
import statistics
import sys

HEDGES = ("may", "might", "could", "suggest", "suggests", "appear", "appears", "likely", "possibly", "perhaps",
          "seem", "seems", "indicate", "indicates", "tend", "tends", "relatively", "somewhat", "potentially")
BOOSTERS = ("clearly", "demonstrate", "demonstrates", "show", "shows", "prove", "proves", "undoubtedly", "certainly",
            "strongly", "significantly", "evidently", "definitely")
CONNECTIVES = ("however", "therefore", "thus", "moreover", "furthermore", "in addition", "in contrast", "consequently",
               "hence", "although", "whereas", "nevertheless", "notably", "in particular", "for example", "for instance",
               "that is", "overall", "in summary", "taken together", "accordingly", "meanwhile", "similarly", "conversely")
PASSIVE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?\w+(?:ed|en)\b", re.I)
STOP = set("""the a an and or of to in on for with by as at from that this these those is are was were be been being it its
which who whom whose their there here than then also into over under between we our us i my me you your they them he she
his her not no but if so such can may might will would should could do does did has have had""".split())


def clean(text):
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)          # frontmatter
    text = re.sub(r"```.*?```", " ", text, flags=re.S)                  # code
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)                   # images
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)                # links → their text
    text = re.sub(r"<[^>]+>", " ", text)
    return text


def paragraphs(text):
    out = []
    for block in re.split(r"\n\s*\n", text):
        b = block.strip()
        if not b or b.startswith(("#", "|", "- ", "* ", ">")) or len(b.split()) < 25:
            continue                                                        # prose only
        out.append(re.sub(r"\s+", " ", b))
    return out


def sentences(par):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z(\"'])", par)
    return [s for s in parts if len(s.split()) >= 3]


def analyse(texts):
    paras = [p for t in texts for p in paragraphs(clean(t))]
    if not paras:
        return None
    sents = [s for p in paras for s in sentences(p)]
    words = [w.lower() for p in paras for w in re.findall(r"[A-Za-z][A-Za-z'-]*", p)]
    n = len(words) or 1
    lens = [len(s.split()) for s in sents] or [0]
    per1 = sum(w in ("i", "my", "me", "mine") for w in words)
    we = sum(w in ("we", "our", "us", "ours") for w in words)
    lower_text = " ".join(paras).lower()
    conn = {c: len(re.findall(rf"\b{re.escape(c)}\b", lower_text)) for c in CONNECTIVES}
    grams = collections.Counter()
    toks = re.findall(r"[a-z][a-z'-]*", lower_text)
    for k in (2, 3):
        for i in range(len(toks) - k + 1):
            g = toks[i:i + k]
            if g[0] in STOP or g[-1] in STOP:
                continue
            grams[" ".join(g)] += 1
    median = statistics.median(lens)
    reps = sorted(paras, key=lambda p: abs(statistics.mean([len(s.split()) for s in sentences(p)] or [0]) - median))[:3]
    return {
        "paragraphs": len(paras), "sentences": len(sents), "words": n,
        "sentenceLength": {"mean": round(statistics.mean(lens), 1), "median": median,
                           "p10": sorted(lens)[len(lens) // 10], "p90": sorted(lens)[(9 * len(lens)) // 10],
                           "stdev": round(statistics.pstdev(lens), 1)},
        "paragraphLengthWords": round(statistics.mean([len(p.split()) for p in paras]), 1),
        "perThousandWords": {"I/my/me": round(1000 * per1 / n, 1), "we/our/us": round(1000 * we / n, 1),
                             "hedges": round(1000 * sum(w in HEDGES for w in words) / n, 1),
                             "boosters": round(1000 * sum(w in BOOSTERS for w in words) / n, 1)},
        "passiveShareOfSentences": round(sum(bool(PASSIVE.search(s)) for s in sents) / (len(sents) or 1), 2),
        "questionsPerHundredSentences": round(100 * sum(s.rstrip().endswith("?") for s in sents) / (len(sents) or 1), 1),
        "semicolonsPerHundredSentences": round(100 * sum(s.count(";") for s in sents) / (len(sents) or 1), 1),
        "connectives": dict([(c, k) for c, k in sorted(conn.items(), key=lambda x: -x[1]) if k][:12]),
        "recurringPhrases": [g for g, c in grams.most_common(40) if c >= 3][:15],
        "representativeParagraphs": reps,
    }


def main(argv):
    files = [a for a in argv if not a.startswith("--")]
    if not files:
        print(__doc__)
        return 2
    texts = []
    for f in files:
        if os.path.splitext(f)[1].lower() in (".docx", ".pdf", ".pptx", ".doc"):
            print(f"SKIPPED {f}: take its text first (word-document skill read_office.py --out, or Read for a PDF).")
            continue
        with open(f, encoding="utf-8", errors="replace") as fh:
            texts.append(fh.read())
    r = analyse(texts)
    if not r:
        print("NOT ENOUGH PROSE: no paragraphs of 25+ words. A voice needs the author's own running text "
              "(a paper, a chapter, a report) — headings, lists and tables say little about it.")
        return 1
    if "--json" in argv:
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return 0
    sl, pk = r["sentenceLength"], r["perThousandWords"]
    print(f"{r['words']} words, {r['sentences']} sentences, {r['paragraphs']} prose paragraphs.")
    if r["words"] < 1500:
        print("NOTE: under 1,500 words — the profile will be tentative; say so, or ask for more samples.")
    print(f"Sentence length: median {sl['median']} words (10% under {sl['p10']}, 10% over {sl['p90']}; spread {sl['stdev']}).")
    print(f"Paragraphs: about {r['paragraphLengthWords']} words.")
    print(f"Per 1,000 words: I/my {pk['I/my/me']}, we/our {pk['we/our/us']}, hedges {pk['hedges']}, boosters {pk['boosters']}.")
    print(f"Passive in about {int(100 * r['passiveShareOfSentences'])}% of sentences; "
          f"{r['questionsPerHundredSentences']} questions and {r['semicolonsPerHundredSentences']} semicolons per 100 sentences.")
    if r["connectives"]:
        print("Connectives it leans on: " + ", ".join(f"{c} ({k})" for c, k in r["connectives"].items()))
    if r["recurringPhrases"]:
        print("Recurring phrases: " + "; ".join(r["recurringPhrases"]))
    print("\nRepresentative paragraphs (quote one verbatim as the sample):")
    for i, p in enumerate(r["representativeParagraphs"], 1):
        print(f"\n[{i}] {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
