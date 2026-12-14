"""Test 2: adding to losing trades on gold. Longs are described; shorts are the mirror.

Distances are % of price, because gold cost about $1,300 in 2019 and $2,000 in 2023.
  A        1.5 lots, stop 0.33% away, target 0.33% away, out at 12:00
  B        the same first trade, plus 3 lots 0.33% against and 6 lots a further 0.5% against
           (0.5% of the first add's price). No stop. Close everything when the whole position
           is up by A's target in dollars (before costs), or at 12:00
  C-ladder B with one stop 0.33% beyond the 6-lot level, from the start
  C-trail  B with the stop 0.33% beyond the latest fill. Before any add that is exactly the
           first add's price: the add fills and the stop moves 0.33% beyond it, so the 6-lot
           add (0.5% further) can never fill. RULES.md explains why there are two Cs.

Fills, worst case first: inside each 1-minute candle, price goes from the open to the
adverse extreme first (adds, then the stop, in the order price reaches them), then to the
favourable extreme (the target). A level price opens through fills at the open.
Adds and the target are limit orders (no slippage); the entry, the stop and the 12:00 exit
are market orders.
"""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

LOT = 100.0                          # ounces in a lot
COST = dict(spread=0.25, slip=0.10, commission=0.07)   # $ per ounce, as in Test 1


@dataclass(frozen=True)
class Ladder:
    name: str = "A"
    first_lots: float = 1.5
    adds: tuple = ()                 # ((distance beyond the previous fill, lots), ...)
    stop: str = "fixed"              # "fixed": stop_pct from entry | "none" | "ladder" | "trail"
    stop_pct: float = 0.0033
    target: str = "price"            # "price": target_pct from entry | "dollars": A's target in $
    target_pct: float = 0.0033
    exit_min: int = 720              # 12:00
    cost: float = 1.0                # multiplies slippage and commission
    spread_mult: float = 1.0


A = Ladder("A")
B = Ladder("B", adds=((0.0033, 3.0), (0.005, 6.0)), stop="none", target="dollars")
C_LADDER = replace(B, name="C-ladder", stop="ladder")
C_TRAIL = replace(B, name="C-trail", stop="trail")
PLANS = {"A": A, "B": B, "C-ladder": C_LADDER, "C-trail": C_TRAIL}


def simulate(d, e, side, lad):
    """One ladder trade entered at the open of 1-minute candle e. Returns a dict."""
    P0 = float(d.o[e])
    fills = [(lad.first_lots * LOT, P0)]
    levels, p = [], P0
    for dist, lots in lad.adds:
        p = p * (1 - side * dist)
        levels.append((p, lots * LOT))
    D = lad.first_lots * LOT * lad.target_pct * P0          # A's target in dollars
    nxt = 0

    def stop_price():
        if lad.stop == "none":
            return None
        if lad.stop == "fixed":
            return P0 * (1 - side * lad.stop_pct)
        if lad.stop == "ladder":
            return (levels[-1][0] if levels else P0) * (1 - side * lad.stop_pct)
        return fills[-1][1] * (1 - side * lad.stop_pct)     # trail

    def target_price():
        if lad.target == "price":
            return P0 * (1 + side * lad.target_pct)
        oz = sum(q for q, _ in fills)
        return sum(q * x for q, x in fills) / oz + side * D / oz

    def open_pnl(price):
        return sum(q * side * (price - x) for q, x in fills)

    end = d.at(lad.exit_min)
    worst = 0.0
    exit_px = why = None
    k = e
    for k in range(e, end):
        o = float(d.o[k])
        adv = float(d.l[k] if side > 0 else d.h[k])
        fav = float(d.h[k] if side > 0 else d.l[k])
        if k > e and side * (o - target_price()) >= 0:      # opened through the target
            exit_px, why = o, "target"
            break
        while True:                                         # open -> adverse extreme
            S = stop_price()
            ev = []
            if nxt < len(levels) and side * (levels[nxt][0] - adv) >= 0:
                ev.append((max(side * (o - levels[nxt][0]), 0.0), 0))
            if S is not None and side * (S - adv) >= 0:
                ev.append((max(side * (o - S), 0.0), 1))
            if not ev:
                break
            ev.sort()       # nearest first; a tie (or both opened through) fills the add first
            if ev[0][1] == 0:
                lv, q = levels[nxt]
                fills.append((q, o if side * (o - lv) < 0 else lv))
                nxt += 1
                continue
            exit_px, why = (o if side * (o - S) < 0 else S), "stop"
            break
        if why:
            worst = min(worst, open_pnl(exit_px))
            break
        worst = min(worst, open_pnl(adv))
        T = target_price()
        if side * (fav - T) >= 0:                           # adverse extreme -> favourable
            exit_px, why = T, "target"
            break
    else:
        k = min(end, len(d.o) - 1)
        exit_px, why = (float(d.o[end]) if end < len(d.o) else float(d.c[-1])), "time"
        worst = min(worst, open_pnl(exit_px))
    oz = sum(q for q, _ in fills)
    gross = open_pnl(exit_px)
    market_exit = why != "target"
    paid = (lad.spread_mult * COST["spread"] * oz
            + lad.cost * (COST["commission"] * oz + COST["slip"] * (fills[0][0] + (oz if market_exit else 0.0))))
    unit = lad.first_lots * LOT * lad.stop_pct * P0           # A's risk in $: our "R" for Test 2
    return dict(day=d.date, side=side, minute=int(d.m[e]), entry_time=pd.Timestamp(d.t[e], tz="UTC"),
                exit_time=pd.Timestamp(d.t[k], tz="UTC"), entry=P0, adds=len(fills) - 1, lots=oz / LOT,
                exit=exit_px, why=why, gross_usd=gross, cost_usd=paid, usd=gross - paid, unit=unit,
                gross_R=gross / unit, R=(gross - paid) / unit, worst_open_usd=worst, adx=d.adx, atr_pct=d.atr_pct)


def run(days_entries, lad):
    """days_entries: iterable of (Day, entry index, side)."""
    return pd.DataFrame([simulate(d, e, s, lad) for d, e, s in days_entries])


def random_entries(days, seed, first=585, last=690, exit_min=720):
    """One entry a day at a random minute from 9:45 to 11:30, coin-flip side."""
    rng = np.random.default_rng(seed)
    out = []
    for d in days:
        minute, side = int(rng.integers(first, last + 1)), (1 if rng.random() < 0.5 else -1)
        if not d.covered(first, exit_min):
            continue
        e = d.at(minute)
        if e < len(d.o) and d.m[e] <= minute + 2:
            out.append((d, e, side))
    return out


def test1_entries(market, trades):
    """The same entries as Test 1: same day, same minute, same side, at that candle's open."""
    by_date = {d.date: d for d in market.days}
    return [(by_date[t.day], int(t.e), int(t.side)) for t in trades.itertuples()]
