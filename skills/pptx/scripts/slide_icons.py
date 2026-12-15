# slide_icons.py — find icons for the slides builder (lucide, ISC licence).
#
#   python slide_icons.py search WORD [WORD …]   icon names containing every word
#   python slide_icons.py path                   the full path to set as ICONS
#
# Names are lucide's (https://lucide.dev): "flask-conical", "chart-line", "users".
import json
import sys
from pathlib import Path

ICONS = Path(__file__).resolve().parent / "icons" / "lucide.json"


def main(argv):
    if argv[:1] == ["path"]:
        print(ICONS)
        return 0
    if len(argv) < 2 or argv[0] != "search":
        print(open(__file__, encoding="utf-8").read().split("\n\n", 1)[0])
        return 2
    names = sorted(json.loads(ICONS.read_text(encoding="utf-8"))["icons"])
    words = [w.lower() for w in argv[1:]]
    hits = [n for n in names if all(w in n for w in words)]
    if not hits:
        print(f"No icon name contains {' '.join(words)!r}. Try a shorter or plainer word "
              "(chart, book, user, flask, globe, check, clock, target, leaf, heart).")
        return 1
    print(f"{len(hits)} icon(s): " + ", ".join(hits[:80]) + (" …" if len(hits) > 80 else ""))
    print(f"ICONS = {json.dumps(str(ICONS))}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
