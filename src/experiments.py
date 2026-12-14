"""Run every test in RULES.md on one period, and write every number to results/<phase>/.

Usage:
  python3 src/experiments.py in_sample                       # 2019-2023: build and stress tests
  python3 src/experiments.py in_sample --random-walk 7       # the whole run on random-walk prices
  python3 src/experiments.py out_of_sample --rules-locked    # 2024 to Nov 2026: once, after the lock

The out-of-sample run refuses to start unless --rules-locked is passed and the files listed
in results/public_copy.sha256 still match.
"""
import hashlib
import json
import os
import sys
import time
from dataclasses import asdict, replace

import numpy as np
import pandas as pd

import ladder as ld
import market_data as md
import opening_range as orr
import stats

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LOCKED = ["RULES.md", "src/market_data.py", "src/opening_range.py", "src/ladder.py", "src/stats.py",
          "src/experiments.py"]
SEED = stats.SEED

PERIODS = {"in_sample": [(str(y), f"{y}-01-01", f"{y + 1}-01-01") for y in range(2019, 2024)]
           + [("Covid crash (20 Feb - 30 Apr 2020)", "2020-02-20", "2020-05-01")],     # 2022 is one of the years
           "out_of_sample": [("2024", "2024-01-01", "2025-01-01"), ("2025", "2025-01-01", "2026-01-01"),
                             ("2026 (to Nov)", "2026-01-01", "2026-12-01")]}
SENSITIVITY = [
    ("displacement (x average body; 0 = off)", "disp", [0.0, 1.0, 1.25, 1.5, 2.0, 2.5]),
    ("stop buffer (x 15-min ATR)", "buffer", [0.0, 0.05, 0.10, 0.20, 0.30]),
    ("final target (R)", "target_r", [2.0, 2.5, 3.0, 4.0, 5.0]),
    ("entry cut-off (minutes after midnight)", "last_entry", [630, 660, 690, 705]),
    ("exit time (minutes after midnight)", "exit_min", [720, 780, 840, 960]),
    ("share closed at the first target", "partial", [0.0, 0.33, 0.5, 0.67]),
]
WF_GRID = [dict(disp=d, buffer=b, target_r=t) for d in (0.0, 1.0, 1.5, 2.0) for b in (0.0, 0.1, 0.2) for t in (2.0, 3.0, 4.0)]
LADDER_SENS = [
    ("first add (% against)", "step1", [0.002, 0.0033, 0.005]),
    ("second add (% further)", "step2", [0.0033, 0.005, 0.0075]),
    ("A's stop and target (%)", "pct", [0.0025, 0.0033, 0.005]),
    ("exit time (minutes after midnight)", "exit_min", [720, 780, 960]),
]
COSTS = [("before costs", dict(cost=0.0, spread_mult=0.0)), ("as planned", {}),
         ("slippage and commission doubled", dict(cost=2.0)), ("spread doubled", dict(spread_mult=2.0)),
         ("all costs doubled", dict(cost=2.0, spread_mult=2.0)), ("measured spread", dict(spread="measured"))]


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def check_lock():
    path = os.path.join(ROOT, "results", "public_copy.sha256")
    if not os.path.exists(path):
        sys.exit("No results/public_copy.sha256: can't check the locked files.")
    for line in open(path):
        h, f = line.split()
        if sha(os.path.join(ROOT, f)) != h:
            sys.exit(f"{f} doesn't match results/public_copy.sha256. Refusing to run.")


def ladder_with(plan, key, v):
    if key == "step1":
        return replace(plan, adds=((v, 3.0), (plan.adds[1][0], 6.0))) if plan.adds else plan
    if key == "step2":
        return replace(plan, adds=((plan.adds[0][0], 3.0), (v, 6.0))) if plan.adds else plan
    if key == "pct":
        return replace(plan, stop_pct=v, target_pct=v)
    return replace(plan, **{key: v})


def main(phase, fake_seed=None):
    t0 = time.time()
    start, end = md.PERIODS[phase]
    tag = phase if fake_seed is None else f"{phase}_random_walk_{fake_seed}"
    out = os.path.join(md.HOME, "results", tag)
    os.makedirs(out, exist_ok=True)
    rows = []

    def load(name, seed_shift=0):
        df = md.frame(name, phase)
        return md.Market(name, md.coin_flip(df, fake_seed + seed_shift) if fake_seed is not None else df)

    def add(section, name, df, a=start, b=end, **extra):
        s = stats.summary(df, a, b)
        rows.append({"section": section, "name": name, **extra, **s})
        return s

    def save(name, df):
        df.to_csv(os.path.join(out, name), index=False)

    def log(msg):
        print(f"[{time.time() - t0:5.0f}s] {msg}", flush=True)

    gold = load("XAUUSD")
    in_period = lambda df: df[(df.day >= pd.Timestamp(start)) & (df.day < pd.Timestamp(end))]   # noqa: E731

    # ---------------------------------------------------------------- Test 1
    main_tr, funnel = orr.run(gold, orr.BASE, start, end, funnel=True)
    s = add("Test 1", "main", main_tr)
    save("test1_trades_main.csv", main_tr)
    stats.equity(main_tr, start, end).to_csv(os.path.join(out, "test1_equity_main.csv"))
    pool = orr.random_pool(gold, main_tr, orr.BASE, start, end, 20000, SEED)
    runs = stats.random_runs(pool[:, 1], len(main_tr), 1000, SEED)
    beaten = int((runs < s["avg_R"]).sum())
    passmark = dict(trades=len(main_tr), avg_R=s["avg_R"], gross_avg_R=s["gross_avg_R"],
                    random_runs_beaten=beaten, random_runs=1000, random_median_R=float(np.median(runs)),
                    random_pool_gross_avg_R=float(pool[:, 0].mean()),
                    passed=bool(s["avg_R"] > 0 and beaten >= 950), funnel=funnel)
    np.save(os.path.join(out, "test1_random_runs.npy"), runs)
    log(f"Test 1 main: {len(main_tr)} trades")

    var_trades = []
    for name, cfg in orr.VARIANTS.items():
        if name == "main":
            continue
        tr = orr.run(gold, cfg, start, end)
        p = orr.random_pool(gold, tr, cfg, start, end, 10000, SEED)
        vs = add("Test 1 variants", name, tr)
        rows[-1]["random_runs_beaten"] = int((stats.random_runs(p[:, 1], len(tr), 1000, SEED) < vs["avg_R"]).sum()) if len(tr) else 0
        var_trades.append(tr.assign(variant=name))
    save("test1_trades_variants.csv.gz", pd.concat(var_trades))
    log("variants")

    for name, kw in COSTS:
        add("Test 1 costs", name, orr.run(gold, replace(orr.BASE, **kw), start, end))
    for name, a, b in PERIODS[phase]:
        add("Test 1 periods", name, main_tr[(main_tr.day >= a) & (main_tr.day < b)], a, b)

    # Market types, labelled from the previous day. Volatility cut points come from 2019-2023.
    if phase == "in_sample":
        lab = gold.labels.loc[(gold.labels.index >= start) & (gold.labels.index < end), "atr_pct"].dropna()
        cuts = dict(low=float(lab.quantile(1 / 3)), high=float(lab.quantile(2 / 3)))
    else:
        cuts = json.load(open(os.path.join(md.HOME, "results", "in_sample", "run_info.json")))["volatility_cuts"]
    types = [("trending (ADX above 25)", main_tr.adx > 25), ("ranging (ADX below 20)", main_tr.adx < 20),
             ("high volatility (top third)", main_tr.atr_pct >= cuts["high"]),
             ("low volatility (bottom third)", main_tr.atr_pct <= cuts["low"])]
    for name, mask in types:
        add("Test 1 market types", name, main_tr[mask.fillna(False)])

    other = []
    for i, m in enumerate(("NAS100", "SPX", "EURUSD")):
        mk = load(m, i + 1)
        tr = orr.run(mk, orr.BASE, start, end)
        p = orr.random_pool(mk, tr, orr.BASE, start, end, 10000, SEED)
        ms = add("Test 1 other markets", md.LABEL[m], tr)
        rows[-1]["random_runs_beaten"] = int((stats.random_runs(p[:, 1], len(tr), 1000, SEED) < ms["avg_R"]).sum()) if len(tr) else 0
        rows[-1]["spread_used"] = json.dumps({y: orr.spread_for(m, y, "brief") for y in sorted(set(tr.day.dt.year))})
        other.append(tr.assign(market=m))
    save("test1_trades_other_markets.csv.gz", pd.concat(other))
    log("costs, periods, market types, other markets")

    for label, key, values in SENSITIVITY:
        for v in values:
            add("Test 1 sensitivity", label, orr.run(gold, replace(orr.BASE, **{key: v}), start, end), value=v,
                base=bool(getattr(orr.BASE, key) == v))
    log("sensitivity")

    # Walk-forward: pick the grid setting with the best average after costs on two years,
    # trade it on the next. Test years: every year with two years before it.
    wf_start = pd.Timestamp(start).year - (0 if phase == "in_sample" else 2)
    grid = {i: orr.run(gold, replace(orr.BASE, **g), f"{wf_start}-01-01", end) for i, g in enumerate(WF_GRID)}
    wf, picked = [], []
    for y in range(wf_start + 2, pd.Timestamp(end).year + (1 if pd.Timestamp(end).month > 1 else 0)):
        a, b = pd.Timestamp(f"{y - 2}-01-01"), pd.Timestamp(f"{y}-01-01")
        score = {i: t[(t.day >= a) & (t.day < b)]["R"] for i, t in grid.items()}
        best = max((i for i in score if len(score[i]) >= 30), key=lambda i: score[i].mean())
        test = grid[best][(grid[best].day >= b) & (grid[best].day < pd.Timestamp(f"{y + 1}-01-01"))]
        mtest = main_tr[(main_tr.day >= b) & (main_tr.day < pd.Timestamp(f"{y + 1}-01-01"))]
        wf.append(dict(test_year=y, **WF_GRID[best], train_avg_R=score[best].mean(), train_trades=len(score[best]),
                       test_trades=len(test), test_avg_R=test["R"].mean() if len(test) else np.nan,
                       main_avg_R_same_year=mtest["R"].mean() if len(mtest) else np.nan))
        picked.append(test)
    save("test1_walk_forward.csv", pd.DataFrame(wf))
    stitched = pd.concat(picked)
    if len(stitched):
        a = f"{wf[0]['test_year']}-01-01"
        add("Test 1 walk-forward", "picked each year, stitched", in_period(stitched), max(a, start), end)
        add("Test 1 walk-forward", "main, same years", main_tr[main_tr.day >= a], max(a, start), end)
    log("walk-forward")

    mc = stats.monte_carlo(main_tr["usd"].to_numpy())
    stats.mc_table(mc).assign(test="Test 1 main").to_csv(os.path.join(out, "monte_carlo.csv"), index=False)
    np.savez_compressed(os.path.join(out, "test1_monte_carlo.npz"), **mc)

    # ---------------------------------------------------------------- Test 2
    days = gold.between(start, end)
    walk_gold = md.Market("XAUUSD", md.coin_flip(md.frame("XAUUSD", phase), SEED if fake_seed is None else fake_seed + 99))
    sets = {"Test 1 entries": ld.test1_entries(gold, main_tr),
            "random entries on gold": ld.random_entries(days, SEED),
            "random entries on random-walk prices": ld.random_entries(walk_gold.between(start, end), SEED)}
    t2, q2, mcs = [], [], [stats.mc_table(mc).assign(test="Test 1 main")]
    for set_name, entries in sets.items():
        for plan in ld.PLANS.values():
            r = ld.run(entries, plan)
            add("Test 2", f"{plan.name} | {set_name}", r, plan=plan.name, entry_set=set_name)
            t2.append(r.assign(plan=plan.name, entry_set=set_name))
            q2.append(dict(entry_set=set_name, plan=plan.name, trades=len(r),
                           win_rate=(r.usd > 0).mean(), win_rate_before_costs=(r.gross_usd > 0).mean(),
                           avg_usd=r.usd.mean(), avg_R=r.R.mean(), gross_avg_R=r.gross_R.mean()))
            if set_name == "Test 1 entries":
                for name, a, b in PERIODS[phase]:
                    add("Test 2 periods", f"{plan.name} | {name}", r[(r.day >= a) & (r.day < b)], a, b, plan=plan.name)
                for name, mask in (("trending (ADX above 25)", r.adx > 25), ("ranging (ADX below 20)", r.adx < 20),
                                   ("high volatility (top third)", r.atr_pct >= cuts["high"]),
                                   ("low volatility (bottom third)", r.atr_pct <= cuts["low"])):
                    add("Test 2 market types", f"{plan.name} | {name}", r[mask.fillna(False)], plan=plan.name)
                for cname, kw in (("slippage and commission doubled", dict(cost=2.0)), ("all costs doubled", dict(cost=2.0, spread_mult=2.0))):
                    add("Test 2 costs", f"{plan.name} | {cname}", ld.run(entries, replace(plan, **kw)), plan=plan.name)
                m2 = stats.monte_carlo(r["usd"].to_numpy())
                mcs.append(stats.mc_table(m2).assign(test=f"Test 2 {plan.name}, Test 1 entries"))
    save("test2_trades.csv.gz", pd.concat(t2))
    save("test2_win_rates.csv", pd.DataFrame(q2))
    pd.concat(mcs).to_csv(os.path.join(out, "monte_carlo.csv"), index=False)
    log("Test 2 main sets")

    seeds = []
    for k in range(100):
        ent = ld.random_entries(days, SEED + 1 + k)
        for plan in ld.PLANS.values():
            r = ld.run(ent, plan)
            seeds.append(dict(seed=SEED + 1 + k, plan=plan.name, trades=len(r), win_rate=(r.usd > 0).mean(),
                              win_rate_before_costs=(r.gross_usd > 0).mean(), avg_R=r.R.mean(),
                              gross_avg_R=r.gross_R.mean(), total_usd=r.usd.sum(), worst_day_usd=stats.daily(r, start, end).min()))
    save("test2_random_entry_seeds.csv", pd.DataFrame(seeds))
    log("Test 2 random-entry seeds")

    for label, key, values in LADDER_SENS:
        for v in values:
            for plan in ld.PLANS.values():
                lad = ladder_with(plan, key, v)
                for set_name in ("Test 1 entries", "random entries on gold"):
                    add("Test 2 sensitivity", f"{plan.name} | {label} | {set_name}", ld.run(sets[set_name], lad),
                        plan=plan.name, value=v, entry_set=set_name)
    log("Test 2 sensitivity")

    table = pd.DataFrame(rows)
    save("summary.csv", table)
    info = dict(phase=phase, random_walk_seed=fake_seed, start=start, end=end,
                run_at=pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
                fingerprints={f: sha(os.path.join(ROOT, f)) for f in LOCKED if os.path.exists(os.path.join(ROOT, f))},
                volatility_cuts=cuts, test1_pass_mark=passmark, base_config=asdict(orr.BASE),
                plans={k: asdict(v) for k, v in ld.PLANS.items()}, account=stats.ACCOUNT, risk_usd=orr.RISK_USD,
                costs=orr.COSTS, gold_days=len(days), seconds=round(time.time() - t0))
    json.dump(info, open(os.path.join(out, "run_info.json"), "w"), indent=1, default=str)
    log(f"done: {out}")
    print(json.dumps(passmark, indent=1, default=str))


if __name__ == "__main__":
    a = sys.argv[1:]
    phase = next((x for x in a if x in md.PERIODS), "in_sample")
    seed = int(a[a.index("--random-walk") + 1]) if "--random-walk" in a else None
    if phase == "out_of_sample" and seed is None:
        if "--rules-locked" not in a:
            sys.exit("Refusing to run 2024 onwards: pass --rules-locked only after the rules are locked.")
        check_lock()
    main(phase, seed)
