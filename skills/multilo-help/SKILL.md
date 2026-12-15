---
name: multilo-help
description: "Use whenever the user asks about Multilo ITSELF — how to do something in the app, where a setting or feature is, what a feature does, whether Multilo can do X, plans, credits, sign-in, install, updates, projects, AGENTS.md, memory, skills, agents, hooks, MCP, extensions, keyboard shortcuts, or an error the app showed ('how do I … in Multilo', 'where is …', 'can Multilo …', 'why does Multilo …'): answers from Multilo's live docs and links the page. Not for doing the task itself (citing, drafting, editing), general research questions, or a model provider's own API."
license: Apache-2.0
allowed-tools: WebFetch, Read, Glob
metadata:
  version: '1.0'
  icon: life-buoy
  keywords: multilo, how do i, where is, settings, help, docs, documentation, feature, plan, pricing, credits, sign in, connect, install, update, keyboard shortcut, project, agents.md, memory, skills, agents, hooks, mcp, extensions, error, troubleshoot
---

# Answering questions about Multilo

Answer from Multilo's own docs, not from memory: the product changes often,
and a guessed menu or setting sends the user hunting for something that is not
there. The docs are first-party, so `WebFetch` reads them without asking, whatever
the Web access setting. Where you have no `WebFetch` of your own, the `web-fetch`
agent reads them for you: give it the URL(s) below and the user's question, and
answer from its report. Always fetch them: start with step 1, not with a guess or
the bundled map.

1. **Find the page.** Fetch `https://www.multilo.com/llms.txt` (once per chat:
   reuse it for follow-ups). Its `## Documentation` part lists every page with
   a one-line summary and a Markdown link. Pick the one or two pages that cover
   the question.
2. **Read it.** Fetch the page's Markdown,
   `https://www.multilo.com/docs/<page>.md`, with a `prompt` that names what
   you need ("how to sign in when a firewall blocks the browser"). Read a
   second page only when the first points to it for the part you need.
3. **Answer** in a few short steps, in the docs' own words for buttons, menus
   and settings (**Settings → Account**, **Paste connection key**), and end with
   the page: `[<title>](https://docs.multilo.com/<page>)`.

## When the docs don't cover it

- A page that says **"This page is being written"** has no answer yet. Say so,
  link it, and give only what you can see for certain in this session.
- When no page covers the question, say the docs don't cover it. Use the
  closest documented feature or term, and say that it is the closest one.
- Never invent a menu, button, setting or shortcut. A wrong path costs the user
  more than "the docs don't say".

## When the app and the docs disagree

What you can see in this session wins: your own tools, the project's
`.multilo/` files, an error the app just showed. Say that the docs differ and
go by the app.

## When the docs cannot be read

Only after a fetch of `llms.txt` or the page has returned an error
(offline, a blocked network): read `references/docs-map.md` to name the right
page, link it, and say you could not read it just now. Never say the docs could
not be read without a failed fetch to show for it, and do not answer
from a map summary as if you had read the page.
