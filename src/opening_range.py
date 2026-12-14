"""Test 1: the opening range retest, as rules. Longs are described; shorts are the mirror.

RULES.md gives the video time for each rule, or marks it as ours. In brief:
  range         the 9:30-9:45 New York high and low
  direction     the first 5-minute close outside the range sets the side for the day
  displacement  that candle or a later one closes outside with a body (pointing the trade's
                way) at least 1.5x the average body of the 20 candles before it
  retest        a later 5-minute candle opens outside, wicks to the edge and closes back
                outside. Buy at the next open (no entries after 11:30)
  stop          beyond the retest wick, plus 10% of the 15-minute ATR(14)
  first target  a 5-minute close beyond the furthest point reached before the retest:
                close half at the next open, stop to entry
  the rest      3R, or out at 12:00
Every setting is a field of Config, so the same engine runs the variants (and other plans).
"""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

import market_data as md

ACCOUNT = 300_000.0
RISK_USD = 0.005 * ACCOUNT          # 0.5% a trade, fixed (not compounded)

# Costs per unit traded, in price units: gold per ounce, indices per index point, EURUSD per
# euro. Prices are bids, so the spread is paid once a round trip. Slippage is paid on each
# market order; limit orders (the 3R target, the limit-entry variant) slip nothing.
# Commission is round trip. spread=None means Dukascopy's measured New York morning median.
COSTS = {
    "XAUUSD": dict(spread=0.25, slip=0.10, commission=0.07),       # $7 per 100-oz lot (his account)
    "NAS100": dict(spread=None, slip=0.50, commission=0.0),        # index CFD: spread only, no commission
    "SPX":    dict(spread=None, slip=0.25, commission=0.0),
    "EURUSD": dict(spread=None, slip=0.00001, commission=0.00007),  # 0.1 pip; $7 per 100,000-euro lot
}
_SPREADS = {}


def spread_for(name, year, how="brief"):
    c = COSTS[name]["spread"]
    if how == "brief" and c is not None:
        return c
    if name not in _SPREADS:
        _SPREADS[name] = {**md.spread(name, "in_sample"), **md.spread(name, "out_of_sample")}
    s = _SPREADS[name]
    if not s:
        raise RuntimeError(f"no measured spread for {name}: run download_data.py")
    return s.get(year, s[min(s, key=lambda y: abs(y - year))])


@dataclass(frozen=True)
class Config:
    range_start: int = 570      # 9:30, minutes after midnight New York
    range_len: int = 15         # the first 15-minute candle
    disp: float = 1.5           # displacement body multiple; 0 = no displacement needed
    disp_n: int = 20            # (fixed in market_data: the 20 five-minute candles before)
    entry: str = "close5"       # "close5": 5-minute retest candle, buy next open
                                # "close1": the same on a 1-minute candle
                                # "limit":  limit order at the edge, stop at the range middle
    open_outside: bool = True   # the retest candle must open outside the range
    limit_stop: str = "middle"  # limit entries: stop at the range "middle" or its "far" side
    buffer: float = 0.10        # stop buffer beyond the wick, share of 15-minute ATR(14)
    partial: float = 0.5        # share closed at the first target (0 = none)
    breakeven: bool = True      # stop to entry after the first target
    target_r: float = 3.0       # the rest
    last_entry: int = 690       # 11:30: the latest entry
    exit_min: int = 720         # 12:00: everything out
    cost: float = 1.0           # multiplies slippage and commission
    spread_mult: float = 1.0
    spread: str = "brief"       # "brief": $0.25 for gold; "measured": Dukascopy's median


BASE = Config()
VARIANTS = {
    "main": BASE,
    "range 8:30-8:45": replace(BASE, range_start=510),
    "displacement 1.0x": replace(BASE, disp=1.0),
    "displacement 2.0x": replace(BASE, disp=2.0),
    "displacement off": replace(BASE, disp=0.0),
    "limit order at the edge": replace(BASE, entry="limit"),
    "1-minute turn": replace(BASE, entry="close1"),
    "all out at 2R": replace(BASE, partial=0.0, breakeven=False, target_r=2.0),
    # The two open questions, run as labelled alternatives (added before any real-price run).
    "retest may open inside": replace(BASE, open_outside=False),
    "limit order, stop at far side": replace(BASE, entry="limit", limit_stop="far"),
}


def signal(d, cfg):
    """Today's entry, from candles that have closed by then. Returns (setup, stage):
    setup = dict(side, e, entry, stop, F, mid, market) or None; stage says how far it got."""
    rs, re = cfg.range_start, cfg.range_start + cfg.range_len
    if not d.covered(rs, cfg.exit_min):
        return None, "data gaps"
    a, b = d.at(rs), d.at(re)
    if b - a < 0.8 * cfg.range_len:
        return None, "data gaps"
    RH, RL = float(d.h[a:b].max()), float(d.l[a:b].min())
    ks = np.flatnonzero((d.m5 >= re) & (d.m5 + 5 <= cfg.last_entry))
    # 1. Direction: the first 5-minute close outside the range.
    side = kdir = None
    for k in ks:
        if d.c5[k] > RH or d.c5[k] < RL:
            side, kdir = (1 if d.c5[k] > RH else -1), k
            break
    if side is None:
        return None, "no direction"
    edge = RH if side > 0 else RL
    # 2. Displacement: that candle or a later one closes outside, with a big body the trade's way.
    kd = None
    for k in ks[ks >= kdir]:
        body = d.c5[k] - d.o5[k]
        if side * (d.c5[k] - edge) > 0 and (cfg.disp <= 0 or (side * body > 0 and abs(body) >= cfg.disp * d.body20[k])):
            kd = k
            break
    if kd is None:
        return None, "no displacement"
    adv = d.l if side > 0 else d.h                         # 1-minute wicks towards the stop
    far = d.h if side > 0 else d.l
    n = len(d.m)
    # 3. The retest.
    if cfg.entry == "close5":
        adv5 = d.l5 if side > 0 else d.h5
        for k in ks[ks > kd]:
            opened_ok = side * (d.o5[k] - edge) > 0 or not cfg.open_outside
            if opened_ok and side * (edge - adv5[k]) >= 0 and side * (d.c5[k] - edge) > 0:
                e = int(d.j5[k])
                if e >= n or d.m[e] > cfg.last_entry:
                    return None, "no retest"
                i0 = int(d.i5[k])
                stop = float(adv5[k] - side * cfg.buffer * d.atr5[k])
                F = float(far[a:i0].max() if side > 0 else far[a:i0].min())
                entry, mid, market = float(d.o[e]), False, True
                break
        else:
            return None, "no retest"
    elif cfg.entry == "close1":
        i = int(d.j5[kd])
        while i < n - 1 and d.m[i] + 1 <= cfg.last_entry:
            opened_ok = side * (d.o[i] - edge) > 0 or not cfg.open_outside
            if opened_ok and side * (edge - adv[i]) >= 0 and side * (d.c[i] - edge) > 0:
                break
            i += 1
        else:
            return None, "no retest"
        e = i + 1
        if d.m[e] > cfg.last_entry:
            return None, "no retest"
        stop = float(adv[i] - side * cfg.buffer * d.atr1[i])
        F = float(far[a:i].max() if side > 0 else far[a:i].min())
        entry, mid, market = float(d.o[e]), False, True
    elif cfg.entry == "limit":
        i = int(d.j5[kd])
        while i < n and d.m[i] <= cfg.last_entry:
            if side * (edge - adv[i]) >= 0:
                break
            i += 1
        else:
            return None, "no retest"
        e = i
        gapped = side * (d.o[i] - edge) <= 0                # opened at or through the edge
        entry = float(d.o[i]) if gapped else float(edge)
        mid, market = not gapped, False
        stop = (RH + RL) / 2 if cfg.limit_stop == "middle" else (RL if side > 0 else RH)
        F = float(far[a:i].max() if side > 0 else far[a:i].min())
    else:
        raise ValueError(cfg.entry)
    if not np.isfinite(stop) or side * (entry - stop) <= 0:
        return None, "entry past stop"
    return dict(side=side, e=e, entry=entry, stop=stop, F=F, mid=mid, market=market, RH=RH, RL=RL), "trade"


def walk(d, e, side, entry, stop, F, target, cfg, mid=False):
    """Follow a trade on 1-minute candles from index e to the exit time.
    If one candle touches two levels, the worse counts first (the stop). If the entry came
    inside candle e (a limit fill), only the stop can count in that candle.
    Returns ([(share, price, market order?, why)], last index)."""
    o, c = d.o, d.c
    adv = d.l if side > 0 else d.h
    fav = d.h if side > 0 else d.l
    end = d.at(cfg.exit_min)
    s, rem, exits = stop, 1.0, []
    want_first = cfg.partial > 0 and F is not None
    pend = -1
    for i in range(e, end):
        inside = i == e and mid
        if i == pend:                                       # first target: half out at this open
            exits.append((cfg.partial, float(o[i]), True, "first"))
            rem -= cfg.partial
            if cfg.breakeven and side * (entry - s) > 0:
                s = entry
        if side * (adv[i] - s) <= 0:
            px = float(o[i]) if (side * (o[i] - s) < 0 and not inside) else s
            exits.append((rem, px, True, "breakeven" if s == entry else "stop"))
            return exits, i
        if not inside and side * (fav[i] - target) >= 0:
            px = float(o[i]) if side * (o[i] - target) > 0 else target
            exits.append((rem, px, False, "target"))
            return exits, i
        k = d.kend[i]
        if want_first and k >= 0 and side * (d.c5[k] - F) > 0:
            pend, want_first = i + 1, False
    last = min(end, len(o) - 1)
    px = float(o[end]) if end < len(o) else float(c[-1])
    if pend == end:
        exits.append((cfg.partial, px, True, "first"))
        rem -= cfg.partial
    exits.append((rem, px, True, "time"))
    return exits, last


def settle(name, year, side, entry, stop, exits, cfg, market_entry):
    """(gross R, cost R) for one trade."""
    risk = side * (entry - stop)
    gross = sum(sh * side * (px - entry) for sh, px, _, _ in exits)
    n_market = (1.0 if market_entry else 0.0) + sum(sh for sh, _, mk, _ in exits if mk)
    c = COSTS[name]
    paid = cfg.spread_mult * spread_for(name, year, cfg.spread) + cfg.cost * (c["commission"] + c["slip"] * n_market)
    return gross / risk, paid / risk


def trade(market, d, cfg=BASE):
    """Today's trade as a dict, or (None, stage)."""
    st, stage = signal(d, cfg)
    if st is None:
        return None, stage
    side, e, entry, stop, F = st["side"], st["e"], st["entry"], st["stop"], st["F"]
    risk = side * (entry - stop)
    target = entry + side * cfg.target_r * risk
    exits, k = walk(d, e, side, entry, stop, F, target, cfg, st["mid"])
    g, c = settle(market.name, d.date.year, side, entry, stop, exits, cfg, st["market"])
    atr = d.atr1[e - 1] if e > 0 else np.nan
    return dict(
        day=d.date, side=side, e=e, minute=int(d.m[e]),
        entry_time=pd.Timestamp(d.t[e], tz="UTC"), exit_time=pd.Timestamp(d.t[k], tz="UTC"),
        entry=entry, stop=stop, first_level=F, target=target, risk=risk,
        risk_atr=risk / atr if atr > 0 else np.nan, first_R=side * (F - entry) / risk,
        exit=sum(sh * px for sh, px, _, _ in exits), why=exits[-1][3], first=any(x[3] == "first" for x in exits),
        market_entry=st["market"], gross_R=g, cost_R=c, R=g - c, usd=(g - c) * RISK_USD,
        gross_usd=g * RISK_USD, size=RISK_USD / risk, adx=d.adx, atr_pct=d.atr_pct), "trade"


COLUMNS = ["day", "side", "e", "minute", "entry_time", "exit_time", "entry", "stop", "first_level", "target",
           "risk", "risk_atr", "first_R", "exit", "why", "first", "market_entry", "gross_R", "cost_R", "R",
           "usd", "gross_usd", "size", "adx", "atr_pct"]


def run(market, cfg=BASE, start="2019-01-01", end="2024-01-01", funnel=False):
    rows, stages = [], {}
    for d in market.between(start, end):
        t, stage = trade(market, d, cfg)
        stages[stage] = stages.get(stage, 0) + 1
        if t:
            rows.append(t)
    df = pd.DataFrame(rows, columns=COLUMNS)
    return (df, stages) if funnel else df


# ----------------------------------------------------------- random entries
def random_pool(market, trades, cfg, start, end, size=20000, seed=1):
    """Random-entry trades for the pass mark. Each copies one real trade's entry minute,
    side, stop distance (in 15-minute ATR), first-target distance (in R) and order type,
    then takes it on a random day with the same exits and costs.
    Returns an array of rows (gross R, net R)."""
    rng = np.random.default_rng(seed)
    days = [d for d in market.between(start, end) if d.covered(cfg.range_start, cfg.exit_min)]
    src = trades[["side", "minute", "risk_atr", "first_R", "market_entry"]].dropna().to_numpy(object)
    out = []
    while len(out) < size:
        side, minute, ratr, fr, mkt = src[rng.integers(len(src))]
        d = days[rng.integers(len(days))]
        e = d.at(int(minute))
        if e == 0 or e >= len(d.o) or d.m[e] > minute + 2 or not d.atr1[e - 1] > 0:
            continue
        side, entry = int(side), float(d.o[e])
        risk = float(ratr) * d.atr1[e - 1]
        stop = entry - side * risk
        F = entry + side * float(fr) * risk if cfg.partial > 0 else None
        exits, _ = walk(d, e, side, entry, stop, F, entry + side * cfg.target_r * risk, cfg)
        g, c = settle(market.name, d.date.year, side, entry, stop, exits, cfg, bool(mkt))
        out.append((g, g - c))
    return np.array(out)
