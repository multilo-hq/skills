# Testing a skill

The loop: realistic prompts → run each with and without the skill → grade →
improve → run again. It shows whether the skill helps, not only whether it runs.
The files are the Agent Skills format (agentskills.io, "Evaluating skill output
quality"), so the tests travel with the skill.

## 1. Write 2–3 test cases

Each prompt is what a real user would type for this skill: specific, with file
names and details, not "test the skill". Save them in `<skill>/evals/evals.json`:

```json
{
  "skill_name": "citation-check",
  "evals": [
    {
      "id": 1,
      "prompt": "Check the citations in Drafts/paper.md against its reference list.",
      "expected_output": "Lists every work cited but not listed, and every listed work never cited.",
      "files": []
    }
  ]
}
```

- `expected_output` says in words what success looks like.
- `files` are input files kept in the skill, under `evals/files/`. When the test
  needs a file the project already has, name its path in the prompt instead.
- Leave out `assertions` for now; add them once you have seen a first run.

If the skill already has tests in an older form (`evals/<case>/prompt.md`
folders, or `expectations` instead of `assertions`), run
`python <skill-creator>/scripts/evals.py convert <skill folder>` to write them
into `evals.json`. `python …/evals.py check <skill folder>` lists the cases and
flags a missing input file.

## 2. Run each case twice, at the same time

Results go in a workspace beside the skill folder, one `iteration-<N>/` per
round: `<skill>-workspace/iteration-<N>/eval-<short-name>/<config>/`.

For every case, start two `Agent` runs in the same message so they finish
together. Each starts with a clean context:

- **with the skill** (`with_skill/`): "Read and follow the skill at
  `<absolute path to SKILL.md>`. Task: <prompt>. Input files: <files>. Save any
  files you make in `<workspace>/iteration-<N>/eval-<name>/with_skill/outputs/`."
- **the baseline**, the same task:
  - a new skill: no skill at all, saved under `without_skill/`;
  - improving a skill: the old version. Copy the skill folder to
    `<workspace>/skill-snapshot/` BEFORE editing, point this run at the copy, and
    save under `old_skill/`.

When a run finishes, write its `timing.json` from the run's result:
`{"total_tokens": 84852, "duration_ms": 23332}`. Keep each run's final answer:
it is the result for anything that is not a file.

## 3. Assertions and grading

After the first round, add `assertions` to each case in `evals.json`:
statements that can be checked against the output ("The report lists Mednick
et al. (2003) as cited but not listed"), not taste ("the output is good"), and
not one exact wording.

Grade every run against its case's assertions. Check what a short script can
check (a count, a value, a file that exists); judge the rest by reading, and
pass an assertion only with evidence quoted from the output. Write
`grading.json` in the run's folder:

```json
{
  "assertion_results": [
    {"text": "Lists Mednick et al. (2003) as cited but not listed", "passed": true, "evidence": "Line 3 of the answer: 'Mednick et al. (2003) — cited, not in the list'"}
  ],
  "summary": {"passed": 1, "failed": 0, "total": 1, "pass_rate": 1.0}
}
```

Then run `python <skill-creator>/scripts/evals.py benchmark <workspace>/iteration-<N>`.
It writes `benchmark.json` (pass rate, time and tokens per configuration, and
the difference the skill makes) and prints a table. Show the user that table,
link the output files, and ask what they would change.

## 4. Improve, then run again

- Generalise from what failed instead of patching the one example: the skill
  will meet thousands of prompts, not these three.
- Drop an assertion that passes with and without the skill: it shows nothing.
- Read the runs, not only the results. If every run wrote the same helper, put
  it in `scripts/` once.
- Cut instructions that made the runs waste steps.
- Rerun every case into `iteration-<N+1>/`, with the same baseline.

Stop when the user is happy, the results stop improving, or every case passes.
