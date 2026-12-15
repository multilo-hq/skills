---
name: create-agent
description: "Use when the user wants to create or save a custom agent for the Agents panel ('make an agent that…', 'turn this into an agent', /createagent), or keeps repeating the same specialised task. Writes the agent file. Not for running an existing agent."
license: Apache-2.0
allowed-tools: Read, Write, Edit
metadata:
  default-state: user-invocable-only
  version: '2.0'
  icon: hammer
  keywords: create agent, custom agent, make an agent, turn into an agent, save as agent, reusable agent, persona, agent mode, createagent
---

# Create a custom agent

Help the user crystallize a repeatable job into a reusable custom agent. An
agent is a Markdown file with YAML frontmatter and an instruction body —
and your job is the thinking around it: figure out what the agent should be,
write a strong spec, and refine it. For the broader "which customization
primitive?" question, see the `agent-customization` skill.

## Step 1 — Extract from the conversation

Before asking anything, look at what just happened. If the user has been working in
a specialized way — repeatedly asking for the same kind of transform, holding a
persona, restricting to certain file types, or applying a consistent rule — that IS
the agent. Generalize it. Pull out:
- **The job**: the one task this agent does (a tone rewrite, a citation check, a
  methods-section critique, a translation…).
- **Run style**: is it a fast single-pass transform whose output REPLACES the
  selection (`singlePass: true`), or a multi-step agent that reads the document
  and reports/inserts (the default)?
- **Contracts**: what must be PRESERVED (meaning, facts, numbers, citation links)
  and what the OUTPUT should be (for rewrites, end with "Output ONLY the rewritten
  text").
- **Surface**: which document types it applies to (markdown/pdf/word/data/slides),
  if any.
- **Variants**: the same job at different strengths (Light/Standard/Strict) →
  `modes` on one agent (below). Genuinely different jobs → separate agent files.

## Step 2 — Clarify only if needed

If a clear specialization already emerged, skip ahead — don't interrogate the user.
Only when it's genuinely ambiguous, ask the few things that matter:
- What job should this agent do?
- When should it be picked over just chatting?
- Which run style, and may Multilo hand work to it on its own, or only when the
  user picks it (`infer: false`)?

## Step 3 — Write the agent file

`Write` it to `.multilo/agents/<name>.md` in the project, or to
`$MULTILO_CONFIG_DIR/agents/<name>.md` for an agent available in every project
(the shell gives `MULTILO_CONFIG_DIR`). `<name>` is a lowercase slug. The body
is the agent's complete, self-contained system prompt: task, rules,
preservation contract, output contract.

```markdown
---
name: methods-critic
description: Critiques a Methods section for reproducibility gaps — use when the user asks whether their methods are complete. (One line: when to pick this agent.)
title: Methods critic
icon: flask-conical
category: review
infer: true
readonly: true
---

You review a Methods section for what another researcher would need to repeat
the work. …
```

Fields (only `name` and `description` are required):
- `title`, `icon`, `category`, `keywords` — how its card shows in the Agents panel.
- `singlePass: true` — a rewrite whose output replaces the selection (it then
  needs an open document). Default: a full agent run with tools.
- `requiresDoc: true` — it needs an open document to work on.
- `infer: false` — only when the user picks it; Multilo never hands it work on its own.
- `readonly: true` — it may not change files; `tools` (an allow-list) and
  disallowedTools narrow its tools further; `model` (default `inherit`);
  maxTurns caps how long it runs.
- initialPrompt — for a full agent run: the first message the
  card sends when the user clicks Run. The chat then runs AS this agent: the
  body is its system prompt for every reply. Without it, Run sends the body
  itself as the first message. Not used when another agent delegates to it.
- `modes` (Multilo only — the other agent products have no equivalent) — a mode
  picker on the card for the same agent at different strengths: a JSON array of
  `{"label": "Light", "description": "…", "prompt": "…"}`, optionally with
  defaultMode naming one label. The picked mode's prompt is added to the body.
  Leave it out unless there are real levels.

The card appears in the Agents panel, and `Agent {subagent_type: "<name>"}`
runs it. Writing the file asks the user to approve it (it is the AI's own
configuration): say what the agent will do before you write it.

## Step 4 — Iterate

1. After saving, identify the most ambiguous or weakest part of the spec and ask
   the user about just that (don't re-ask what's already clear).
2. Refine it with `Edit` on the same file (same name — no duplicate).
3. When it's solid, summarize what the agent does, give 1-2 example prompts to try
   it, and propose the next customization worth making (a related agent, a skill,
   or a hook — see `agent-customization`).

## Principle

A good agent does ONE job predictably. If the spec is trying to do several things,
split it into separate agents (or modes) rather than one vague catch-all.
