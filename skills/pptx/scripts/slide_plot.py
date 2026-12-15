# slide_plot.py — figures re-made for projection, the way a talk needs them.
#
#   import sys; sys.path.insert(0, "<the skill's scripts folder>")
#   from slide_plot import use_style, end_labels
#   use_style()                      # slides.mplstyle: 18–22 pt text, thick lines, no top/right spines
#   fig, ax = plt.subplots()         # 11.9 × 4.9 in: the evidence area of a 16:9 slide
#   ax.plot(x, y1); ax.plot(x, y2)
#   end_labels(ax, ["Oscillating", "Static anoxic"])   # names at the line ends, never on top of each other
#   fig.savefig("figures/fig1a-slide.png")
#
# A paper figure is drawn for a printed column; on a slide its text is 6–9 pt.
# When the data or the plotting script is in the project, re-plot for the slide.
import os

import matplotlib.pyplot as plt

STYLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "slides.mplstyle")


def use_style():
    plt.style.use(STYLE)


def end_labels(ax, names, min_gap=0.075, pad=0.01):
    """Each line's name just right of its last point, in its colour, nudged
    apart vertically so no two overlap (min_gap: a fraction of the y range).
    Lines are taken in plotting order; names match them one to one."""
    lines = [l for l in ax.get_lines() if len(l.get_xdata())][:len(names)]
    y0, y1 = ax.get_ylim()
    span = (y1 - y0) or 1
    ends = sorted(((float(l.get_ydata()[-1]), float(l.get_xdata()[-1]), l, n) for l, n in zip(lines, names)),
                  key=lambda t: t[0])
    placed = []
    for y, x, line, name in ends:
        if placed and y - placed[-1] < min_gap * span:
            y = placed[-1] + min_gap * span
        placed.append(y)
        ax.annotate(name, xy=(x, float(line.get_ydata()[-1])), xytext=(x + (ax.get_xlim()[1] - ax.get_xlim()[0]) * pad, y),
                    color=line.get_color(), va="center", fontweight="bold", annotation_clip=False,
                    arrowprops=None)
    if placed and placed[-1] > y1:
        ax.set_ylim(y0, placed[-1] + min_gap * span)
