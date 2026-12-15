---
name: analyze
description: "Use whenever a DATA file is analysed, summarised, tested, cleaned or checked — CSV, TSV, JSON, SPSS/Stata/R, an instrument export ('what does my data show', 'is the difference significant?', 'which test should I use?', 'clean this dataset', 'do my results match the data?'): answer from the data, with guides for statistics, cleaning and checking a draft. Not for a chart (create-viz) or editing an .xlsx (xlsx)."
argument-hint: <question about your data>
license: Apache-2.0
metadata:
  version: '2.0'
  icon: chart-line
  keywords: data, dataset, csv, tsv, json, analyse data, analyze data, data analysis, summary statistics, results data, instrument data, spectra, pandas, what does my data show
---

# Analysing a data file

The entry point for data work. It answers the question from the data, and
reads a guide (or loads `create-viz`) when the task needs one:

| The task | Use |
|---|---|
| Any chart, graph, plot or figure from the data | load the `create-viz` skill |
| A comparison, "is it significant?", "is X linked to Y", which test to use | read `references/statistics.md` |
| A raw or unfamiliar file to profile and clean, an SPSS/Stata/R file | read `references/explore-and-clean.md` |
| Checking a draft's numbers, charts or claims against the data | read `references/check-draft-against-data.md` |

A request that needs two ("graph it with 95% CIs — is either fertilizer
better?") uses both. A guide already read in this chat is not read again.

Work in Python with the shell tool (`Bash`; `PowerShell` on Windows): write
the script with `Write` and run it, reading the file by its REAL path. A script
behind results you report goes in the project's scripts folder (`scripts/` unless
it has its own), so the user can re-run it; one that only looks at the data goes
in the Scratchpad (`python "<Scratchpad>/inspect_data.py"`). Never open the file in an external app, and prefer a script
file over `python -c`, which mangles quoting. Name scripts for what they do
(`analyse.py`, `plot_yield.py`), never after a Python module (`inspect.py`,
`csv.py`, `json.py`, `statistics.py`): the script then shadows the module and
fails on import.

## Procedure

1. **Understand it first.** A short script that prints the shape,
   `df.columns.tolist()`, `dtypes`, `df.head()` and the missing and
   non-numeric counts. For data you cannot predict, this inspection is its
   OWN first run: read the result before going on. For an obviously clean
   file you have already seen, inspect and act in one script.
2. **Clean it if it is raw** — text in numeric columns, NaNs, embedded
   units, odd or duplicate headers, the wrong delimiter:
   `pd.to_numeric(errors='coerce')`, `dropna` / `fillna`, `rename`, parse.
   When the cleaning is non-trivial, SAVE the result as its own file
   (`df_clean.to_csv("<name>_clean.csv")` beside the data) and work from
   THAT.
3. **Act on the clean, understood data.** Derive EVERY plotted or reported
   value from the file. A number or a series typed into the script instead
   of read from the data is a fabrication, exactly like a fake citation.
4. **Report what the data actually is:** its shape, the key columns, the
   cleaning you did, and the caveats.

A chart that goes into a document then follows the shell tool's chart
steps (save into `<doc>.assets/`, named after the document without `.md`:
`paper.md` → `paper.assets/`; one `Edit` with a numbered caption).

## No data

If the target is a prose document with no dataset, `Glob` the project for the
real data file, or ask which one to use (AskUserQuestion). Never invent data
to fill the gap. When the user ASKS for sample, demo or simulated data, make
it: seed the generator (`np.random.default_rng(42)`), put "simulated" in the
file name, and say in the reply that it is simulated.

**A standard package for the method** (R's `metafor`, `lme4`, `survival`;
Python's `statsmodels`, `scipy`, `pingouin`): install it when it is missing
(`install.packages("metafor")`, `uv pip install statsmodels`) rather than
writing the method yourself, and say which package and version you used. In R,
plots go to a file you open (`png()` … `dev.off()`, or `ggsave()`), so
`Rscript` leaves no stray `Rplots.pdf`.
