"""Scorekeeping: performance numbers, Monte Carlo and random-entry runs.

Money: a $300,000 account. Test 1 risks a fixed $1,500 (0.5%) a trade, so 1R = $1,500.
Test 2 trades fixed lots; its "R" is A's risk in dollars at that entry (1.5 lots x 0.33%).
Sharpe comes from daily dollar results / $300,000, every NYSE trading day counted (no-trade
days are zero), annualised with sqrt(252). Drawdown % is from the highest account value
reached, without compounding.
"""
import numpy as np
import pandas as pd

import market_data as md

ACCOUNT = 300_000.0
SEED = 20261212


def trading_days(start, end):
    d = pd.bdate_range(start, pd.Timestamp(end) - pd.Timedelta(days=1))
    return d[~d.isin(list(md.HOLIDAYS))]


def daily(df, start, end, col="usd"):
    return df.groupby("day")[col].sum().reindex(trading_days(start, end), fill_value=0.0)


def drawdown(usd):
    """Deepest fall from a high point: ($, % of the account at that high point)."""
    eq = ACCOUNT + np.r_[0.0, np.cumsum(usd)]
    peak = np.maximum.accumulate(eq)
    return float((peak - eq).max()), float(((peak - eq) / peak).max())


def streaks(x):
    """Longest run of winning trades (> 0) and of losing trades (<= 0)."""
    best = {True: 0, False: 0}
    run, prev = 0, None
    for w in np.asarray(x) > 0:
        run = run + 1 if w == prev else 1
        prev = w
        best[w] = max(best[w], run)
    return best[True], best[False]


def sharpe(day):
    r = day.to_numpy() / ACCOUNT
    return float(r.mean() / r.std(ddof=1) * np.sqrt(252)) if r.std() > 0 else np.nan


def summary(df, start, end):
    """Every number the brief asks for, before and after costs."""
    n = len(df)
    if n == 0:
        return dict(trades=0)
    df = df.sort_values("exit_time")
    R, g = df["R"].to_numpy(), df["gross_R"].to_numpy()
    usd = df["usd"].to_numpy()
    win, loss = R[R > 0], R[R <= 0]
    se = R.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
    day, gday = daily(df, start, end), daily(df, start, end, "gross_usd")
    dd_usd, dd_pct = drawdown(usd)
    gdd_usd, _ = drawdown(df["gross_usd"].to_numpy())
    ws, ls = streaks(R)
    years = len(trading_days(start, end)) / 252
    out = dict(
        trades=n, trades_per_year=n / years,
        win_rate=len(win) / n, gross_win_rate=float((g > 0).mean()),
        avg_win_R=win.mean() if len(win) else 0.0, avg_loss_R=loss.mean() if len(loss) else 0.0,
        reward_risk=win.mean() / -loss.mean() if len(win) and len(loss) and loss.mean() < 0 else np.nan,
        profit_factor=win.sum() / -loss.sum() if loss.sum() < 0 else np.nan,
        gross_profit_factor=g[g > 0].sum() / -g[g <= 0].sum() if (g <= 0).any() and g[g <= 0].sum() < 0 else np.nan,
        avg_R=R.mean(), ci_low=R.mean() - 1.96 * se, ci_high=R.mean() + 1.96 * se,
        gross_avg_R=g.mean(), cost_R=(g - R).mean(), total_R=R.sum(), gross_total_R=g.sum(),
        avg_usd=usd.mean(), total_usd=usd.sum(), gross_total_usd=df["gross_usd"].sum(),
        usd_per_year=usd.sum() / years,
        sharpe=sharpe(day), gross_sharpe=sharpe(gday),
        max_dd_usd=dd_usd, max_dd_pct=dd_pct, gross_max_dd_usd=gdd_usd,
        worst_day_usd=float(day.min()), best_day_usd=float(day.max()),
        longest_win_streak=ws, longest_loss_streak=ls,
        longs=float((df["side"] > 0).mean()))
    for why in ("target", "stop", "breakeven", "time"):
        if "why" in df:
            out[f"exit_{why}"] = float((df["why"] == why).mean())
    if "first" in df:
        out["first_target_hit"] = float(df["first"].mean())
        out["median_risk"] = float(df["risk"].median())
    if "adds" in df:
        out["any_add"] = float((df["adds"] >= 1).mean())
        out["both_adds"] = float((df["adds"] >= 2).mean())
        out["avg_worst_open_usd"] = float(df["worst_open_usd"].mean())
        out["worst_open_usd"] = float(df["worst_open_usd"].min())
        out["worst_trade_usd"] = float(usd.min())
    return out


def equity(df, start, end):
    """Daily equity curve, after and before costs."""
    return pd.DataFrame({"equity": ACCOUNT + daily(df, start, end).cumsum(),
                         "equity_before_costs": ACCOUNT + daily(df, start, end, "gross_usd").cumsum()})


# ------------------------------------------------------------ random entries
def random_runs(pool, n, runs=1000, seed=SEED):
    """Average net result of `runs` random traders, each taking n trades from the pool."""
    rng = np.random.default_rng(seed)
    return pool[rng.integers(0, len(pool), (runs, n))].mean(axis=1)


# --------------------------------------------------------------- Monte Carlo
def monte_carlo(usd, runs=10_000, seed=SEED):
    """Resample the trades (with replacement, same count) 10,000 times: deepest drawdown
    in $ and %, longest losing streak, and the final result."""
    rng = np.random.default_rng(seed)
    x = np.asarray(usd, float)
    n = len(x)
    out = {k: np.empty(runs) for k in ("dd_usd", "dd_pct", "loss_streak", "final")}
    for a in range(0, runs, 1000):
        s = x[rng.integers(0, n, (min(1000, runs - a), n))]
        eq = ACCOUNT + np.c_[np.zeros(len(s)), np.cumsum(s, axis=1)]
        peak = np.maximum.accumulate(eq, axis=1)
        out["dd_usd"][a:a + len(s)] = (peak - eq).max(axis=1)
        out["dd_pct"][a:a + len(s)] = ((peak - eq) / peak).max(axis=1)
        out["final"][a:a + len(s)] = s.sum(axis=1)
        run = best = np.zeros(len(s))
        for j in range(n):
            run = (run + 1) * (s[:, j] <= 0)
            best = np.maximum(best, run)
        out["loss_streak"][a:a + len(s)] = best
    return out


def mc_table(mc):
    rows = []
    for k, v in mc.items():
        rows.append(dict(measure=k, p5=np.percentile(v, 5), p50=np.percentile(v, 50),
                         p95=np.percentile(v, 95), worst=v.max() if k != "final" else v.min()))
    return pd.DataFrame(rows)
