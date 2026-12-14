# "Scalping Strategy Made Stupidly Simple": does it make money?

A test of two ideas from Trade with Pat's video [Scalping Strategy Made Stupidly Simple](https://www.youtube.com/watch?v=2CVhYmo_TwM) (6 December 2026), on gold. We turned the rules into code and ran them on 1-minute prices.

1. Does the opening range retest make money after costs?
2. How much of a high win rate comes from adding to losing trades rather than from the entry?

**Verdict: the retest lost money after costs in both periods, and the higher win rate comes from adding to losers, not from the entry.**

| | 2019-2023 | 2024 to Nov 2026 |
|---|---|---|
| Retest: trades | 465 | 280 |
| Retest: average trade before costs | +0.16R | -0.01R |
| Retest: average trade after costs | -0.31R | -0.25R |
| Retest: random-entry runs beaten (950 of 1,000 to pass) | 988 | 456 |
| Win rate on the retest's entries, without and with adds | 50% to 59% | 52% to 64% |
| Win rate on random entries, without and with adds | 50% to 59% | 50% to 64% |

R is the amount risked on a trade. Win rates are before costs. The [full report](report/stupidly-simple-scalping-test-report.pdf) has the charts, the stress tests and the limits of the test.

The video gives no number for the first stop, the size of the big candle, the final target or the exit time, so those are ours. `RULES.md` marks every choice that is ours, and we tried a range of values for each.

This tests rules as we coded them from one video. It does not test, or say anything about, the creator's own trading or income.

## Check it yourself

You need Python 3.9 or newer. Run these from this folder.

Install the packages:

```bash
python3 -m pip install -r requirements.txt
```

Download 2019-2023 prices for gold, Nasdaq 100, S&P 500 and EURUSD (about 110 MB, free, from Dukascopy; the feed can be slow):

```bash
python3 src/download_data.py
```

Check the engine (24 tests, under a minute; a few of them use the 2019-2023 prices):

```bash
python3 -m unittest discover -s tests -v
```

Run every test on 2019-2023, then draw its charts:

```bash
python3 src/experiments.py in_sample
python3 src/make_charts.py in_sample
```

The same for 2024 to November 2026 (about 60 MB):

```bash
python3 src/download_data.py out_of_sample --rules-locked
python3 src/experiments.py out_of_sample --rules-locked
python3 src/make_charts.py out_of_sample
```

Optional: check the New York clock, and run both tests on random-walk prices, where no edge can exist:

```bash
python3 src/clock_check.py
python3 src/noise_test.py 40
python3 src/noise_test.py 40 --clean
python3 src/noise_test.py --steps 16
```

These commands overwrite the files in `results/`. Set `PAT_HOME` to another folder to keep ours and write yours there.

If Dukascopy has corrected any old prices since December 2026, your numbers may differ slightly from ours.

## What's where

| File | What it is |
|---|---|
| `RULES.md` | The rules and the pass mark, with the video time for each, written before any result on real prices |
| `RESULTS_2019-2023.md` | Results of the first run |
| `RESULTS_2024-2026.md` | Results of the one run on unseen prices, next to the first |
| `src/opening_range.py` | The retest rules. Start here to check our reading of the video |
| `src/ladder.py` | The adding-to-losers plans: A, B, C-ladder and C-trail |
| `src/market_data.py` | New York days, 5- and 15-minute candles, ATR, daily ADX, both random walks |
| `src/stats.py` | Win rate, profit factor, Sharpe, drawdown, streaks, Monte Carlo, random-entry runs |
| `src/experiments.py` | Runs every test in `RULES.md` |
| `src/make_charts.py` | Draws the charts in `report/charts/` |
| `src/noise_test.py` | Both tests on random-walk prices |
| `src/clock_check.py` | Our New York clock against TradingView, and in summer v winter |
| `src/download_data.py` | Downloads the prices |
| `tests/test_engine.py` | Checks the candles, the clock, the fills and that nothing sees the future |
| `results/` | Every number in the report, and every trade |

## Fingerprints, and what differs in this copy

We fingerprinted the rules and code twice on 13 December 2026: before the first run on real prices (`results/written_before_in_sample.sha256`) and again before the 2024-2026 run (`results/rules_locked.sha256`). Between the two, only the status paragraph in `RULES.md` changed.

We reworded four files afterwards, for publication. No trading rule, setting, cost or calculation changed:

| File | What we changed |
|---|---|
| `RULES.md` | Took out a name. Replaced a line promising the creator a reply before publication with the offer at the end of this page. Took out a mention of an unrelated test |
| `src/opening_range.py` | Took out the same mention, in the comment at the top |
| `src/experiments.py` | Took out the name in one message. The check before the 2024-2026 run now reads `results/public_copy.sha256` |
| `src/download_data.py` | Took out the name in a comment and a message |

So those files no longer match the two original lists. `src/market_data.py`, `src/ladder.py` and `src/stats.py` still do:

```bash
shasum -a 256 -c results/rules_locked.sha256
```

To check that this copy hasn't changed since we published it:

```bash
shasum -a 256 -c results/public_copy.sha256
```

The fingerprints are our own record. They show that files match a list, not when the list was made.

## Found a mistake?

Open an issue. If we misread a rule, send us the timestamp or the exact rule and we will re-run the test and publish the result, whichever way it goes.

Education and commentary only, not financial advice. Code and report produced with the help of AI.
