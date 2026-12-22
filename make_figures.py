"""Draw the README figure from results/backtest.csv."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
INK, MUTED, GRID, BLUE, ORANGE = "#191919", "#666666", "#e6e6e6", "#257de0", "#f47230"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 11, "text.color": INK, "axes.edgecolor": GRID,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.labelcolor": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False})


def main():
    b = pd.read_csv(ROOT / "results" / "backtest.csv", parse_dates=["target"])
    (ROOT / "figures").mkdir(exist_ok=True)

    d = b[b.h == 7].set_index("target").asfreq("MS")       # gaps stay gaps (Oct-Nov 2025)
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.axhline(0, color="#b5b5b5", lw=1)
    ax.plot(d.index, d.actual, color=BLUE, lw=2, label="Actual, first release")
    ax.plot(d.index, d.nowcast, color=ORANGE, lw=2, label="Nowcast, 7 days before")
    ax.grid(axis="y", color=GRID, lw=.8)
    ax.set_axisbelow(True)
    ax.set_ylabel("Headline CPI, % change on month")
    ax.legend(frameon=False, loc="upper left", ncol=2)
    ax.set_title("The nowcast tracks headline CPI, but missed the 2021 surge", loc="left", weight="bold", pad=12)
    fig.savefig(ROOT / "figures" / "nowcast_vs_actual.png", dpi=160, bbox_inches="tight", facecolor="white")


if __name__ == "__main__":
    main()
