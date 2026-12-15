# Multilo skills

The skills built into [Multilo](https://www.multilo.com/). A skill is a folder with a `SKILL.md` file: instructions, and often scripts and reference files, that an AI agent loads when a task calls for it. In Multilo these skills are already installed and stay up to date with the app. They're published here so you can read how they work and use them as examples for your own.

Each skill follows the [Agent Skills](https://agentskills.io/) format: a `SKILL.md` with a `name` and a `description` that says when to use it.

## Skills

**Research and writing**

| Skill | What it does |
|---|---|
| [doc-coauthoring](skills/doc-coauthoring) | Writes long documents and paper sections, from a full paper or thesis chapter to a proposal |
| [literature-review](skills/literature-review) | Writes and revises literature reviews and related-work sections from your library |
| [systematic-review](skills/systematic-review) | Runs a systematic or scoping review: protocol, searches, dual screening, PRISMA diagram, data extraction |
| [find-papers](skills/find-papers) | Finds papers and journal lists outside your library |
| [find-research-gap](skills/find-research-gap) | Finds and tests research gaps |
| [research-proposal](skills/research-proposal) | Drafts a research proposal, usually from a gap |
| [research-project-setup](skills/research-project-setup) | Sets up a new paper, thesis, review, grant proposal or report |
| [reviewer-response](skills/reviewer-response) | Writes a response to reviewers |
| [voice](skills/voice) | Captures your writing voice and applies it |
| [zotero](skills/zotero) | Works with Zotero and .bib, .ris or CSL-JSON files |

**Documents, data and figures**

| Skill | What it does |
|---|---|
| [docx](skills/docx) | Reads, edits and makes Word documents |
| [pptx](skills/pptx) | Reads, edits and makes PowerPoint presentations |
| [xlsx](skills/xlsx) | Reads, analyses, edits and makes Excel workbooks |
| [pdf](skills/pdf) | Makes, changes and extracts from PDFs |
| [analyze](skills/analyze) | Analyses, summarises, tests and cleans data files |
| [create-viz](skills/create-viz) | Makes charts and figures from data |
| [figures](skills/figures) | Brings a real figure from a paper in your library into a document |

**Working with Multilo**

| Skill | What it does |
|---|---|
| [agent-customization](skills/agent-customization) | Changes how Multilo's AI behaves in a project: rules, skills, agents, hooks |
| [create-agent](skills/create-agent) | Creates a custom agent |
| [create-instructions](skills/create-instructions) | Adds a rule the AI always follows in a project |
| [loop](skills/loop) | Repeats a task in a chat, on a fixed timer or at the agent's own pace |
| [skill-creator](skills/skill-creator) | Creates, improves and tests skills |
| [import-memory](skills/import-memory) | Brings what another AI assistant knows about you into Multilo |
| [multilo-help](skills/multilo-help) | Answers questions about Multilo itself |

## Using a skill

In Multilo these skills are built in: you don't need to install them. See [Skills](https://docs.multilo.com/skills/overview) for how skills are used and how to [write your own](https://docs.multilo.com/skills/authoring).

To share a skill you've written, publish it as a plugin in [multilo-hq/plugins](https://github.com/multilo-hq/plugins). This repository holds Multilo's built-in skills only, so it doesn't take pull requests for new skills.

Some skills run Python scripts. They expect Python 3 with the packages each script imports.

## Reporting a problem

Open an issue in [multilo-hq/multilo](https://github.com/multilo-hq/multilo/issues).

## License

[Apache License 2.0](LICENSE). Third-party material and its licences are listed in [NOTICE](NOTICE).
