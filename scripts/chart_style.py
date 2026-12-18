"""Static figures for GitHub and Jupyter, using the Part 1 site's print palette."""

from pathlib import Path
from textwrap import fill

import matplotlib as mpl
from matplotlib import font_manager
from matplotlib.lines import Line2D

FONTS = Path(__file__).with_name("fonts")
TEAL = "#007d79"
INK = "#161616"
GREY = "#525252"


def style():
    """Set the plotting defaults before creating axes."""
    for name in ("SourceSans3-Regular.ttf", "SourceSans3-Semibold.ttf"):
        if (FONTS / name).is_file():
            font_manager.fontManager.addfont(FONTS / name)
    mpl.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Source Sans 3", "DejaVu Sans"],
        "font.size": 11, "text.color": INK, "figure.facecolor": "white",
        "axes.facecolor": "white", "axes.labelcolor": GREY, "axes.titlelocation": "left",
        "axes.titleweight": "semibold", "axes.titlesize": 13, "axes.titlepad": 12, "axes.labelpad": 7,
        "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#a8a8a8",
        "axes.axisbelow": True, "axes.grid": True, "axes.grid.axis": "y",
        "grid.color": "#e0e0e0", "grid.linewidth": 0.7,
        "xtick.color": GREY, "ytick.color": GREY, "xtick.labelsize": 10, "ytick.labelsize": 10,
        "legend.frameon": False, "legend.fontsize": 10, "lines.linewidth": 2.3,
        "axes.prop_cycle": mpl.cycler(color=[TEAL, "#ba4e00", "#0043ce", "#6929c4", GREY]),
        "figure.dpi": 115, "savefig.bbox": "tight", "savefig.pad_inches": 0.22,
    })


def finish(fig, number, headline, note):
    """Place the heading above the plotted area. Save or display with tight bounds."""
    fig.canvas.draw()
    bounds = fig.get_tightbbox(fig.canvas.get_renderer())
    transform = mpl.transforms.Affine2D().scale(1 / fig.get_figwidth(), 1 / fig.get_figheight()) + fig.transFigure
    left, right, top = bounds.x0, bounds.x1, bounds.y1
    font = {"weight": "semibold"}
    note = fill(note, width=int(bounds.width * 13))
    y = top + 0.22
    fig.text(left, y, note, transform=transform, color=GREY, fontsize=11)
    y += 0.24 + 0.20 * note.count("\n")
    fig.text(left, y, headline, transform=transform, weight="semibold", fontsize=min(20, 135 * bounds.width / len(headline)))
    y += 0.41
    fig.text(left, y, "TRIAGELENS", transform=transform, fontsize=10, color=TEAL, **font)
    fig.text(right, y, f"FIG. {number}", ha="right", transform=transform, fontsize=10, color=GREY, **font)
    fig.add_artist(Line2D([left + 1.10, right - 0.88], [y + .05] * 2, transform=transform,
                          color="#9edbd6", linewidth=1))
