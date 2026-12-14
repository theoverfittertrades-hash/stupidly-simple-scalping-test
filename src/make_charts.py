"""Charts from a results folder: equity curves for Test 1 and Test 2, and Test 2's win rates.

Usage:  python3 src/make_charts.py [in_sample|out_of_sample]
Writes report/charts/<phase>_*.png
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt              # noqa: E402
import matplotlib.dates as mdates             # noqa: E402
import matplotlib.ticker as mt               # noqa: E402
import pandas as pd                          # noqa: E402

import market_data as md                     # noqa: E402
import stats                                 # noqa: E402

SLOT = ["#257de0", "#f47230", "#00b894", "#f2a600"]          # categorical slots 1-4, fixed order
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 11, "axes.edgecolor": AXIS,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False})


def money(x, _):
    return f"${x / 1000:,.0f}k"


def frame_axes(ax, title, subtitle):
    ax.set_title(title, loc="left", color=INK, fontsize=14, fontweight="bold", pad=24)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=INK2, fontsize=10)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_formatter(mt.FuncFormatter(money))
    ax.axhline(stats.ACCOUNT, color=AXIS, linewidth=1)


def date_axis(ax, first, last):
    """Leave room on the right for end labels, but put no date ticks past the data."""
    ax.set_xlim(first, last + (last - first) * 0.16)
    ticks = [t for t in ax.get_xticks() if t <= mdates.date2num(last)]
    ax.xaxis.set_major_locator(mt.FixedLocator(ticks))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))


def end_labels(ax, series, colors):
    """Direct labels at the right end of each line, nudged apart so they don't collide."""
    ends = sorted(((s.iloc[-1], name, c) for (name, s), c in zip(series.items(), colors)), key=lambda x: x[0])
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * 0.045
    placed = []
    for y, name, c in ends:
        y2 = max([y] + [p + gap for p in placed])
        placed.append(y2)
        ax.annotate(f"{name}  {money(y, None)}", xy=(series[name].index[-1], y), xytext=(8, (y2 - y) / (hi - lo) * 300),
                    textcoords="offset points", color=INK, fontsize=10, va="center")
        ax.plot([series[name].index[-1]], [y], "o", color=c, markersize=5)


def main(phase="in_sample"):
    res = os.path.join(md.HOME, "results", phase)
    out = os.path.join(md.HOME, "report", "charts")
    os.makedirs(out, exist_ok=True)
    start, end = md.PERIODS[phase]
    years = {"in_sample": "2019-2023", "out_of_sample": "2024 to Nov 2026"}[phase]
    n_trades = len(pd.read_csv(os.path.join(res, "test1_trades_main.csv")))

    # Test 1 equity, after and before costs.
    eq = pd.read_csv(os.path.join(res, "test1_equity_main.csv"), index_col=0, parse_dates=True)
    fig, ax = plt.subplots(figsize=(11, 5.6))
    series = {"Before costs": eq["equity_before_costs"], "After costs": eq["equity"]}
    for (name, s), c in zip(series.items(), SLOT[:2][::-1]):
        ax.plot(s.index, s, color=c, linewidth=2, label=name)
    frame_axes(ax, f"Test 1: opening range retest on gold, {years}",
               f"$300,000 account, $1,500 risked a trade, {n_trades} trades. Costs an ounce: $0.25 spread, $0.07 commission, "
               "$0.10 slippage on each market fill")
    ax.margins(x=0.02)
    date_axis(ax, eq.index[0], eq.index[-1])
    end_labels(ax, series, SLOT[:2][::-1])
    ax.legend(loc="upper left", frameon=False, labelcolor=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(out, f"{phase}_test1_equity.png"), dpi=160)
    plt.close(fig)

    # Test 2 equity on Test 1's entries, after costs.
    t2 = pd.read_csv(os.path.join(res, "test2_trades.csv.gz"), parse_dates=["day", "exit_time"])
    for set_name, tag in (("Test 1 entries", "test1_entries"), ("random entries on gold", "random_entries")):
        fig, ax = plt.subplots(figsize=(11, 5.6))
        series = {}
        for plan, c in zip(("A", "B", "C-ladder", "C-trail"), SLOT):
            r = t2[(t2.entry_set == set_name) & (t2.plan == plan)]
            s = stats.ACCOUNT + stats.daily(r, start, end).cumsum()
            series[plan] = s
            ax.plot(s.index, s, color=c, linewidth=2, label=plan)
        frame_axes(ax, f"Test 2: adding to losers on gold, {set_name}, {years}",
                   "After costs. A = 1.5 lots, 0.33% stop and target. B adds 3 lots at -0.33% and 6 lots 0.5% further, "
                   "no stop. C-ladder / C-trail add a stop")
        date_axis(ax, s.index[0], s.index[-1])
        end_labels(ax, series, SLOT)
        ax.legend(loc="lower left", frameon=False, labelcolor=INK, ncol=4)
        fig.tight_layout()
        fig.savefig(os.path.join(out, f"{phase}_test2_equity_{tag}.png"), dpi=160)
        plt.close(fig)

    # Test 2 win rates before costs: A v B on each entry set.
    w = pd.read_csv(os.path.join(res, "test2_win_rates.csv"))
    sets = ["Test 1 entries", "random entries on gold", "random entries on random-walk prices"]
    labels = ["Test 1's entries", "Random entries, gold", "Random entries, random prices"]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    width = 0.36
    for j, (plan, c) in enumerate((("A", SLOT[0]), ("B", SLOT[1]))):
        vals = [w[(w.entry_set == s) & (w.plan == plan)]["win_rate_before_costs"].iloc[0] for s in sets]
        xs = [i + (j - 0.5) * (width + 0.02) for i in range(len(sets))]
        ax.bar(xs, vals, width=width, color=c, label=f"{plan}: {'no adds' if plan == 'A' else 'adds to losers'}")
        for x, v in zip(xs, vals):
            ax.text(x, v + 0.01, f"{v:.0%}", ha="center", color=INK, fontsize=11)
    ax.set_xticks(range(len(sets)), labels)
    ax.yaxis.set_major_formatter(mt.PercentFormatter(1.0, decimals=0))
    ax.set_ylim(0, 0.8)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    lift = [w[(w.entry_set == s) & (w.plan == "B")]["win_rate_before_costs"].iloc[0]
            - w[(w.entry_set == s) & (w.plan == "A")]["win_rate_before_costs"].iloc[0] for s in sets]
    ax.set_title(f"Test 2: adding to losers moves the win rate {min(lift) * 100:+.0f} to {max(lift) * 100:+.0f} points",
                 loc="left", color=INK, fontsize=14, fontweight="bold", pad=24)
    ax.text(0, 1.02, f"Share of winning trades before costs, gold, {years}, out by 12:00", transform=ax.transAxes,
            color=INK2, fontsize=10)
    ax.legend(loc="upper right", frameon=False, labelcolor=INK, ncol=2)
    fig.tight_layout()
    fig.savefig(os.path.join(out, f"{phase}_test2_win_rates.png"), dpi=160)
    plt.close(fig)
    print("charts in", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "in_sample")
