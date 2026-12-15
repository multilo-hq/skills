# Reporting guidelines and disciplinary variation

Methods expectations are **not** one-size-fits-all. Two things determine the
required disclosures: the **study design** (→ its reporting guideline) and the
**discipline** (→ its conventions and required items). Branch on both.

## Match the design to its EQUATOR reporting guideline

The **EQUATOR Network** library catalogs 700+ reporting guidelines, searchable by
study type and report section. Identify the design and report every Methods item
its guideline names:

| Study design | Guideline |
|---|---|
| Randomized controlled trial | **CONSORT** (+ **SPIRIT** for the protocol) |
| Observational (cohort / case-control / cross-sectional) | **STROBE** |
| Systematic review / meta-analysis | **PRISMA** |
| Diagnostic accuracy | **STARD** |
| Prognostic / prediction model | **TRIPOD** |
| Animal research | **ARRIVE** |
| Case report | **CARE** |
| Qualitative | **SRQR / COREQ** |

Confirm the current checklist from EQUATOR or the venue's author guide rather than
from memory — items are revised (e.g. ARRIVE 2.0, CONSORT updates). Many journals
**require** the matching checklist (Nature will return CONSORT-non-compliant trials
for revision before review).

## Branch the checklist by discipline

Each field carries distinct required disclosures — apply the relevant set:

- **Life sciences / wet-lab** — materials validation (cell-line authentication,
  antibody validation, RRIDs), reagent sources, ARRIVE for animal work.
- **Behavioural / social science** — the **APA JARS** family: **JARS-Quant**,
  **JARS-Qual**, **JARS-Mixed**. Report design, sampling, measures/instruments and
  their psychometrics, and (qual) the analytic approach and researcher stance.
- **Computational / simulation / data science** — code, dependencies + versions,
  the pipeline/workflow, the compute environment, seeds; the exact processing
  choices, not just a repo link.
- **Clinical** — CONSORT/STROBE as above **plus** ethics approval, informed consent,
  and prospective trial registration with the number.
- **Engineering** — apparatus, configurations, tolerances, and test/measurement
  conditions in enough detail to rebuild the setup.

## Why this matters (and why passive checklists aren't enough)

The rules exist because a large fraction of published findings **don't replicate**,
driven substantially by incomplete reporting. But **journal endorsement of
guidelines alone doesn't reliably fix it** — adherence stays poor (≈86% of reviews
found reporting inadequate), and per-item improvements are small. The elements that
*are* improvable with active prompting — **allocation concealment, sequence
generation, sample-size determination** — are exactly the ones to require and
verify explicitly rather than trust to author habit.
