"""Make a new skill folder with a valid SKILL.md template.

    python init_skill.py <name> --dir <skills folder> [--description "..."] [--scripts] [--references]

<name> is normalised to lowercase-hyphen ("Plate Reader Methods" ->
plate-reader-methods). Refuses to overwrite a folder that already has a
SKILL.md. Prints the path of the new SKILL.md. Stdlib only.
"""
import argparse
import os
import re
import sys

TEMPLATE = """---
name: {name}
description: "{description}"
metadata:
  version: '1.0'
---

# {title}

<!-- Steps in the imperative, with the reason behind each rule. Under ~500 lines;
     move detail into references/<topic>.md and say when to read it. -->

1. TODO: the first step.
"""


def normalise(raw):
    name = re.sub(r"[^a-z0-9]+", "-", raw.strip().lower()).strip("-")
    return re.sub(r"-{2,}", "-", name)[:64].rstrip("-")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("name")
    ap.add_argument("--dir", required=True, help="the skills folder, e.g. .multilo/skills")
    ap.add_argument("--description", default="TODO: Use when the user wants … ('example phrase'). Not for … (other-skill).")
    ap.add_argument("--scripts", action="store_true", help="also make scripts/")
    ap.add_argument("--references", action="store_true", help="also make references/")
    a = ap.parse_args(argv)

    name = normalise(a.name)
    if not name:
        print(f"error: {a.name!r} has no letters or digits to make a name from", file=sys.stderr)
        return 2
    folder = os.path.join(a.dir, name)
    skill_md = os.path.join(folder, "SKILL.md")
    if os.path.exists(skill_md):
        print(f"error: {skill_md} already exists; edit it instead", file=sys.stderr)
        return 1
    os.makedirs(folder, exist_ok=True)
    for sub, wanted in (("scripts", a.scripts), ("references", a.references)):
        if wanted:
            os.makedirs(os.path.join(folder, sub), exist_ok=True)
    desc = a.description.replace('"', "'")
    with open(skill_md, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.format(name=name, description=desc, title=name.replace("-", " ").capitalize()))
    print(skill_md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
