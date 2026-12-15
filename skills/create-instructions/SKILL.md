---
name: create-instructions
description: "Use when the user wants a rule the AI should ALWAYS follow in this project ('always do X', 'never Y', 'in this project we…', /create-instructions), or keeps correcting it the same way. Saves it to .multilo/AGENTS.md. Not for a one-off edit."
license: Apache-2.0
allowed-tools: Read, Write, Edit
metadata:
  default-state: user-invocable-only
  version: '2.0'
  icon: book-open
  keywords: instructions, project rule, convention, always do, never do, preference, style guide, AGENTS.md, custom instructions, create-instructions
---

# Create a project instruction

Capture a durable rule and make it always-on for this project. Instructions live
in `.multilo/AGENTS.md` and are injected into chat, the agent and subagents
on every turn — so reserve them for guidance that genuinely applies to ALL work
here. For the "which primitive?" question (instruction vs skill vs hook), see the
`agent-customization` skill.

## Step 1 — Extract from the conversation

Look at what just happened before asking. If the user has been correcting the AI or
repeatedly asking for the same thing ("always cite with…", "never use first
person", "keep sections in this order"), that recurring correction IS the
instruction — generalize it. Pull out:
- The corrections or preferences they voiced
- Conventions they referenced (terminology, citation style, structure, tone)
- Things they told the AI to stop doing

## Step 2 — Clarify only if needed

If a clear rule already emerged, skip ahead. Only when it's ambiguous, ask the few
things that matter:
- Is this a hard rule or a soft preference? (phrase it accordingly)
- Does it apply to all work here, or only a certain kind of document/section?
- Is it truly project-wide, or really a one-off for the current task?

If it's a one-off → just do it, don't save an instruction. If it's an on-demand
procedure with steps → make a **skill** instead.

## Step 3 — Save it

Instructions are files; write them with `Write` (or `Edit` to change one).
- **A focused rule-set** (preferred): `.multilo/instructions/<name>.instructions.md`
  in the project, `<name>` a short kebab-case title. It shows as its own card
  (a project can have several instruction files):

  ```markdown
  ---
  name: citation-rules
  description: How citations work in this project (one line, shown in the list)
  ---

  Cite every empirical claim from the project library, not from memory — …
  ```
- **The project's single combined rules file**: `.multilo/AGENTS.md`. Add to it
  with `Edit` (`Read` it first) rather than replacing what is there.

Writing either file asks the user to approve it (it changes how the AI behaves
here): show the rule before you write it.

Give each file a focused title rather than dumping everything into one. Prefer
stating the WHY over a bare ALL-CAPS command — the model generalizes better
from a reason than from a rigid MUST.

Good instruction (concrete + reason):
> Cite every empirical claim from the project library, not from memory — this is a
> research project and unsupported numbers must never be asserted as fact.

Weak instruction (vague):
> Be accurate.

## Step 4 — Iterate

1. After saving, identify the most ambiguous part and ask the user about just that.
2. Refine it with `Edit` on the same file.
3. When solid, summarize what the instruction now enforces, give an example prompt
   to see it in action, and propose the next customization worth making (a related
   instruction, a skill, or a hook — see `agent-customization`).

## Principle

Always-on instructions cost context on every turn — keep them few and high-value.
Anything task-specific belongs in a skill the AI loads on demand, not here.
