---
name: skill-creator
description: "Use when the user wants to create, write, improve, fix or test an AI skill — a reusable SKILL.md the AI loads for one kind of task ('make a skill that…', 'turn what we just did into a skill', /createskill, 'my skill never gets used', 'improve this skill', 'test my skill'): writes the skill folder, tries it on real prompts, and improves it from the results. Not for an always-on rule (create-instructions) or a custom agent (create-agent)."
argument-hint: <what the skill should do>
license: Apache-2.0
allowed-tools: Read, Write, Edit, Glob, Grep, Agent, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  version: '1.0'
  icon: sparkles
  keywords: skill, create skill, new skill, make a skill, write a skill, SKILL.md, improve skill, fix skill, test skill, skill not triggering, skill never used, description, turn this into a skill, reusable workflow
---

# Creating and improving skills

A skill is a folder with a `SKILL.md`: a name and description the AI always
sees, and instructions it reads only when a task matches. Your job is to find
where the user is — an idea, a draft, a skill that misbehaves — and move it
forward: understand it, write it, try it, improve it. (Adapted from
Anthropic's skill-creator, Apache-2.0.)

Many users are researchers, not programmers. Talk about "the skill", "test
prompts" and "results"; explain a term like *frontmatter* the first time if
you need it at all.

## 1. Understand what it should do

Take what you can from the conversation first: when the user says "turn this
into a skill", the steps, tools, corrections and output format are already in
the chat. You need three things:

- what the skill makes or does, and in what form;
- when it should be used (the phrases and situations);
- what a good result looks like.

When the request already answers these, write the skill. When it is too
vague to write anything useful ("a skill for my thesis"), ask one short round
of questions (AskUserQuestion) about what it should do, then write. Never ask
permission to create, save or edit the skill: the request is the permission.

**Where it goes:** the project, `.multilo/skills/<name>/SKILL.md`, unless the
user says it is for every project ("all my projects", "everywhere"), which
means their own skills: `~/.agents/skills/<name>/SKILL.md`, the shared
agent-skills folder. Write it there with the Write tool.

**Improving a skill that exists:** find it first and edit it in place, keeping
its folder and `name`.
- Project: `Glob` `.multilo/skills/*/SKILL.md`. Personal: the same under
  `~/.agents/skills/`, and older ones under `$MULTILO_CONFIG_DIR/skills/`
  (edit those where they are).
- A built-in Multilo skill is read-only. To change how it behaves in a
  project, copy it to `.multilo/skills/<same name>/` and edit the copy: a
  project skill takes the built-in's place there.
- "My skill never gets used" is almost always the description. Read section 3,
  rewrite the description, and leave the body alone unless it is wrong too.

## 2. Write it

Read `references/SKILL_AUTHORING.md` before writing your first skill in a
conversation. Start a new skill with the helper, which makes the folder and a
valid template:

    python "${CLAUDE_SKILL_DIR}/scripts/init_skill.py" <name> --dir <skills folder>

The essentials:
- **Name:** lowercase-hyphen, under 64 characters, verb-led where it reads
  well (`plate-reader-methods`, `check-citations`); the folder has the same name.
- **Body:** imperative steps, and the reason behind each rule instead of
  ALL-CAPS MUSTs. Under ~500 lines; move depth into `references/<topic>.md`
  and say when to read it.
- **Scripts:** when the work is the same every time (renaming files, parsing a
  format, checking a list), write it once in `scripts/` (stdlib Python where
  possible) and tell the body to run it with
  `python "${CLAUDE_SKILL_DIR}/scripts/<file>.py"`. Every run then reuses it
  instead of rewriting it.
- **Multilo:** `version`, `icon`, `keywords` and `file-types` go under
  `metadata:`. Shell-injection syntax (an exclamation mark before a
  backticked command, run on load by some skill runners) is never run here,
  so write that step as an instruction instead.

Then check it:

    python "${CLAUDE_SKILL_DIR}/scripts/quick_validate.py" <skill folder>

It also checks that every bundled Python script parses, so don't run
`py_compile` (it leaves a `__pycache__` folder in the skill). Fix everything it
reports before you hand the skill over.

## 3. The description decides whether it is ever used

The AI sees only the name and description until a task matches, and the usual
failure is a skill that never loads. Say what it does AND when to use it, with
the words users actually type, leaning a little pushy ("Use whenever…, even if
they don't say X"). End with a "Not for …" line naming the nearest other skill,
so it does not load for near misses. Keep it under 1024 characters, with no
`<` or `>`.

## 4. Try it

Test when the user asks you to ("test it", "check it works", "try it on my
file"). Read `references/test-loop.md` and follow it: 2–3 realistic prompts
saved in the skill's `evals/evals.json`, each run once with the skill and once
without it (or with the old version), graded and summed up by
`scripts/evals.py benchmark`, then improve and run again.
Each test is two full runs, so when the user did not ask, don't run them: offer
them in one line at the end ("Want me to test it on a few example requests?").

## 5. Hand it over

Say, in a few lines:
- where the skill is (a link to its `SKILL.md`) and what it does;
- when it will be used, and that the user can also run it as `/<name>`;
- what the tests showed, if you ran them;
- that **Customize → Skills → <name> → Optimize description** can tune when it
  is used, by testing the description on should- and should-not-use requests.
