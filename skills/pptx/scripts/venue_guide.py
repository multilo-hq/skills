# venue_guide.py — what a meeting asks of an oral talk, before the deck is planned.
#
#   python venue_guide.py              the venues known here
#   python venue_guide.py sfn          one venue's rules, with sources
#
# The rules come from the organisers' own pages (venues.json, dated). Meetings
# change them every year: say so, and have the user check their acceptance
# email. Never put a venue's logo on a slide; their official template, if the
# user downloads it, goes in TEMPLATE.
import json
import sys
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent / "venues.json").read_text(encoding="utf-8"))


def main(argv):
    venues = DATA["venues"]
    if not argv:
        print("Venues: " + ", ".join(f"{k} ({v['name']})" for k, v in venues.items()))
        print("No match? Use the user's own numbers (minutes, minimum font) — and ask for them.")
        return 0
    key = argv[0].lower()
    v = venues.get(key) or next((x for k, x in venues.items() if key in x["name"].lower()), None)
    if v is None:
        print(f"No profile for {argv[0]!r}. Known: {', '.join(venues)}. Ask the user for the slot length and any required slides.")
        return 1
    print(f"{v['name']} (checked {DATA['checked']}; meetings change rules yearly — the user's acceptance email wins)")
    print(f"  slot: {v['slot']}")
    print(f"  plan for: {v['minutes']} min of speaking → about {max(1, v['minutes'] // 2)}–{v['minutes']} main slides")
    print(f"  slides: {v['aspect']}" + (f", {v['resolution']}" if v.get("resolution") else ""))
    print(f"  smallest text: {v['min_pt']} pt — {v['min_pt_note']}  (set MIN_PT = {v['min_pt']})")
    if v["required"]:
        print(f"  REQUIRED: {', '.join(v['required'])} — {v.get('required_note', '')}")
    if v["forbid"]:
        print(f"  NOT ALLOWED: {'; '.join(v['forbid'])}")
    print(f"  files: {v['files']}")
    print(f"  official template: {v['template']}")
    print("  sources: " + "  ".join(v["sources"]))
    print(f"Set VENUE_PROFILE = \"{key}\" in the builder copy: it applies the minimum size and checks the required slides.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
