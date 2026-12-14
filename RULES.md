# The rules, written before testing

Drafted on 13 December 2026, before any backtest result on real prices existed. Every results folder stores this file's SHA-256 fingerprint (`results/*/run_info.json`), so a later edit would show.

What had been looked at before this was written:
- Our brief (12 December 2026). The video times below are the brief's. The transcript couldn't be pulled (the vidIQ account had no credits), and the background file `trade-with-pat-claim-test.md` isn't on this Mac.
- The 2019-2023 price files, used only to check candles, the clock and the indicators.
- The engine run on random-walk prices (`results/random_walk*/`).
- One look at the sealed years: gold from 8:00 to 10:00 New York on 19 November 2026, to check our clock against TradingView. Two candles were compared, nothing was saved and no strategy was run.

**Status: locked, 13 December 2026.** On 13 December 2026 we chose to use the defaults first, then run the variants. The open questions at the end are settled that way. This file and the code were fingerprinted before the first run on real prices (`results/written_before_in_sample.sha256`). After the 2019-2023 run, with no rule changed, we decided to run 2024-2026 once with the rules as they stand. They were locked then (`results/rules_locked.sha256`); only this paragraph changed.

## The questions

1. Does his opening range method make money after costs?
2. How much of a high win rate comes from adding to losing trades rather than from the entry?

Video: Trade with Pat, "Scalping Strategy Made Stupidly Simple" (6 December 2026), https://www.youtube.com/watch?v=2CVhYmo_TwM

Out of scope: his robot (no code), his supply zone method (he picks zones by eye), and whether he makes money himself. We test rules as we coded them from one video. A fail would mean these rules, as coded, did not work. It would not show whether he makes money. Right of reply: if we misread a rule, he can send us the exact rules and we'll re-run the test.

## The pass mark (Test 1)

Test 1 **passes** only if all three are true:

1. The average trade is above zero after costs.
2. It beats at least 950 of 1,000 random-entry runs. Each run takes the same number of trades on random days. Every random trade copies one real trade's entry minute, side, stop distance (in 15-minute ATR), first-target distance (in R) and order type. It then uses the same exits and costs.
3. 2024 to 2026 agrees: points 1 and 2 hold again there, run once after the rules are locked.

| Period | Dates | Use |
|---|---|---|
| In-sample | Jan 2019 to Dec 2023 (includes the Covid crash and 2022) | Build, choose settings, stress-test |
| Out-of-sample | Jan 2024 to Nov 2026 | Downloaded and run once, only after the rules are locked |

## Test 1: the opening range, as rules

All times are New York, with daylight saving. The examples are for longs; shorts are the mirror image. 5-minute candles start on the clock (9:45, 9:50 ...).

| Step | Where (brief) | What he says | Our rule | Exact or ours? |
|---|---|---|---|---|
| Range | 1:06 | First 15-minute candle from 9:30 | High and low of 9:30-9:45 | Exact |
| Direction | 1:45 | 5-minute close outside the range | The first 5-minute close outside the range, from 9:45, sets the side for the day. A later close beyond the other edge doesn't cancel it | Exact idea; "doesn't cancel" is ours |
| Displacement | 2:34-3:16 | A big impulsive candle | That candle or a later one closes outside on the same side. Its body points the trade's way and is at least 1.5 times the average body of the 20 five-minute candles before it. Gold trades overnight, so those 20 can include candles from before 9:30 | Ours |
| Flip zone | 2:20 | Old support or resistance | Not coded: he gives no definition | Left out |
| Retest | 3:28-3:55 | Retest of the range edge, a wick, then a turn | A 5-minute candle after the displacement candle opens outside the range, wicks to the edge or beyond (any depth), and closes back outside. A candle that opens inside and closes outside is a breakout, not a retest | Ours |
| Entry | 3:28-3:55 | | Buy at the next 1-minute open. The latest entry allowed is the 11:30 open | Ours |
| Stop | (none stated) | No starting stop | Beyond the retest wick, plus 10% of the 15-minute ATR(14) at that candle's close | Ours |
| First target | 4:17-4:53 | Take some when a low breaks with a close, then stop to break-even | A 5-minute close beyond the furthest point reached from 9:30 up to the candle before the retest. Close half at the next open, and move the stop to the entry | Exact idea; half and the next open are ours |
| The rest | 5:35-5:47 | More partials, then a final target; no numbers | 3R from the entry, or out at 12:00 | Ours |
| How many | | | One trade a day. Risk 0.5% of $300,000 ($1,500) a trade, fixed, not compounded. Size in fractions of an ounce (not rounded to 0.01 lots) | Ours |

He names no market for this method. The main test is gold, because his account trades gold.

### Variants (each labelled, all reported)

| Variant | What changes |
|---|---|
| Range 8:30-8:45 | The range his 19 November chart draws. Same 11:30 and 12:00 times. 8:30 is when US data comes out, so this candle is often a news spike |
| Displacement 1.0x, 2.0x, off | Off: the direction candle is enough |
| Limit order at the edge | After the displacement candle closes, a limit order sits at the edge until 11:30. The wick isn't known at the fill, so the stop is the middle of the opening range. Inside the fill candle only the stop can count |
| 1-minute turn | A 1-minute candle (instead of 5-minute) opens outside, wicks to the edge and closes outside. Buy the next 1-minute open. Stop beyond that 1-minute wick plus 10% of 15-minute ATR |
| All out at 2R | No partial and no break-even move: stop, 2R or 12:00 |
| Retest may open inside | Open question 4: the retest candle may open inside the range, as long as it wicks to the edge and closes outside |
| Limit order, stop at far side | Open question 5: the limit-entry variant with its stop at the far side of the opening range instead of the middle |

## Test 2: adding to losers, as rules

His history: 1.5 lots, then 3, then 6. First adds came 0.30% to 0.37% of price against him, and the one second add a further 0.52%. For the add on the 26th he gives a condition (a wick into supply, a close back inside, 8:19-8:31), but he picks zones by eye and gives no rule for size or for when to stop. So we use the distances from his history, in % of price, because gold cost about $1,300 in 2019 and $2,000 in 2023.

| Plan | Rules |
|---|---|
| A | 1.5 lots, stop 0.33% away, target 0.33% away, out at 12:00 |
| B | The same first trade, plus 3 lots 0.33% against and 6 lots a further 0.5% against (0.5% of the first add's price). No stop. Close everything when the whole position is up by A's target in dollars, before costs, or at 12:00 |
| C-ladder | B with one stop 0.33% beyond the 6-lot level, from the start |
| C-trail | B with the stop 0.33% beyond the latest fill (on 30 November his box moved up and kept its stop distance). See the note below |

**Why there are two Cs.** The brief's C ("a stop 0.33% beyond the last add") clashes with the ladder. Before any add, a stop 0.33% from the entry sits at exactly the first add's price. After the first add, a stop 0.33% beyond it is hit before the second add, which is 0.5% further. So in C-trail the add fills first at that shared price, the stop moves 0.33% beyond it, and the 6-lot add can never fill. C-ladder keeps the whole ladder and puts one stop beyond it. Both are reported.

Each plan runs on three sets of entries, all at a 1-minute open and all out by 12:00:
1. Test 1's entries: same day, minute and side.
2. Random entries on gold: one a day at a random minute from 9:45 to 11:30, with a coin flip for the side. One seed in the main tables, then 100 seeds for the spread.
3. Random entries on random-walk gold (coin-flip candles; see the random-walk check).

Test 2's "R" is A's risk in dollars at that entry (1.5 lots x 0.33% of price), so years with different gold prices can be compared.

## Markets and data

Dukascopy 1-minute bid prices, the free public feed. October 2018 to December 2018 is used only to warm up the indicators.

| Market | Dukascopy | Used for |
|---|---|---|
| Gold | XAU/USD | Both tests |
| Nasdaq 100 | USATECH.IDX/USD | Market-type check, locked Test 1 rules |
| S&P 500 | USA500.IDX/USD | Same |
| EURUSD | EUR/USD | Same |

Days: NYSE holidays are skipped (no 9:30 open). Early-close days are kept, because we're out by 12:00. A day is skipped if 9:30-12:00 (8:30-12:00 for that variant) is missing more than 5% of its 1-minute candles.

The clock was checked twice:
- **Against TradingView, 19 November 2026.** The 8:30 candle came out 3727.2 / 3711.6 against 3727.3 / 3711.5, and the 9:30 candle 3717.5 / 3707.5 against 3717.6 / 3707.1.
- **Inside 2019-2023.** Gold's busiest minute is 8:30 (US data) in both summer and winter time.

## Costs

Prices are bids, so the spread is paid once a round trip. Slippage is paid on every market order: the entry, stops, the first-target exit and the 12:00 exit. Limit orders slip nothing: the 3R target, the limit-entry variant, and Test 2's adds and close-out.

| Market | Spread | Slippage a side | Commission, round trip |
|---|---|---|---|
| Gold | $0.25 an ounce (brief) | $0.10 an ounce | $7 a 100-oz lot ($0.07 an ounce), as on his account |
| Nasdaq 100 | Measured: about 1.1-1.5 points | 0.5 points | None (index CFD, spread only) |
| S&P 500 | Measured: about 0.5 points | 0.25 points | None |
| EURUSD | Measured: about 0.3 pips | 0.1 pip | $7 a 100,000-euro lot (0.7 pips) |

"Measured" is Dukascopy's median ask-minus-bid at the 10:00, 11:00 and 12:00 New York hourly closes, each year. Gold's measured spread was $0.29-0.39 in 2019-2023, above the brief's $0.25, so it's also run as a cost scenario.

## How fills work

Every trade is followed on 1-minute candles.
- **Two levels in one candle:** the worse one counts first. For Test 1, a stop and a target in the same candle is a stop. For Test 2, price goes from the open to the adverse extreme first (adds, then the stop, in the order price reaches them), then to the favourable extreme.
- **Levels price opens through:** a stop fills at the open (worse) and a limit fills at the open (better).
- **Market entries** are at a candle's open, so the whole candle counts after the entry.

## Stress tests

| Test | How |
|---|---|
| Out-of-sample | 2024 to Nov 2026, run once after the lock |
| Market periods | Each year 2019-2023 on its own, and the Covid crash (20 February to 30 April 2020) |
| Market types | Trending v ranging days (daily ADX(14) above 25 v below 20) and high v low volatility (daily ATR(14) as % of price, top v bottom third), from the previous finished trading day (gold's day ends 17:00 New York). The volatility cut points come from 2019-2023 and are reused for 2024-2026. Then the locked rules on Nasdaq 100, S&P 500 and EURUSD |
| Parameter sensitivity, Test 1 | One at a time, every result shown. Displacement 0 / 1.0 / 1.25 / 1.5 / 2.0 / 2.5. Stop buffer 0 / 5 / 10 / 20 / 30% of ATR. Final target 2 / 2.5 / 3 / 4 / 5R. Entry cut-off 10:30 / 11:00 / 11:30 / 11:45. Exit 12:00 / 13:00 / 14:00 / 16:00. Partial 0 / 33 / 50 / 67% |
| Parameter sensitivity, Test 2 | First add 0.2 / 0.33 / 0.5%. Second add 0.33 / 0.5 / 0.75% further. A's stop and target 0.25 / 0.33 / 0.5%. Exit 12:00 / 13:00 / 16:00. All four plans, on Test 1's entries and random entries |
| Monte Carlo | 10,000 resamples of the trades: deepest drawdown ($ and %), longest losing streak, final result (5th, 50th and 95th percentiles, and the worst) |
| Walk-forward | Pick the best of 36 settings (displacement off/1.0/1.5/2.0 x buffer 0/10/20% x target 2/3/4R) by average R after costs on two years, with at least 30 trades. Trade it on the next year: 2021, 2022, 2023 (2024, 2025, 2026 in the final run, from 2022 on) |
| Slippage and commission | As planned, then doubled. Also: before costs, spread doubled, everything doubled, measured spread |

Reported for every test: trade count, win rate, risk-reward (average win / average loss), profit factor, Sharpe, maximum drawdown, worst day, longest winning and losing streaks, equity curve. All before and after costs, in R and dollars. Sharpe uses daily dollar results / $300,000, with every NYSE trading day counted (no-trade days are zero), annualised with the square root of 252.

## Random-walk check

The same code runs on two kinds of fake gold, 2019-2023, 40 seeds each:

- **Coin-flip:** every real 1-minute candle keeps its size and wicks, and a coin picks its direction. This is what earlier episodes used.
- **Clean:** each minute is rebuilt from ten random steps sized to that minute's real range, so the candles are exact.

Before costs the averages must be about zero (within three standard errors). Test 1 should beat 950 of 1,000 random runs only about 5% of the time.

**What it found (13 December 2026):**

- **Test 2 passes on both walks.** A, B, C-ladder and C-trail average zero before costs, on random entries and on Test 1's entries. No average is more than 1.7 standard errors from zero.
- **Test 1's pass mark behaves.** It beat 950 of 1,000 random runs in 5% of coin-flip seeds and 2.5% of clean seeds, as luck predicts.
- **Test 1's averages tilt slightly** before costs, by about +0.03R (coin-flip) and +0.04R (clean). The limit variant tilts about -0.03R. That is not a fault in the rules. It comes from fills: a stop is filled at exactly its price whenever a candle reaches it, but a price that moves in steps jumps past the stop first, so that fill is slightly generous. A limit entry is the mirror image, filled at the edge just as price jumps through it.
- **Test 1's stops are tiny** (median about 0.5 of a 15-minute ATR, roughly $1.35 an ounce), so that jump is a noticeable share of 1R. Test 2's stops are 0.33% of price and show no tilt.
- **The proof** (`results/random_walk_clean/steps_check.csv`, 16 seeds, 2021-2022): make the clean walk finer and the tilt shrinks towards zero.

| Steps a minute | Test 1 before costs | Random entries before costs |
|---|---|---|
| 3 | +0.130R (± 0.030) | +0.098R (± 0.005) |
| 10 | +0.048R (± 0.028) | +0.049R (± 0.005) |
| 40 | -0.004R (± 0.026) | +0.030R (± 0.004) |
| 160 | +0.009R (± 0.025) | +0.012R (± 0.004) |

In real trading, price jumping past a stop is slippage, which is why the after-cost results charge $0.10 an ounce on every stop. On coin-flip gold the tilt is worth about $0.05 an ounce per stop, so the slippage covers it. The pass mark is unaffected, because the random-entry runs use the same fills on the same prices and get the same tilt.

## Open questions, settled 13 December 2026

Decision: use the defaults first, then run the variants.

1. Headline C: there's no single default, so both C-ladder and C-trail are reported side by side.
2. "2024 to 2026 agrees" = both pass conditions again.
3. Gold spread: $0.25 as the main cost; the measured spread is a cost scenario.
4. The retest candle must open outside the range. The alternative is the variant "retest may open inside".
5. The limit variant's stop is at the middle of the range. The alternative is the variant "limit order, stop at far side".
6. The engine takes the range time, timeframe and entry type as settings, so it can run other plans too.

## What we leave out

His flip zones (old support or resistance), his supply zones, judging a candle by eye, his extra partials, and anything his robot does. A computer can't copy those, and a skilled trader might do better or worse than these rules.
