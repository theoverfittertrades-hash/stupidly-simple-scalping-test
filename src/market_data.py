"""Load 1-minute prices and cut them into New York mornings.

All clock times are New York, daylight saving included (pandas' America/New_York).
A Day holds that date's 1-minute candles from 8:00 to 16:00 and the 5-minute candles
built from them. Two things come from the continuous price series instead, because gold
trades through the night:
  * body20: the average body of the 20 five-minute candles before each candle, and
  * atr: the 15-minute ATR(14) as it stood when each candle closed.
Both use only candles that had closed by then. The daily labels (ADX, ATR as % of price)
come from the previous finished trading day, which ends at 17:00 New York.
"""
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.environ.get("PAT_HOME", os.path.join(HERE, ".."))
DATA = os.path.join(HOME, "data")
MARKETS = ("XAUUSD", "NAS100", "SPX", "EURUSD")
LABEL = {"XAUUSD": "Gold", "NAS100": "Nasdaq 100", "SPX": "S&P 500", "EURUSD": "EURUSD"}

PERIODS = {"in_sample": ("2019-01-01", "2024-01-01"), "out_of_sample": ("2024-01-01", "2026-12-01")}
WINDOW = (8 * 60, 16 * 60)          # each Day keeps 8:00-16:00 New York
MIN_COVER = 0.95                    # share of 1-minute candles a traded window must have

# NYSE full-day closures: no 9:30 open, so no opening range. Gold still trades on most.
HOLIDAYS = set(pd.to_datetime("""
2018-11-22 2018-12-05 2018-12-25
2019-01-01 2019-01-21 2019-02-18 2019-04-19 2019-05-27 2019-07-04 2019-09-02 2019-11-28 2019-12-25
2020-01-01 2020-01-20 2020-02-17 2020-04-10 2020-05-25 2020-07-03 2020-09-07 2020-11-26 2020-12-25
2021-01-01 2021-01-18 2021-02-15 2021-04-02 2021-05-31 2021-07-05 2021-09-06 2021-11-25 2021-12-24
2022-01-17 2022-02-21 2022-04-15 2022-05-30 2022-06-20 2022-07-04 2022-09-05 2022-11-24 2022-12-26
2023-01-02 2023-01-16 2023-02-20 2023-04-07 2023-05-29 2023-06-19 2023-07-04 2023-09-04 2023-11-23 2023-12-25
2024-01-01 2024-01-15 2024-02-19 2024-03-29 2024-05-27 2024-06-19 2024-07-04 2024-09-02 2024-11-28 2024-12-25
2025-01-01 2025-01-09 2025-01-20 2025-02-17 2025-04-18 2025-05-26 2025-06-19 2025-07-04 2025-09-01 2025-11-27 2025-12-25
2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25
""".split()))

NS_MIN = 60 * 10**9


def wilder(x, n=14):
    return pd.Series(x).ewm(alpha=1 / n, adjust=False).mean().to_numpy()


def candles(df, minutes):
    """Continuous candles on the clock (5-minute candles start at :00, :05 ...). Empty
    slots (weekends, gaps) are dropped. Index = start time, UTC."""
    q = df.resample(f"{minutes}min").agg({"open": "first", "high": "max", "low": "min", "close": "last"})
    return q.dropna()


def daily_labels(df):
    """ADX(14) and ATR(14) as % of price from trading days ending 17:00 New York.
    Row D holds the values of the last trading day that had finished before D's morning."""
    local = df.index.tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=7)
    key = local.normalize()
    g = df.groupby(key)
    d = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                      "close": g["close"].last(), "n": g.size()})
    d = d[(d.n >= 300) & (d.index.weekday < 5)]
    h, l, c = d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy()
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.c_[h - l, np.abs(h - pc), np.abs(l - pc)], axis=1)
    up, dn = np.r_[np.nan, h[1:] - h[:-1]], np.r_[np.nan, l[:-1] - l[1:]]
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0.0)
    atr = wilder(tr)
    pdi, ndi = 100 * wilder(pdm) / atr, 100 * wilder(ndm) / atr
    dx = 100 * np.abs(pdi - ndi) / np.maximum(pdi + ndi, 1e-12)
    adx = wilder(np.nan_to_num(dx))
    out = pd.DataFrame({"adx": adx, "atr_pct": atr / c, "close": c}, index=d.index)
    out.iloc[:30] = np.nan                                # warm-up
    return out.shift(1)                                   # the previous finished day


class Day:
    """One New York date, 8:00-16:00. Index arrays point into the 1-minute arrays."""

    def __init__(self, date, t, m, o, h, l, c, body20, atr5, atr1):
        self.date, self.t, self.m = date, t, m
        self.o, self.h, self.l, self.c = o, h, l, c
        k = m // 5
        first = np.flatnonzero(np.r_[True, k[1:] != k[:-1]])
        self.i5 = first                                    # first 1-minute candle of each 5-minute one
        self.j5 = np.r_[first[1:], len(m)]                 # just after its last
        self.m5 = k[first] * 5                             # its start, minutes after midnight
        self.o5, self.c5 = o[first], c[self.j5 - 1]
        self.h5, self.l5 = np.maximum.reduceat(h, first), np.minimum.reduceat(l, first)
        self.body20, self.atr5, self.atr1 = body20, atr5, atr1
        self.kend = np.full(len(m), -1)                    # 5-minute candle that 1-minute candle i closes
        self.kend[self.j5 - 1] = np.arange(len(first))
        self.adx = self.atr_pct = np.nan

    def at(self, minute):
        """Index of the first 1-minute candle at or after this clock minute."""
        return int(np.searchsorted(self.m, minute))

    def covered(self, a, b):
        """Does a .. b (minutes after midnight) have at least 95% of its 1-minute candles?"""
        return (self.at(b) - self.at(a)) >= MIN_COVER * (b - a)


class Market:
    def __init__(self, name, df):
        self.name = name
        c5 = candles(df, 5)
        c15 = candles(df, 15)
        body = (c5["close"] - c5["open"]).abs()
        b20 = body.rolling(20).mean().shift(1)             # the 20 candles before, not this one
        start5 = c5.index.asi8
        # 15-minute ATR(14), known when each 15-minute candle closes.
        h, l, c = (c15[x].to_numpy() for x in ("high", "low", "close"))
        pc = np.r_[c[0], c[:-1]]
        atr15 = wilder(np.max(np.c_[h - l, np.abs(h - pc), np.abs(l - pc)], axis=1))
        atr15[:30] = np.nan
        close15 = c15.index.asi8 + 15 * NS_MIN

        def atr_at(ns):
            i = np.searchsorted(close15, ns, "right") - 1
            return np.where(i >= 0, atr15[np.clip(i, 0, None)], np.nan)

        local = df.index.tz_convert("America/New_York").tz_localize(None)
        mins = np.asarray(local.hour * 60 + local.minute).astype(np.int64)
        keep = (mins >= WINDOW[0]) & (mins < WINDOW[1]) & np.asarray(local.weekday < 5)
        idx = np.flatnonzero(keep)
        dkey = np.asarray(local[idx].normalize()).astype("datetime64[D]").astype(np.int64)
        cuts = np.flatnonzero(np.r_[True, dkey[1:] != dkey[:-1], True])
        o_, h_, l_, c_ = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
        ns = df.index.asi8
        labels = daily_labels(df)
        self.days = []
        for a, b in zip(cuts[:-1], cuts[1:]):
            ii = idx[a:b]
            date = pd.Timestamp(local[ii[0]].normalize())
            if date in HOLIDAYS or len(ii) < 60:
                continue
            m = mins[ii]
            t = ns[ii]
            k5 = m // 5
            first = np.flatnonzero(np.r_[True, k5[1:] != k5[:-1]])
            s5 = t[first] - (m[first] % 5) * NS_MIN        # 5-minute candle start, UTC ns
            pos = np.searchsorted(start5, s5)
            day = Day(date, t, m, o_[ii], h_[ii], l_[ii], c_[ii],
                      b20.to_numpy()[np.clip(pos, 0, len(b20) - 1)],
                      atr_at(s5 + 5 * NS_MIN), atr_at(t + NS_MIN))
            if date in labels.index:
                day.adx, day.atr_pct = labels.at[date, "adx"], labels.at[date, "atr_pct"]
            self.days.append(day)
        self.dates = pd.DatetimeIndex([d.date for d in self.days])
        self.labels = labels

    def between(self, start, end):
        a, b = pd.Timestamp(start), pd.Timestamp(end)
        return [d for d in self.days if a <= d.date < b]


def frame(name, phase="in_sample"):
    """1-minute prices. In-sample reads only the 2018-2023 file, so it physically cannot
    see 2024. Out-of-sample adds the sealed file to 2022-2023 (with four months' warm-up):
    only the walk-forward uses those years, to pick its 2024 setting as it did in-sample."""
    def read(p):
        d = pd.read_csv(os.path.join(DATA, f"{name}_1m_{p}.csv.gz"), index_col="time", parse_dates=["time"])
        return d[(d["high"] >= d["low"]) & (d["low"] > 0) & (d["volume"] > 0)]
    df = read("in_sample")
    df = df[df.index >= pd.Timestamp("2018-09-01", tz="UTC")]
    if phase == "out_of_sample":
        df = pd.concat([df[df.index >= pd.Timestamp("2021-09-01", tz="UTC")], read("out_of_sample")])
    return df[~df.index.duplicated()].sort_index()


def load(name, phase="in_sample"):
    return Market(name, frame(name, phase))


def spread(name, phase="in_sample"):
    """Median NY-morning bid-ask spread by year, measured by download_data.py."""
    import json
    path = os.path.join(DATA, f"spread_{name}_{phase}.json")
    return {int(k): v for k, v in json.load(open(path)).items()} if os.path.exists(path) else {}


def clean_walk(df, seed, steps=10):
    """A textbook random walk with gold's timetable: each real 1-minute candle is replaced by
    `steps` random price steps whose size follows that candle's range (so 8:30 and 9:30 stay
    busy), and its open, high, low and close are read off those steps exactly. Price is a
    martingale (log steps carry a -sigma^2/2 drift), there are no gaps, and nothing inside a
    candle is hidden, so the only thing that can tilt a result is our 'worse first' rule."""
    rng = np.random.default_rng(seed)
    rngp = (np.log(df["high"].to_numpy()) - np.log(df["low"].to_numpy()))
    sig = np.maximum(0.6 * rngp, 1e-6) / np.sqrt(steps)
    n = len(df)
    up, dn, last = np.empty(n), np.empty(n), np.empty(n)
    for a in range(0, n, 50_000):                                 # in chunks, to keep memory small
        s = sig[a:a + 50_000, None]
        path = np.cumsum(rng.standard_normal((len(s), steps)) * s - 0.5 * s ** 2, axis=1)
        up[a:a + len(s)] = np.maximum(path.max(axis=1), 0.0)     # within each minute, from its open
        dn[a:a + len(s)] = np.minimum(path.min(axis=1), 0.0)
        last[a:a + len(s)] = path[:, -1]
    o = np.r_[0.0, np.cumsum(last)[:-1]] + np.log(df["open"].to_numpy()[0])
    h, l, c = o + up, o + dn, o + last
    return pd.DataFrame({"open": np.exp(o), "high": np.exp(h), "low": np.exp(l), "close": np.exp(c),
                         "volume": df["volume"].to_numpy()}, index=df.index)


def coin_flip(df, seed):
    """Random-walk prices: every real 1-minute candle keeps its size and wicks, but a coin
    decides whether it points up or down (the gap from the last close too). No rule can
    have an edge here, so a fair engine must average about zero before costs."""
    rng = np.random.default_rng(seed)
    lo = np.log(df["open"].to_numpy())
    up, dn, body = (np.log(df[x].to_numpy()) - lo for x in ("high", "low", "close"))
    flip = rng.random(len(df)) < 0.5
    gap = np.r_[0.0, lo[1:] - np.log(df["close"].to_numpy()[:-1])] * np.where(rng.random(len(df)) < 0.5, -1, 1)
    up, dn, body = np.where(flip, -dn, up), np.where(flip, -up, dn), np.where(flip, -body, body)
    start = lo[0] + np.cumsum(gap) + np.r_[0.0, np.cumsum(body)[:-1]]
    # Re-anchor so the fake market sits at the real price level on average (keeps $ costs comparable).
    start += np.log(df["open"].to_numpy()).mean() - start.mean()
    return pd.DataFrame({"open": np.exp(start), "high": np.exp(start + up), "low": np.exp(start + dn),
                         "close": np.exp(start + body), "volume": df["volume"].to_numpy()}, index=df.index)
