<!-- Was the `explore-data` skill; now part of analyze. -->
# Exploring and cleaning a dataset

Work in Python with the shell tool (`Bash`; `PowerShell` on Windows): write
the script into the Scratchpad and read the file by its REAL path. Name the
script for what it does (`profile_data.py`), never after a Python module.
SPSS/Stata files read with `pyreadstat` (keep the value labels), R files with
`pyreadr`; install what is missing.

1. **Profile it.** Shape, `df.columns.tolist()`, dtypes, `df.head()`, missing
   counts per column, non-numeric values in numeric columns, duplicate rows
   and duplicate IDs, impossible values (negative ages, dates in the future),
   and the categories of each text column. This is its own first run: read
   the result before changing anything.
2. **Clean** what the profile found: coerce numbers
   (`pd.to_numeric(errors='coerce')`), strip units, fix headers, unify
   category spellings, parse dates. Never drop or change values silently.
3. **Save the cleaned copy** as its own file beside the data
   (`<name>_clean.csv`), never over the original, and keep the cleaning
   script so it can be rerun.
4. **Report** the shape before and after, every change and how many rows it
   touched, and what still needs the user's decision (which outlier is real,
   what a code means).

Never invent values to fill gaps; leave them missing or ask.
