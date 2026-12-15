---
name: agent-customization
description: "Use when the user wants to change how Multilo's AI behaves in their project — a rule, preference, skill, custom agent, hook or connector — or asks why one is ignored ('always do X', 'save this as a skill', 'why isn't my skill firing'). Picks the right one and writes it."
license: Apache-2.0
allowed-tools: Read, Write, Edit, Glob
metadata:
  version: '2.0'
  icon: sliders-horizontal
  keywords: customization, preferences, skill, custom agent, hook, rules, AGENTS.md, voice, integrity, instructions, automation, triggering, not working, debug skill, frontmatter
---

# Agent Customization

Help the user shape how Multilo's AI behaves in their project. The hard part is
almost never writing the file — it's **picking the right primitive** and, when
something "doesn't work," knowing **why a customization never fired**. This skill
covers both.

Every primitive is a plain file you write with `Write` (and change with `Edit`);
there is no separate settings screen to go through. Use this skill to decide *which*
file, then write it; `references/create-instructions.md` and
`references/create-agent.md` walk through the two most common ones (the user
can also type `/create-instructions` or `/create-agent`).

## Decision Flow

Pick by how the behavior should apply, not by what's easiest to write.

| Want… | Primitive | Lives in |
|-------|-----------|----------|
| A rule that applies to **all** AI work in this project (always-on) | **Project rules** | `.multilo/AGENTS.md` |
| Teach the AI **how the user writes**, or non-negotiable **integrity** rules | **Research Config** | `.multilo/voice.md`, `.multilo/integrity.md`, `.multilo/output-style.md` |
| A reusable **procedure** the AI loads on demand for a specific kind of task | **Skill** | `.multilo/skills/<name>/SKILL.md` (project) or global |
| A reusable **command** the user runs as `/<name>` | **Skill** with `disable-model-invocation: true` (a command is a skill the user runs by name) | `.multilo/skills/<name>/SKILL.md` |
| A specialized **agent mode** with its own instructions / tool limits | **Custom Agent** | `.multilo/agents/<name>.md` (see `references/create-agent.md`) |
| **Deterministically** run, block, or check something at a lifecycle event | **Hook** | `"hooks"` in `.multilo/settings.json` (team) or `.multilo/settings.local.json` (just you) |
| Pull in **external sources/tools** (Zotero, arXiv, datasets, MCP servers) | **Connector** | Connectors panel |

Rule of thumb: **guidance** that the model should weigh → rules/voice/skill.
**Enforcement** that must happen regardless of the model's judgment → hook.

## Scope: project vs global

- **This project** (default) → files under the project's `.multilo/`. Travels with
  the project; right for project-specific conventions and team sharing.
- **All projects** (your default) → the same files under `$MULTILO_CONFIG_DIR`
  (the shell gives it): `skills/<name>/SKILL.md`, `agents/<name>.md`,
  `voice.md`, `integrity.md`, `output-style.md`. Right for personal,
  cross-project preferences; a project's own file wins over the global one.

Use the scope the user named ("in all my projects" → global); otherwise
**project** — it's discoverable, versionable with the work, and easy to promote
to global later. Don't ask permission to write what the user asked for: the
request is the permission (the app shows its own approval card where the user's
settings want one).

## Choosing between the close calls

**Rule (`AGENTS.md`) vs Skill?** Does it apply to *most* work here, or only to a
*specific* task? Most → a line in `.multilo/AGENTS.md`. Specific → a skill the AI
loads only when that task comes up. Don't put task-specific procedure in
`AGENTS.md` — it burns context on every turn (see Pitfalls).

**Skill vs Custom Agent?** Same capabilities throughout the task → **skill**. Need
a distinct persona, a restricted toolset, or an isolated run that returns one
result → **custom agent**.

**Skill vs Hook?** A skill *guides* the AI (it may adapt or skip steps). A hook
*enforces* — a command that runs on a real event (PreToolUse, PostToolUse, Stop, …)
and can block a tool call, add context, or keep the agent going ("run the tests
before you stop") every time, regardless of what the model decides. "Always / never / before / after X happens"
→ hook. "When doing X, work like this" → skill.

**Voice/Integrity vs Rules?** Author voice and integrity are first-class Research
Config (injected into chat, the agent, subagents and inline suggestions,
with integrity enforced even when blank). Use them for *how it sounds* and *what's
allowed*. Use `AGENTS.md` for everything else project-wide.

## Creating it

1. **Scope**: the one the user named, otherwise project — see above.
2. **Pick the primitive** from the Decision Flow.
3. **Write the file** (`Read` it first if it exists, and `Edit` rather than
   replace):
   - Skill → load the `skill-creator` skill: it writes
     `.multilo/skills/<name>/SKILL.md`, checks it, and can test and improve it.
   - Custom agent → `.multilo/agents/<name>.md` — read `references/create-agent.md`.
   - Rules → `.multilo/AGENTS.md` or `.multilo/instructions/<name>.instructions.md`
     — read `references/create-instructions.md`.
   - Command → a skill (the `skill-creator` skill) with
     `disable-model-invocation: true`, so it runs only when the user types
     `/<name>`. Existing `.multilo/prompts/<name>.prompt.md` files still run and
     can be edited; don't write new ones.
   - Voice → the `voice` skill. Integrity / output-style → write the matching
     `.multilo/*.md` (or use the Research Config panel).
   - Hook → add it under `"hooks"` in `.multilo/settings.json` or
     `.multilo/settings.local.json` (shape below), then ask the user to review it
     with `/hooks` — a project's hook does not run until they do.
   Writing an agent's configuration — anything under `.multilo/` such as agents,
   skills, instructions, prompts, `settings.json` and `AGENTS.md`, or under
   `$MULTILO_CONFIG_DIR` — always asks the user to approve it, because it changes
   how the AI behaves. Say what you are about to write and why, then write it.
4. **Validate**: file is in the right place; frontmatter is well-formed; the
   `description` actually names the trigger situations; the skill/agent shows up in
   its list. If it doesn't appear, jump to Troubleshooting.

### Hook shape

Hooks live under `"hooks"` in a settings file: event → matcher → a `hooks` list
of `type: "command"` entries. Other agent tools use this same shape, so a hook
written for one of them works here unchanged:

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash",
        "hooks": [ { "type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/.multilo/hooks/no-push.py\"" } ] }
    ]
  }
}
```

with `.multilo/hooks/no-push.py`:

```python
import json, sys
call = json.load(sys.stdin)          # session_id, cwd, hook_event_name, tool_name, tool_input, …
if call["tool_input"].get("command", "").lstrip().startswith("git push"):
    print("Pushing is not allowed in this project.", file=sys.stderr)
    sys.exit(2)                        # exit 2 = block; stderr is the reason the agent sees
```

- **Events:** `PreToolUse` and `PostToolUse` (`matcher`: a tool name, `Edit|Write`, a
  regex, or empty for all), `UserPromptSubmit`, `SessionStart`, `Stop`, `SessionEnd`.
- **The command** gets the event as JSON on stdin. Exit 0 = fine (stdout may be
  JSON); exit 2 = block (PreToolUse denies the call, UserPromptSubmit refuses the
  message, Stop keeps the agent going); other codes are reported, not blocking.
- **JSON output** (exit 0): `hookSpecificOutput.permissionDecision` (`allow` / `deny`
  / `ask`), `"updatedInput"`, `"additionalContext"`; or `"decision": "block"` with a `reason`.
  Plain stdout from UserPromptSubmit or SessionStart is added as context.
- **Where:** `.multilo/settings.json` (shared), `.multilo/settings.local.json` (you),
  or the user's settings file (every project). A project's hooks run only in a
  trusted folder, after the user reviews each command with `/hooks`; an edited
  command needs review again. Timeout: `"timeout"` in seconds (default 600).

To **block** a tool or a path, write a deny rule rather than a hook:
`"permissions": { "deny": ["Edit(Drafts/**)", "WebFetch"] }`. To show
the user a message from a hook, print `{"systemMessage": "…"}` on stdout.

The old `.multilo/hooks.json` format is no longer read. Multilo moved its rules
into the settings file once (blocks became deny rules, notices became hooks) and
renamed it `hooks.json.converted`.

## Troubleshooting — "my customization isn't working"

Most failures are discoverability, not logic. Check in this order.

**The description doesn't carry the trigger.** A skill/agent is loaded based on its
`description` alone — the body is invisible until then. If the user's trigger words
aren't in the description, it never fires. **Under-triggering is the #1 failure.**
Fix: make the description name the situations ("Use whenever the user wants X, Y,
or Z…"), generalize to intent categories, and lean a little pushy. (A skill
description allows up to 1024 chars — use them.)

**Frontmatter is silently broken.** Unquoted colons in a value, tabs instead of
spaces, or a `name` that doesn't match the folder slug make the file fail to parse
with **no error**. Quote any description containing a colon. Multilo extras
(`file-types`, `version`, `icon`, `keywords`) go **under `metadata:`**; the
`skill-creator` skill's `quick_validate.py` checks a skill folder.

**The skill is gated to the wrong surface.** A skill with `metadata.file-types`
(e.g. `data`, `pdf`) is **hidden from the index unless a matching document is
open**. If a data-only skill "disappears" while a Markdown file is active, that's
working as designed — open the right file type or widen `file-types`.

**Wrong scope.** A project skill only exists inside that project's `.multilo/`. If
the user expected it everywhere, it needs **global** scope.

**It's the wrong primitive.** If the user said "always" / "every time" / "before"
and built a *skill*, the model can still skip it. That behavior wants a **hook**.
Re-route per the Decision Flow.

**Rules aren't applying.** Project rules load from `.multilo/AGENTS.md`; voice /
integrity from `.multilo/voice.md` / `.multilo/integrity.md`. Confirm the file
exists at that exact path and the project is actually open/active.

## Pitfalls

- **The description is the product.** It's the only thing that decides whether the
  AI ever loads a skill or agent. Spend your effort here. For a skill, the
  `skill-creator` skill has the full craft.
- **Don't bloat always-on context.** Task-specific procedure belongs in a skill the
  AI loads on demand — not in `AGENTS.md`, which is read on every turn. Reserve
  always-on rules for things that genuinely apply to all work.
- **Keep skill bodies lean.** Push depth into `references/` and bundle repeated
  helpers once in `scripts/`; never inline large scripts. (Full doctrine in the
  `skill-creator` skill.)
- **Prefer the right shared layer.** If a rule should hold across many tasks, encode
  it once where it applies broadly, rather than copying it into several skills.

## Skills

Writing, fixing or testing a skill is the `skill-creator` skill's job: load it
(`Skill`) and follow it.
