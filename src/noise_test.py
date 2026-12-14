"""Test of the test: run both tests on random-walk copies of gold, 2019-2023.

Every real 1-minute candle keeps its size and wicks, but a coin decides whether it points
up or down, so no rule can have an edge. Before costs every average must be about zero:
Test 1 and each variant, and A, B and C on both random entries and Test 1's entries. If one
isn't, the engine has a bug. Test 1 should also beat 950 of 1,000 random-entry runs only
about 5% of the time.

Two kinds of random walk:
  default   coin-flip copies of real gold candles (as in earlier episodes)
  --clean   a textbook random walk on gold's timetable, built from 10 steps a minute,
            so nothing inside a candle is hidden (market_data.clean_walk)

Usage:  python3 src/noise_test.py [seeds] [--clean]      (default 40 seeds)
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

import ladder as ld
import market_data as md
import opening_range as orr
import stats

START, END = md.PERIODS["in_sample"]


def main(seeds=40, kind="coin_flip"):
    out = os.path.join(md.HOME, "results", "random_walk" if kind == "coin_flip" else "random_walk_clean")
    make = md.coin_flip if kind == "coin_flip" else md.clean_walk
    os.makedirs(out, exist_ok=True)
    df = md.frame("XAUUSD")
    trades, rows = [], []
    for seed in range(1, seeds + 1):
        t0 = time.time()
        fake = md.Market("XAUUSD", make(df, 1000 + seed))
        days = fake.between(START, END)
        for name, cfg in orr.VARIANTS.items():
            tr = orr.run(fake, cfg, START, END)
            trades.append(pd.DataFrame({"seed": seed, "test": "Test 1", "set": name,
                                        "gross_R": tr["gross_R"], "R": tr["R"], "win": tr["gross_R"] > 0}))
            if name == "main":
                main_tr = tr
                pool = orr.random_pool(fake, tr, cfg, START, END, size=5000, seed=seed)
                beat = float((stats.random_runs(pool[:, 1], len(tr), 1000, seed) < tr["R"].mean()).mean())
                rows.append(dict(seed=seed, trades=len(tr), gross_avg_R=tr["gross_R"].mean(),
                                 avg_R=tr["R"].mean(), beat=beat, pool_gross_R=pool[:, 0].mean()))
        for set_name, entries in (("random entries", ld.random_entries(days, seed)),
                                  ("Test 1 entries", ld.test1_entries(fake, main_tr))):
            for plan in ld.PLANS.values():
                r = ld.run(entries, plan)
                trades.append(pd.DataFrame({"seed": seed, "test": f"Test 2 {plan.name}", "set": set_name,
                                            "gross_R": r["gross_R"], "R": r["R"], "win": r["gross_R"] > 0,
                                            "gross_usd": r["gross_usd"]}))
        print(f"seed {seed}: Test 1 {len(main_tr)} trades, gross {rows[-1]['gross_avg_R']:+.3f}R, "
              f"beats {rows[-1]['beat']:.0%} of random runs ({time.time() - t0:.0f}s)", flush=True)
    allt = pd.concat(trades, ignore_index=True)
    allt.to_csv(os.path.join(out, "random_walk_trades.csv.gz"), index=False)
    runs = pd.DataFrame(rows)
    runs.to_csv(os.path.join(out, "random_walk_test1_runs.csv"), index=False)
    g = allt.groupby(["test", "set"])
    summ = pd.DataFrame({
        "trades": g.size(), "gross_avg_R": g["gross_R"].mean(),
        "se": g["gross_R"].std() / np.sqrt(g.size()), "win_rate_before_costs": g["win"].mean(),
        "avg_R_after_costs": g["R"].mean(), "gross_avg_usd": g["gross_usd"].mean()}).reset_index()
    summ["z"] = summ.gross_avg_R / summ.se
    summ["ok"] = summ.z.abs() < 3
    summ.to_csv(os.path.join(out, "random_walk_summary.csv"), index=False)
    verdict = dict(seeds=seeds, all_averages_about_zero=bool(summ.ok.all()),
                   worst_z=float(summ.z.abs().max()),
                   test1_share_beating_950_of_1000=float((runs.beat >= 0.95).mean()),
                   test1_median_beat=float(runs.beat.median()))
    json.dump(verdict, open(os.path.join(out, "random_walk_verdict.json"), "w"), indent=1)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(summ.round(4).to_string(index=False))
    print(json.dumps(verdict, indent=1))


def steps_check(seeds=16):
    """Why Test 1 averages a little above zero on random walks before costs: a stop is filled
    at exactly its price whenever a candle reaches it, but a price sampled in steps jumps past
    it first, so that fill is slightly generous (and a limit entry slightly harsh). If that is
    the cause, the tilt must shrink as the walk's steps get finer. Same engine, same rules."""
    out = os.path.join(md.HOME, "results", "random_walk_clean")
    os.makedirs(out, exist_ok=True)
    df = md.frame("XAUUSD")
    df = df[(df.index >= "2020-09-01") & (df.index < "2023-01-01")]
    a, b = "2021-01-01", "2023-01-01"
    rows = []
    for steps in (3, 10, 40, 160):
        g1, gp = [], []
        for seed in range(1, seeds + 1):
            fake = md.Market("XAUUSD", md.clean_walk(df, 500 + seed, steps))
            tr = orr.run(fake, orr.BASE, a, b)
            g1 += list(tr["gross_R"])
            gp += list(orr.random_pool(fake, tr, orr.BASE, a, b, 6000, seed)[:, 0])
        g1, gp = np.array(g1), np.array(gp)
        rows.append(dict(steps_a_minute=steps, test1_trades=len(g1), test1_gross_avg_R=g1.mean(),
                         test1_se=g1.std() / np.sqrt(len(g1)), random_entry_gross_avg_R=gp.mean(),
                         random_entry_se=gp.std() / np.sqrt(len(gp))))
        print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(os.path.join(out, "steps_check.csv"), index=False)


if __name__ == "__main__":
    a = sys.argv[1:]
    n = next((int(x) for x in a if x.isdigit()), 40)
    if "--steps" in a:
        steps_check(n if any(x.isdigit() for x in a) else 16)
    else:
        main(n, "clean" if "--clean" in a else "coin_flip")
