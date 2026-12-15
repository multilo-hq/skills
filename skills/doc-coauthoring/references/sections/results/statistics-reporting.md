# Statistical reporting

Statistical reporting is the Results section's biggest failure zone. In psychology,
about **half** of NHST papers contain at least one p-value inconsistent with its
own test statistic and df, and roughly **1 in 8** has a decision-changing "gross"
error. Precision here is not pedantry — it's what makes the results verifiable.

*(These conventions are biomedical/quantitative standards — APA, ICMJE, PLOS,
JMIR. Attribute them as such; they are not cross-discipline law.)*

## Report descriptives before inferentials

Give the numbers a test is computed from *before* the test: **n, means, SDs** for
each primary and secondary outcome, for the whole sample and each subgroup. Don't
over-emphasize p-values while under-reporting the descriptives they summarize.
Report the numerators/denominators behind every percentage, ratio, and rate.

## Quantify with uncertainty — not bare p-values

- Report **effect sizes with confidence intervals**. A p-value alone conveys
  neither the size nor the precision of an effect.
- For a group difference, give the **point estimate and its CI**. For binary
  outcomes (e.g. trials), report **both absolute and relative** effect sizes.

## Report the trio, and the exact p

- For each inferential test report the **test statistic, its degrees of freedom,
  and the exact p-value together** — the trio cross-checks itself.
- **Exact p-values**, not threshold inequalities or "NS". Common convention: two
  decimals when p > .01, three when p < .01, floored at **p < .001**. (PLOS: exact
  p for values ≥ .001.) **Never** write "p = .000", and never round .054 down to
  reach significance.
- State **which measure of variance** you report (SD vs SEM vs CI) — never leave
  the reader guessing what an error bar means.

## Interpretation traps to avoid (still in reporting)

- **Non-significant ≠ equivalent.** A non-significant result means no difference
  was *observed*, not that groups are the *same* — claiming equivalence needs a
  study designed to test it.
- **Statistical significance ≠ practical importance.** With large n, trivial
  effects reach significance; report the effect size so readers judge magnitude.

## Report everything you planned

- Report **negative and unexpected** results and **all planned analyses**. Do not
  selectively report only the small p-values (p-hacking / file-drawer).
- **Check internal consistency** (statcheck-style): recompute that each p matches
  its statistic and df. A mismatch is an error to fix, not a rounding choice.

## Match the study to its reporting guideline

For a recognized design, follow its **EQUATOR** guideline for the mandatory result
items: **CONSORT** (randomized trials), **STROBE** (observational studies),
**PRISMA** (systematic reviews / meta-analyses). EQUATOR indexes 700+ guidelines —
select the one matching the study and report its required items in the Results.
