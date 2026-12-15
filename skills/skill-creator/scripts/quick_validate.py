"""Check a skill folder before handing it over.

    python quick_validate.py <skill folder>

Prints one line per problem and exits 1 when there is any; prints "OK: <name>"
and exits 0 when there is none. The checks are the ones Multilo's skill lint
makes, following the Agent Skills specification: one SKILL.md with frontmatter, a
name that matches the folder, a description that says when to use the skill,
known top-level keys, a lean body, every bundled file the body names
actually there, and every bundled Python script parsing. Stdlib only; writes
nothing.
"""
import os
import re
import sys

KNOWN_KEYS = {"name", "description", "license", "allowed-tools", "argument-hint", "user-invocable",
              "compatibility", "metadata", "disable-model-invocation", "model", "context", "agent", "arguments"}
EXTRAS = {"version", "icon", "keywords", "file-types"}  # belong under metadata:
WHEN = re.compile(r"\b(use (this |it )?(when|whenever|for|if|to)|whenever|when the user|when (you|i|someone)|trigger)", re.I)
TODO = re.compile(r"\bTODO\b")


def parse(text):
    m = re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)(.*)$", text, re.S)
    if not m:
        return None, text
    fields, lines, i = {}, m.group(1).split("\n"), 0
    while i < len(lines):
        km = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", lines[i])
        i += 1
        if not km:
            continue
        key, val = km.group(1), km.group(2).strip()
        if val in (">", "|", ">-", "|-", ">+", "|+") or val == "":
            block = []
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            val = (" " if val.startswith(">") else "\n").join(b for b in block if b) if val else val
        elif len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
            val = val[1:-1]
        fields[key] = val
    return fields, m.group(2)


def validate(folder):
    problems = []
    folder = os.path.abspath(folder)
    skill_md = os.path.join(folder, "SKILL.md")
    if not os.path.isfile(skill_md):
        return [f"no SKILL.md in {folder}"], None
    others = [f for f in os.listdir(folder) if f.lower() == "skill.md" and f != "SKILL.md"]
    if others:
        problems.append(f"more than one SKILL.md: {others}")
    with open(skill_md, encoding="utf-8") as f:
        text = f.read()
    fm, body = parse(text)
    if fm is None:
        return ["SKILL.md has no frontmatter (a --- block with name and description)"], None

    name, folder_name = fm.get("name", ""), os.path.basename(folder)
    if not name:
        problems.append("no name")
    else:
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
            problems.append(f"name {name!r}: use lowercase letters, digits and single hyphens")
        if len(name) > 64:
            problems.append(f"name is {len(name)} characters (64 at most)")
        if name != folder_name:
            problems.append(f"name {name!r} differs from the folder {folder_name!r}")

    desc = fm.get("description", "")
    if not desc:
        problems.append("no description")
    else:
        if len(desc) > 1024:
            problems.append(f"description is {len(desc)} characters (1024 at most)")
        if re.search(r"[<>]", desc):
            problems.append("description contains < or >")
        if len(desc) < 40:
            problems.append(f"description is {len(desc)} characters: too short to say what it does and when")
        if not WHEN.search(desc):
            problems.append("description does not say WHEN to use the skill ('Use when the user …')")
        if TODO.search(desc):
            problems.append("description still has a TODO")

    for k in fm:
        if k in EXTRAS:
            problems.append(f"{k}: move it under metadata:")
        elif k not in KNOWN_KEYS:
            problems.append(f"unknown top-level key {k!r}")

    n = body.count("\n")
    if n > 500:
        problems.append(f"body is {n} lines: move detail into references/ (~500 at most)")
    if TODO.search(body):
        problems.append("body still has a TODO")
    # The same pattern Multilo's loader neutralises (project-context.ts), so this
    # flags exactly the text that would be replaced: also "`#DIV/0!`, `#REF!`".
    if re.search(r"!`[^`\n]{1,500}`", body):
        problems.append("an exclamation mark right before a backtick: Multilo replaces it with a note "
                        "(shell injection is never run); reword it, or drop the backticks")

    # Bundled Python must at least parse. compile() in memory, so no
    # __pycache__ is left inside the skill (py_compile writes one, and the
    # agent then asks to delete it).
    for dirpath, _dirs, files in os.walk(os.path.join(folder, "scripts")):
        for f in sorted(files):
            if f.endswith(".py"):
                p = os.path.join(dirpath, f)
                # Skill-relative, POSIX-style ("scripts/check.py") — the way the
                # SKILL.md body names it and every other message here prints it,
                # not "scripts\check.py" on Windows.
                rel = os.path.relpath(p, folder).replace(os.sep, "/")
                try:
                    with open(p, encoding="utf-8") as fh:
                        compile(fh.read(), p, "exec")
                except SyntaxError as e:
                    problems.append(f"{rel} line {e.lineno}: {e.msg}")
                except (OSError, UnicodeDecodeError) as e:
                    problems.append(f"{rel}: cannot read ({e})")

    for rel in sorted(set(re.findall(r"\b((?:scripts|references|assets)/[\w./-]+\.\w+)", body))):
        if not os.path.isfile(os.path.join(folder, rel)):
            problems.append(f"{rel} is named in the body but does not exist")
    return problems, name


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python quick_validate.py <skill folder>", file=sys.stderr)
        return 2
    problems, name = validate(argv[0])
    for p in problems:
        print(f"- {p}")
    if problems:
        return 1
    print(f"OK: {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
