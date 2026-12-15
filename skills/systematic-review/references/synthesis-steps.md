# Extraction, risk of bias and meta-analysis

Run `scripts/synthesis.py` from the project folder. It reads the included studies from the
screening record, so finish full-text screening first.

## The extraction form

Draft it from the question, and agree it with the researcher before any worker
starts. Keep it to what the review will use: every field costs money on every
paper.

```json
{"fields": [
   {"name": "design", "type": "choice", "choices": ["RCT", "crossover", "cohort"], "description": "Study design"},
   {"name": "country", "type": "text", "required": false, "description": "Where the study ran"},
   {"name": "age_mean", "type": "number", "description": "Mean age in years, whole sample"}],
 "outcomes": [
   {"name": "recall", "label": "Word recall", "type": "continuous", "measure": "SMD",
    "arm_i": "Nap", "arm_c": "Wake", "favours_left": "wake", "favours_right": "nap"}],
 "rob": "rob2"}
```

- Field types: `text`, `number`, `integer`, `choice`. Say in `description` exactly
  which time point, arm or analysis you want, or workers will choose differently.
- Outcome types and measures: `binary` (RR, OR, RD), `continuous` (MD, SMD),
  `generic` for a reported effect and interval (RR, OR, HR, MD, SMD, RD). The
  script adds the number fields each one needs.
- Use MD when all studies share one scale, and SMD when they measure the same thing
  on different scales.
- `rob` is `rob2`, `robins-i`, `quadas-2` or `custom`. For another tool, such as
  JBI or Newcastle-Ottawa, use `custom` and add `"robCustom": {"name": "...", "levels":
  ["low", "unclear", "high"], "domains": [{"id": "D1", "name": "...", "guide": "..."}]}`,
  with levels from best to worst. Use `rob-assign ID TOOL` for a study of a
  different design.

## What the script guarantees, and what it does not

**Extraction.** Every value needs a quote, and the save is refused if the quote is
not in the paper, or a number's digits are not in its quote. It records the page.
Numbers and categories from two workers must match, or they go to the researcher.
Text fields are not compared, so check any that matter.

A calculated value (`~`) or one from a paper with no readable text (a scan) cannot
reach a meta-analysis until a person settles it with `resolve`. A quote check shows
that the number is in the paper, not that it is the right number, such as the right
arm or time point. Two workers can make the same mistake, so suggest the researcher
spot-checks a sample.

`table` and `meta` print a `Check:` line when two studies report the same mean and
SD in an arm, or the same counts in both arms. Look at both papers. It may be an
extraction slip, two reports of one study, or chance. Report what you find as a
neutral observation, never as a claim that a paper is wrong.

**Risk of bias.** Domain and level names are built in, with short prompts. The
official signalling questions are not included, so point the researcher to
riskofbias.info for them. The bundled ROBINS-I domains are the original version;
if they want ROBINS-I V2, use `custom`.

One judgement is made per study. RoB 2 is designed per result, so if a study's risk
clearly differs between outcomes, tell the researcher. The overall rule is: all low
gives low, any high gives high, otherwise some concerns. RoB 2 also lets several
"some concerns" domains make a study high, which is a person's call: `rob-confirm
ID --overall high --why "..."`.

**Meta-analysis.** Defaults follow the current Cochrane Handbook: random effects,
REML, Hartung-Knapp when tau-squared is above zero with more than two studies, and
Wald otherwise. With two or three studies, report the Wald interval too, as the
script prints. A prediction interval appears from five studies, and Egger's test
from ten. The script handles one comparison per study per outcome. For a multi-arm
trial or a crossover trial, ask the researcher how to enter it, because using a
control group twice double-counts people. Do not treat medians and IQRs as means
and SDs: leave them `NR`, and tell the researcher which studies were affected.

## Options for `meta`

- `--subgroup FIELD` compares subgroups formally, only for independent subgroups.
  Decide subgroups in advance, and report the result as observational.
- `--exclude-high-rob` and `--leave-one-out` are the usual sensitivity analyses.
- `--model fixed` and `--tau DL` exist for comparison, not as the main analysis.

## GRADE

```json
{"start": "high",
 "downgrades": {"imprecision": {"levels": 1, "why": "Under 400 participants"}},
 "upgrades": {}}
```

`start` is `high` for randomised trials, or for non-randomised evidence assessed
with ROBINS-I, and otherwise `low`. Downgrades are `risk_of_bias`, `inconsistency`,
`indirectness`, `imprecision` and `publication_bias`. Upgrades are `large_effect`,
`dose_response` and `opposing_confounding`. These are judgements, so propose them
with reasons and let the researcher decide.

## Reporting

Report each result as the estimate with its 95% CI, the number of studies, the
heterogeneity (I² and tau²), the method and the certainty. I² thresholds can
mislead, so describe what the heterogeneity means for the result. A non-significant
result is not evidence of no effect. Name every study left out and why. State what
the AI did, and that a person confirmed it, using `synthesis-record.md`.
