<!-- Was the `statistical-analysis` skill; now part of analyze. -->
# Statistical analysis

Run the test in Python (scipy, statsmodels, pingouin; install what is
missing) with the shell tool (`Bash`; `PowerShell` on Windows): write the
script into the project's scripts folder (`scripts/` unless it has its own), so
the user can re-run it, and read the data by its REAL path. Look at the
data first (shape, columns, missing values, the n in each group) unless you
have already seen it in this chat.

1. **Name the design:** the outcome type, how many groups, paired or
   independent (the same subjects measured twice are paired), repeated or
   clustered measures. When the design is ambiguous and changes the test,
   ask (AskUserQuestion).
2. **Check the assumptions** the test needs (normality of the differences or
   residuals, equal variances) and choose the non-parametric or robust test
   when they fail. With three or more groups, follow a significant omnibus
   test with corrected post-hoc comparisons and say which groups differ.
3. **Report** the test and why it fits, the statistic, df, exact p, n, AND an
   effect size with its 95% CI: Cohen's d (d_z when paired), r or
   rank-biserial for rank tests, η² or ε² for several groups, an odds, risk
   or hazard ratio. A p-value alone is not a result. Give one sentence the
   user can put in the paper.
4. **Claim no more than the data shows:** "suggests" or "is consistent
   with", never "proves"; no causal wording from an observational design.

Every reported number is computed by the script from the file, never typed
in. A chart of the result also loads `create-viz`.

Numbers in the write-up are formatted as the style prints them, never as R or
Python print them. In APA style:
- most statistics get two decimals (`b = 0.75`, `t(48) = 6.21`);
- p is exact to two or three decimals, with no leading zero (`p = .03`, `p = .004`), and below .001 it is `p < .001`. Never write `1.02e-07`, `< 2e-16` or `p = .000`;
- no leading zero on a value that can't exceed 1 (`r = .42`);
- variables are named in words ("study time", not `studytime`).
Tables in the document follow the same rules. The full numbers stay in the
saved output.

Two estimates are compared only when they measure the same thing: the same
level, scale, population and definition (an IC50 read at half the control mean
is not the 4PL IC50, which is read at the midpoint of top and bottom). When
they differ, compare like with like (read both at one level), or say plainly
that they differ and how.

A count in the write-up is taken from the result it describes, not from the
input. "Of N tested" is the number the method actually tested: rows dropped
for missing values or by the method's own filtering are not tested. In
DESeq2 that is `sum(!is.na(res$padj))`, not the rows of the counts file.
Before saying an item (a gene, a variable) is not in the data, look it up
under its other names (old gene symbols are in the Synonyms column of NCBI's
gene_info), and say which name matched.

**A standard package for the method** (R's `metafor`, `lme4`, `survival`;
Python's `statsmodels`, `scipy`, `pingouin`): install it when it is missing
(`install.packages("metafor")`, `uv pip install statsmodels`) rather than
writing the method yourself, and say which package and version you used. In R,
plots go to a file you open (`png()` … `dev.off()`, or `ggsave()`), so
`Rscript` leaves no stray `Rplots.pdf`.
