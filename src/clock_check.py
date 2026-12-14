"""Check that our New York clock is right, daylight saving included.

1. Against TradingView (the brief's numbers): on 19 November 2026 the New York 15-minute
   gold candles at 8:30 and 9:30 were about 3727.3 / 3711.5 and 3717.6 / 3707.1 (high / low).
   This fetches only 8:00-10:00 New York that day, prints the two candles and saves nothing.
   It is the one look at the sealed years before the lock, and no strategy is run on it.

2. Inside 2019-2023, with no outside source: gold moves most at 8:30 (US data) and 9:30
   (the stock open). If our clock were an hour out in summer or winter, the spikes would sit
   at 7:30 / 8:30 or 9:30 / 10:30 in that half of the year. Prints the busiest minutes of
   the New York morning, summer and winter separately.

Usage:  python3 src/clock_check.py
"""
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import download_data as dd
import market_data as md

TRADINGVIEW = {"08:30": (3727.3, 3711.5), "09:30": (3717.6, 3707.1)}


def against_tradingview():
    start = datetime(2026, 11, 19, 13, 0, tzinfo=timezone.utc)      # 8:00 New York (EST, UTC-5)
    rows = dd.fetch("XAU/USD", int(start.timestamp() * 1000), "1MIN", "B", limit=120)
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume"])
    df["time"] = pd.to_datetime(df.pop("t"), unit="ms", utc=True)
    df = df[df.time < start + pd.Timedelta(hours=2)].set_index("time")
    ny = df.tz_convert("America/New_York")
    q = ny.resample("15min").agg({"high": "max", "low": "min"})
    print("19 November 2026, gold, 15-minute candles, New York time (Dukascopy bid v TradingView):")
    for hhmm, (th, tl) in TRADINGVIEW.items():
        row = q.loc[q.index.strftime("%H:%M") == hhmm].iloc[0]
        print(f"  {hhmm}  ours {row.high:.1f} / {row.low:.1f}   TradingView {th} / {tl}   "
              f"difference {row.high - th:+.1f} / {row.low - tl:+.1f}")


def busiest_minutes():
    df = md.frame("XAUUSD")
    df = df[(df.index >= "2019-01-01") & (df.index < "2024-01-01")]
    ny = df.index.tz_convert("America/New_York")
    mins = ny.hour * 60 + ny.minute
    keep = (mins >= 7 * 60) & (mins < 11 * 60) & (ny.weekday < 5)
    rng = (df["high"] - df["low"]).to_numpy() / df["close"].to_numpy()
    summer = np.asarray([bool(t.dst()) for t in ny[keep]])
    s = pd.DataFrame({"m": np.asarray(mins[keep]), "r": rng[keep], "summer": summer})
    print("\nBusiest New York minutes for gold, 2019-2023 (average 1-minute range, % of price):")
    for label, part in (("summer time (EDT)", s[s.summer]), ("winter time (EST)", s[~s.summer])):
        avg = part.groupby("m")["r"].mean().sort_values(ascending=False).head(4)
        top = ", ".join(f"{m // 60}:{m % 60:02d} ({v * 100:.3f}%)" for m, v in avg.items())
        print(f"  {label}: {top}")


if __name__ == "__main__":
    against_tradingview()
    busiest_minutes()
