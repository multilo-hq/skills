---
name: create-viz
description: "Use whenever a chart, graph, plot or figure is made FROM DATA — a CSV, an instrument export, numbers the user has, or sample/simulated data they ask for ('plot this CSV', 'make a forest plot', 'a Kaplan-Meier curve', 'a figure for my paper'): the right chart for the question, its conventions, a journal-ready file. Not for a figure from a library paper (figures) or an Excel chart (xlsx)."
argument-hint: <data file> [chart type]
license: Apache-2.0
metadata:
  version: '1.1'
  icon: bar-chart-3
  keywords: chart, graph, plot, figure, multi-panel figure, composite figure, panels, subplots, gridspec, visualise, visualize, visualization, matplotlib, seaborn, bar chart, scatter plot, box plot, histogram, error bars, forest plot, kaplan-meier, survival curve, volcano plot, heatmap, bland-altman, consort diagram, journal figure, tiff, dpi
---

# Making a chart from data

Write the plotting script into the project's scripts folder (`scripts/` unless
it has its own) with `Write`, so the user can re-run it, and run it with the
shell tool (`Bash`; `PowerShell` on Windows), reading the data by its REAL
path. Name the script for what it does (`plot_yield.py`), never after a Python
module (`inspect.py`, `csv.py`). Save with `plt.savefig(...)`, never
`plt.show()`. In R, open the file yourself (`png("Results/fig.png", width = 2000,
height = 1500, res = 300)` … `dev.off()`, or `ggsave()`): a plot drawn under
`Rscript` with no device open writes a stray `Rplots.pdf` into the folder.

1. **Look at the data first** (shape, columns, dtypes, missing values) unless
   you have already seen it in this chat. A raw file is cleaned before it is
   plotted; for heavy cleaning load `analyze` and follow its cleaning guide.
2. **Plot from the file.** Every plotted value is read or computed from the
   data by the script. A number typed into the script is a fabrication.
3. **Label it fully:** axis labels with units, a legend that covers no data,
   and say what error bars show (SD, SE or 95% CI).
4. **For a paper:** the size the journal asks for (single column ≈ 8.5 cm,
   double ≈ 17.5 cm), at least 300 dpi, a colour-blind-safe palette, panel
   letters on a multi-panel figure. Report what you saved and its size.
5. **Nothing cut off:** axis limits a little past the data (never the data's
   exact range, which halves the outermost points); labels inside the canvas
   (`bbox_inches="tight"`, or wider margins); an interval past the axis drawn
   as an arrow, not cut short; text that overlaps no line, label or legend.
6. **Look at it before you report it:** `Read` the saved image and check items
   3–5 by eye. Fix what is wrong and look again. Say you checked it only if you
   did. `Read` shows PNG, JPEG, GIF, WebP and BMP — not TIFF, EPS or PDF — so
   when the figure is saved as one of those, the same script also saves a PNG
   preview into the Scratchpad (`fig.savefig("<Scratchpad>/fig1-preview.png",
   dpi=150)`, after the real save) and you `Read` that.
7. **A figure for a paper gets a second look:** start `Agent {subagent_type:
   "visual-review", description: "Look at the figure", prompt: "<the preview
   path>, one line on what it shows and the panel layout asked for"}` and fix
   what it finds that you can see too. If it cannot start, look again yourself.

A chart for a document then follows the shell tool's chart steps (save into
`<doc>.assets/`, named after the document without `.md`: `paper.md` →
`paper.assets/`; one `Edit` with a numbered caption). A test or p-value on the
chart also loads `analyze` for its statistics guide.

## Multi-panel figures

A composite figure (a, b, c …) is laid out in ONE script at its final printed
size, so text and line widths come out at the size the journal prints them:

- **Settings block first.** Put everything the user specifies at the top of
  the script — width in cm, each panel's height or ratio, the order, label
  style, dpi, output format — as named values. Each later round ("make b
  taller", "labels bolder") changes a value there and re-runs; never rebuild
  the figure from scratch.
- **Layout:** `fig = plt.figure(figsize=(width_cm / 2.54, height_cm / 2.54),
  layout="constrained")` and `gs = fig.add_gridspec(rows, cols,
  height_ratios=…, width_ratios=…)`; a panel spanning columns is
  `fig.add_subplot(gs[0, :])`. Share axes where panels compare the same
  quantity (`sharex=`), and keep one legend when every panel uses the same one.
- **Panel letters:** `ax.text(-0.1, 1.05, "a", transform=ax.transAxes,
  fontsize=…, fontweight="bold", va="bottom", ha="right")` — in axes
  coordinates, so they stay put when a panel changes size. Lower or upper
  case, bold or not, as the journal asks.
- **Panels that already exist as images** (a micrograph, a diagram, a plot
  from another tool): place each with `ax.imshow(Image.open(path))` and
  `ax.axis("off")` in its grid cell, or paste them with Pillow onto one canvas
  at the target size and dpi; never stretch one out of its aspect ratio.
- **Check against the request:** after each run, print each panel's size in
  cm (`ax.get_position()` × the figure size) and compare it with what was
  asked before you look at the preview.

## Charts with fixed conventions

- **Forest plot:** log x axis for ratios, a vertical line at the null (1 for a
  ratio, 0 for a difference), squares sized by weight, the pooled result as a
  diamond, and "Favours <A>" / "Favours <B>" under the axis on each side of
  the line.
- **Kaplan-Meier:** use `lifelines` (`KaplanMeierFitter`,
  `plot_survival_function(show_censors=True)`, `add_at_risk_counts`,
  `logrank_test`; install it if missing), never a hand-written estimator. Give
  each arm's median with its CI and the log-rank p.

## No data

With no data file, `Glob` the project for it or ask which one to use
(AskUserQuestion). Never invent data to fill the gap. When the user ASKS for
sample, demo or simulated data, make it: seed the generator
(`np.random.default_rng(42)`), put "simulated" in the file name, and say in
the reply and the caption that it is simulated.
