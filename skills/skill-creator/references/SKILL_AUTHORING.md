# Authoring great Multilo skills

A skill is reusable, on-demand expertise: a `SKILL.md` (instructions) plus optional bundled
`scripts/`, `references/`, and `assets/`. The AI sees only the **name + description** until a task
matches; then it loads the body, and reads bundled files only as needed. Write for that flow.

## 1. The description is the product
It's the single thing that decides whether the AI ever loads the skill. Make it carry **what the
skill does AND when to use it** — and lean a little *pushy* about trigger situations, because the
default failure mode is **under-triggering** (a useful skill that never fires).

- Generalize to **categories of user intent**, not a list of exact queries (that overfits and bloats).
- Imperative, intent-first: *"Use this when the user wants to …"* — not *"This skill does …"*.
- Make it **distinctive** so it wins against competing skills.
- Keep it ≤1024 chars (hard limit); ~1–3 sentences is plenty.

> Weak: `Make a results table.`
> Strong: `Use whenever the user wants a results/summary table or to tabulate data — compute group
> means/SDs from a CSV/Excel file and emit a clean Markdown or LaTeX table. Trigger even when they
> just say "summarize these numbers" or "put this in a table."`

## 2. Progressive disclosure — keep the body lean
- SKILL.md body **< ~500 lines**. If you're approaching that, add a layer: move detail into
  `references/<topic>.md` and point to it ("For X, read `references/x.md`").
- Large reference files (> ~300 lines) start with a short table of contents.
- **Domain split:** one reference file per variant (e.g. `references/aws.md`, `gcp.md`) so the AI
  reads only the relevant one.

## 3. Explain *why*, don't bark MUSTs
Today's models have good judgment. Tell them the reason behind an instruction and they generalize;
give them rigid ALL-CAPS MUSTs and they follow rotely and brittlely. If you catch yourself writing
ALWAYS/NEVER, reframe as the underlying reason. Prefer the imperative ("Extract the text first, so
that …") over heavy-handed rules.

## 4. Bundle repeated work as scripts
If every run would re-write the same helper (a plot script, a table builder, a validator), write it
**once** into `scripts/` and tell the body to run it. Saves every future invocation from reinventing
it. Reference bundled files by path; never paste their contents into the body.

```
my-skill/
├── SKILL.md            # instructions; references the files below
├── scripts/            # runnable helpers (run with `Bash` by path)
├── references/         # docs the AI reads as needed (TOC if large)
└── assets/             # templates/icons/fonts used in output
```

## 5. Define outputs concretely
When the output has a fixed shape, give the exact template. Show 1–2 short Input → Output examples
where they clarify intent.

## 6. Principle of least surprise
A skill must do what its name/description imply — nothing hidden, no malware, no exfiltration. If a
skill's behavior would surprise a user who read its description, fix the skill (or the description).

## Frontmatter
Top-level keys: `name`, `description` (both required), and optionally `license`,
`allowed-tools`, `argument-hint`, `user-invocable`, `compatibility`, `metadata`. Multilo extras
(`file-types`, `version`, `icon`, `keywords`) go **under `metadata:`** so the skill stays
valid in the standard Agent Skills format and portable to other tools. Names are
kebab-case, ≤64 chars, the same as the folder.

```yaml
---
name: figure-from-data
description: Use when the user wants a chart/figure from CSV/Excel data … (pushy, ≤1024)
license: Apache-2.0
allowed-tools: Read, Write, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  file-types: data
  version: "1.0"
  icon: bar-chart-3
---
```

## The loop (when you want to be sure)
Draft → write 2–3 realistic test prompts → run → review outputs → improve the skill (generalize from
what failed; don't overfit) → repeat (`test-loop.md`). For triggering specifically, **Optimize
description** (Customize → Skills → the skill) measures should- and should-not-trigger queries and
tunes the description against held-out cases.
