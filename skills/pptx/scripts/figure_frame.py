# figure_frame.py — where a figure's plot area is, for callouts on a slide.
#
#   python figure_frame.py figures/fig1a.png [--x 0 42] [--y 0 3.2]
#
# Prints the plot frame (the axes box) as fractions of the image — the units a
# deck's "callouts" use — found from the long dark lines of the axes. With the
# axis ranges read off the figure's ticks (--x MIN MAX, --y MIN MAX), it also
# prints how to turn a data value into a fraction, so a band over "days 0–7"
# or an arrow to "the peak at day 14" lands on the data, not near it.
# Matplotlib pads the data range by 5 % on each side unless told otherwise;
# pass the tick-labelled limits and add --pad 0.05 for a default matplotlib plot.
import sys

from PIL import Image


def longest_run(values):
    """(start, end) of the longest run of True."""
    best, start = (0, -1), None
    for i, v in enumerate(values + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - 1 - start > best[1] - best[0]:
                best = (start, i - 1)
            start = None
    return best


def frame(path):
    """The axes box from the y-axis line (longest vertical dark run) and the
    x-axis line (longest horizontal one) — closed frames and open spines alike."""
    im = Image.open(path).convert("L")
    w, h = im.size
    px = im.load()
    verts = [(x, *longest_run([px[x, y] < 100 for y in range(h)])) for x in range(w)]
    horis = [(y, *longest_run([px[x, y] < 100 for x in range(w)])) for y in range(h)]
    vmax = max(e - s_ for _, s_, e in verts)
    hmax = max(e - s_ for _, s_, e in horis)
    # Of the near-longest lines, the y-axis is the leftmost and the x-axis the
    # lowest (a closed frame has a top and a right line just as long).
    best_v = min((v for v in verts if v[2] - v[1] >= vmax * 0.95), key=lambda v: v[0])
    best_h = max((r for r in horis if r[2] - r[1] >= hmax * 0.95), key=lambda r: r[0])
    if best_v[2] - best_v[1] < h * 0.2 or best_h[2] - best_h[1] < w * 0.2:
        return None
    left, top = best_h[1], best_v[1]
    right, bottom = best_h[2], best_h[0]
    return left / w, top / h, right / w, bottom / h


def main(argv):
    if not argv:
        print(open(__file__, encoding="utf-8").read().split("\n\n", 1)[0])
        return 2
    box = frame(argv[0])
    if box is None:
        print("No axes box found (a photo, a diagram, or a plot without a frame): "
              "estimate positions from the image itself and check them in the render.")
        return 1
    x0, y0, x1, y1 = box
    print(f"plot area (fractions of the image): left {x0:.3f}, top {y0:.3f}, right {x1:.3f}, bottom {y1:.3f}")
    pad = float(argv[argv.index("--pad") + 1]) if "--pad" in argv else 0.0
    for axis, (a, b) in (("--x", (x0, x1)), ("--y", (y1, y0))):
        if axis in argv:
            i = argv.index(axis)
            lo, hi = float(argv[i + 1]), float(argv[i + 2])
            span = hi - lo
            lo, hi = lo - span * pad, hi + span * pad
            name = axis[2:]
            print(f"{name} value v → fraction {a:.3f} + (v − {lo:g}) / {hi - lo:g} × {b - a:+.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
