<!-- Was the `validate-data` skill; now part of analyze. -->
# Checking a draft against its data

1. **Find both.** Read the draft and find the data it reports (`Glob` the
   project; ask which file when it is not clear). Without the data, say what
   cannot be checked rather than guessing.
2. **List every claim:** each number (n, means, SDs, percentages, test
   statistics, p-values, CIs), each table and figure, and each sentence that
   states a finding.
3. **Recompute** each number with a script from the data file (Python with
   the shell tool, script in the Scratchpad). Check that totals add up
   (groups to the whole, a flow diagram's arms), that the test fits the
   design, and that a chart does not mislead (a cut bar axis, unlabelled
   error bars).
4. **Report** a table: the claim, where it is in the draft, the value in
   the draft, the value from the data, and match or mismatch. Rounding
   differences are a match; say so. Change the draft only when the user
   asks.
