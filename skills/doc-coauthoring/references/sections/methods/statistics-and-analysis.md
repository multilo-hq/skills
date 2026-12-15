# The statistical analysis plan and computational pipeline

The analysis subsection is where reproducibility most often quietly fails. The
standard: a knowledgeable reader **with the original data could re-run your
analysis and get the same answer.**

## Describe every analysis completely

For each statistical procedure, give:

- **The test**, and what it was applied to — with the **n behind each statistic**
  (numbers can change across analyses through exclusions/missingness).
- **One- vs two-sided**; the **covariates / adjustments** in each model.
- **Assumptions and their checks** (normality, homogeneity, etc.) and any
  **corrections** (multiple-comparison adjustment, transformations).
- The **measures of center and dispersion** reported (mean/median; SD/SEM/CI).
- **How significance was defined** (the α threshold).
- The **software and exact versions** used (cross-reference the materials list).

## Report all analyses; separate prespecified from exploratory

- **Report every analysis you performed**, not just the ones that "worked."
  Selective reporting of only favorable analyses is p-hacking.
- **Distinguish prespecified (confirmatory) analyses from exploratory/post-hoc
  ones.** State which hypotheses and analyses were planned in advance and which
  were decided after seeing the data. This is what lets a reader weight the
  evidence correctly — and it mirrors the primary/secondary/exploratory split the
  Results section should use.

## Computational and data pipelines — code is necessary, not sufficient

For data-processing and analysis pipelines, sharing the code is **not enough** on
its own — the **exact pre-processing and analysis choices** must be documented,
because when many teams analyze the same dataset no two pipelines match, and those
choices change both the results and the inferences drawn.

Document:

- The **pre-processing** steps (cleaning, filtering, normalization, feature
  construction) in order, with parameters.
- The **environment and dependencies** (language + version, key libraries +
  versions, container/lockfile where used) — enough to rebuild the environment.
- The **pipeline / workflow** itself (order of steps, random seeds, hardware where
  it matters), and a repository identifier for the code.
- Any **manual or judgment-based** decisions in the pipeline — these are the ones a
  reader can't infer from the code alone.
