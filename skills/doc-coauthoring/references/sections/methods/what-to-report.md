# The required-elements checklist

Under-reporting is the dominant Methods failure — so treat these as **required**,
not optional. Where the study genuinely has one and it's missing, ask for it or
list it as missing in your reply; don't quietly skip it. (Not every item applies to every
design — see `guidelines-and-disciplines.md` — but each applicable one must appear.)

## Participants / sample

- **Sample size** — n per group and total, **and how it was determined.** Report
  the a priori **power calculation**: the null/alternative hypotheses, the assumed
  **effect size**, **power (1−β)**, and **significance level (α)**. An n with no
  justification is a red flag.
- **Eligibility** — explicit **inclusion and exclusion criteria**; the setting and
  dates; how participants/units were recruited or sampled.
- **Exclusion / outlier rules** — state them and whether they were set **a priori**.
  Undisclosed post-hoc exclusion is a documented source of false positives.

## Bias-reduction (disclose even when NONE applied)

- **Randomization** — who generated the sequence, the **method**, the type
  (blocking / block size / stratification), and the **allocation-concealment**
  mechanism.
- **Blinding** — who was blinded at each stage (participants, personnel, assessors),
  or state explicitly that no blinding was used.

Nature and CONSORT require these even when the answer is "none" — silence is not
acceptable, because the reader can't tell absence from omission.

## Materials, reagents, equipment

- Identify precisely and reproducibly: reagents/equipment with **manufacturer name
  (and location in parentheses, per ICMJE)** and model/catalog numbers.
- **Cell lines** — source + authentication + mycoplasma status. **Antibodies** —
  validation + lot numbers.
- Provide citable **RRIDs** (Research Resource Identifiers) where available.

## Software and computation

- Name every **software package and its exact version number**.
- Provide the **code / repository identifier** and the technical detail needed to
  reproduce any computational analysis. **Version-pinning is a reproducibility
  requirement, not a nicety.** (Pipeline specifics → `statistics-and-analysis.md`.)

## Outcomes and interventions

- **Outcomes** — prespecified **primary and secondary**, with **how and when** each
  was assessed/measured.
- **Interventions/procedures** — describe each group's, in enough detail to
  replicate, including **how and when** they were actually administered.

## Ethics, registration, availability

- **Ethics** — a statement of **IRB / ethics-committee approval** (human or animal
  subjects) and **informed-consent** handling.
- **Trial registration** — for clinical trials, prospective registration in a
  public registry (at/before first consent) with the **registration number**.
- **Data / code / materials availability** — every manuscript needs a data
  availability statement; deposit in a public repository with a **citable DOI**
  (preferred over supplementary files); disclose any access restrictions.
  ("Undecided" is not an acceptable data-sharing answer for trials.)
