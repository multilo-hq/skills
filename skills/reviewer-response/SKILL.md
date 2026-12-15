---
name: reviewer-response
description: "Use when the user has peer-review comments and needs a response to reviewers or rebuttal letter ('write the response to reviewers', 'reply to reviewer 2'): point by point, each comment mapped to a real manuscript change. Not for writing the manuscript itself."
license: Apache-2.0
allowed-tools: Read, Edit
metadata:
  default-state: user-invocable-only
  version: '1.0'
  icon: message-square-reply
  keywords: response to reviewers, rebuttal, reviewer response, reviewer comments, reply to reviewers, response letter, peer review, revision, reviewer 1, reviewer 2, point by point
---

# Response to reviewers

Turn a set of reviewer comments into a courteous, itemized response letter that
makes the editor's decision easy.

## When to use
- "Write the response to reviewers"
- "Reply to reviewer 2's comments"
- "Map each comment to what we changed"

## Procedure
1. **Collect inputs.** `Read` the reviewer comments and the revised manuscript.
   List every distinct comment (split multi-part ones).
2. **Open warmly.** A short paragraph thanking the reviewers and summarizing the
   main changes.
3. **Respond per comment**, grouped by reviewer, using this shape for EACH:
   - **Comment**: quote it verbatim (or paraphrase a long one), in italics or a
     blockquote.
   - **Response**: agree where you can; explain politely where you don't.
   - **Change**: exactly what you changed and **where** ("revised §3.2, p. 7;
     added Figure 4"). Quote the new or changed text when it is short.
4. **Be honest.** If a change wasn't made, give a clear, evidence-backed reason
   (out of scope, conflicts with another comment, no space). Never claim a change
   you didn't make.
5. **Close** with a one-line thanks. Keep the whole letter skimmable.

## Tone and rules
- Courteous and concrete; never defensive or dismissive, even for Reviewer 2.
  Treat every comment as worth addressing, even when you disagree.
- Keep reviewer text and your reply visibly apart ("Reviewer:" / "Response:", or
  the comment in bold).
- Every "we changed X" must match a real edit in the manuscript.
- Use the manuscript's section, figure and line references so the editor can
  check them.
- One response per comment; don't merge or skip any.
