---
name: voice
description: "Use when the user wants their writing voice captured or applied ('learn my writing style', 'make it sound like me', 'use my style in every project'): reads samples of their OWN writing and writes the voice profile Multilo loads into every draft."
license: Apache-2.0
allowed-tools: Read, Write, Edit, Glob, Bash(python "${CLAUDE_SKILL_DIR}/scripts/*), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/*)
metadata:
  default-state: user-invocable-only
  version: '1.0'
  icon: wand-2
  keywords: voice, writing style, my style, sound like me, author voice, tone, learn my voice, style guide, write like me, voice profile
---

# Author voice

A voice is a file: Multilo loads `.multilo/voice.md` (this project) — or, when a
project has none, the user's default `voice.md` in Multilo's settings folder —
into every draft it writes. This skill writes that file from the user's own
writing.

## Procedure

1. **Gather the user's OWN writing.** Ask which files, or use what they named:
   their papers, chapters, reports — not co-authored passages they did not
   write, not sources from `library/`. 3,000+ words across two or more pieces
   gives a solid profile; under 1,500 words, say the profile is tentative.
   Text in Office files or PDFs: take it out first (the `docx` skill's
   `read_office.py FILE --out sample.md`, or `Read` for a PDF) into Markdown.
2. **Measure.** `python "${CLAUDE_SKILL_DIR}/scripts/voice_stats.py" sample1.md
   sample2.md` prints what can be counted: sentence length
   and spread, paragraph length, "I" vs "we" vs impersonal, passive share,
   hedges and boosters, favourite connectives, recurring phrases, and
   representative paragraphs. Ignore phrases that are just the topic ("fake
   news", "soil washing") — they are subject matter, not voice.
3. **Read** two or three passages yourself for what numbers miss: how they open
   a paragraph, how they introduce evidence, how they handle uncertainty, how
   formal the vocabulary is, what they never do.
4. **Write the profile** (format below) with `Write`. Every bullet must be
   specific to THIS author and backed by what you measured or read — "sentences
   of about 18 words, rarely over 35", not "clear and concise".
5. **Say where it went and what it found**, in a few lines, and offer to adjust.

## Where to save it

- **This project** (default): `.multilo/voice.md` in the project.
- **Every project** (the user's default, when they ask for that):
  `$MULTILO_CONFIG_DIR/voice.md` — the shell gives `MULTILO_CONFIG_DIR`. A
  project's own `voice.md` wins over it.
- Replacing an existing profile: `Read` it first and tell the user it will be
  replaced, or merge what still holds.

## The file

```markdown
# Author voice

- **Tone:** …
- **Point of view:** … ("we" for the research team; "I" never; impersonal in Methods)
- **Sentence rhythm:** … (median N words; varies short and long; semicolons rare)
- **Vocabulary:** … (field terms used plainly; avoids …)
- **Evidence and uncertainty:** … (hedges with "suggests", not "proves")
- **Do:** … (3–5 concrete habits)
- **Don't:** … (3–5 things this author avoids)

## Sample

> One short representative paragraph, quoted VERBATIM from their writing.
```

## Never

- Invent a trait the samples do not show, or quote a sample that is not
  verbatim.
- Build a voice from text the user did not write.
