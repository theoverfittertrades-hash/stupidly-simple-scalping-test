"""Checks that the engine builds its candles and clock correctly, can't see the future,
and fills trades the way RULES.md says. No test looks at a profit or loss on real prices:
real gold is used only to check candles, clock and indicators; trades are checked on
made-up days and on random-walk gold.

    python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import ladder as ld              # noqa: E402
import market_data as md         # noqa: E402
import opening_range as orr      # noqa: E402

RNG = np.random.default_rng(7)


def make_day(bars, start=480, date="2021-03-03", body20=0.2, atr=1.0, until=960):
    """A made-up Day. bars: {minute: (o, h, l, c)}; minutes not given repeat the last close
    as a flat candle (h/l 0.01 either side)."""
    m = np.arange(start, until)
    o, h, l, c = (np.empty(len(m)) for _ in range(4))
    last = None
    for i, mm in enumerate(m):
        if mm in bars:
            o[i], h[i], l[i], c[i] = bars[mm]
        else:
            x = last if last is not None else 99.0
            o[i], h[i], l[i], c[i] = x, x + 0.01, x - 0.01, x
        last = c[i]
    date = pd.Timestamp(date)
    t = (date + pd.to_timedelta(m, "min")).tz_localize("America/New_York").tz_convert("UTC").asi8
    n5 = len(np.unique(m // 5))
    return md.Day(date, t, m, o, h, l, c, np.full(n5, body20), np.full(n5, atr), np.full(len(m), atr))


def hm(s):
    a, b = s.split(":")
    return int(a) * 60 + int(b)


def long_setup():
    """Range 98-100. 9:45 candle breaks out with a big body (high 101.2, close 101).
    9:50 candle opens outside, wicks to 99.9, closes 100.5: the retest. Entry 9:55 at 100.5,
    stop 99.9 - 0.1 x ATR(1) = 99.8, risk 0.7, first target level 101.2, 3R = 102.6."""
    b = {hm("9:30"): (99, 100.0, 98.9, 99), hm("9:31"): (99, 99.1, 98.0, 99)}
    b.update({hm("9:45"): (99.5, 99.9, 99.4, 99.8), hm("9:46"): (99.8, 100.3, 99.7, 100.2),
              hm("9:47"): (100.2, 100.8, 100.1, 100.7), hm("9:48"): (100.7, 101.2, 100.6, 100.9),
              hm("9:49"): (100.9, 101.1, 100.8, 101.0)})
    b.update({hm("9:50"): (101.0, 101.0, 100.6, 100.6), hm("9:51"): (100.6, 100.7, 100.2, 100.3),
              hm("9:52"): (100.3, 100.4, 99.9, 100.1), hm("9:53"): (100.1, 100.4, 100.0, 100.3),
              hm("9:54"): (100.3, 100.6, 100.2, 100.5)})
    return b


class MadeUpTrades(unittest.TestCase):
    def test_full_long_trade(self):
        b = long_setup()
        b.update({hm("9:55"): (100.5, 100.9, 100.4, 100.8), hm("9:56"): (100.8, 101.0, 100.7, 100.9),
                  hm("9:57"): (100.9, 101.2, 100.8, 101.1), hm("9:58"): (101.1, 101.4, 101.0, 101.3),
                  hm("9:59"): (101.3, 101.6, 101.2, 101.5),                       # closes above 101.2
                  hm("10:00"): (101.5, 101.9, 101.4, 101.8), hm("10:01"): (101.8, 102.7, 101.7, 102.5)})
        d = make_day(b)
        s, stage = orr.signal(d, orr.BASE)
        self.assertEqual(stage, "trade")
        self.assertEqual((s["side"], d.m[s["e"]]), (1, hm("9:55")))
        self.assertAlmostEqual(s["entry"], 100.5)
        self.assertAlmostEqual(s["stop"], 99.8)
        self.assertAlmostEqual(s["F"], 101.2)
        exits, k = orr.walk(d, s["e"], 1, 100.5, 99.8, 101.2, 100.5 + 3 * 0.7, orr.BASE)
        self.assertEqual([x[3] for x in exits], ["first", "target"])
        self.assertAlmostEqual(exits[0][1], 101.5)                                  # next open after the close
        self.assertAlmostEqual(exits[1][1], 102.6)
        g, c = orr.settle("XAUUSD", 2021, 1, 100.5, 99.8, exits, orr.BASE, True)
        self.assertAlmostEqual(g, (0.5 * 1.0 + 0.5 * 2.1) / 0.7)
        self.assertAlmostEqual(c, (0.25 + 0.07 + 0.10 * 1.5) / 0.7)                # entry + half at market

    def test_breakeven_after_first_target(self):
        b = long_setup()
        b.update({hm("9:59"): (100.5, 101.6, 100.4, 101.5), hm("10:00"): (101.5, 101.5, 100.3, 100.4)})
        d = make_day(b)
        s, _ = orr.signal(d, orr.BASE)
        exits, _ = orr.walk(d, s["e"], 1, s["entry"], s["stop"], s["F"], 102.6, orr.BASE)
        self.assertEqual([x[3] for x in exits], ["first", "breakeven"])
        self.assertAlmostEqual(exits[1][1], 100.5)

    def test_same_candle_stop_and_target_counts_the_stop(self):
        b = long_setup()
        b[hm("9:56")] = (100.5, 103.0, 99.0, 100.5)
        d = make_day(b)
        s, _ = orr.signal(d, orr.BASE)
        exits, _ = orr.walk(d, s["e"], 1, s["entry"], s["stop"], s["F"], 102.6, orr.BASE)
        self.assertEqual(exits[-1][3], "stop")

    def test_gap_through_stop_fills_at_the_open(self):
        b = long_setup()
        b[hm("9:57")] = (99.0, 99.2, 98.8, 99.1)
        d = make_day(b)
        s, _ = orr.signal(d, orr.BASE)
        exits, _ = orr.walk(d, s["e"], 1, s["entry"], s["stop"], s["F"], 102.6, orr.BASE)
        self.assertEqual(exits[-1][3], "stop")
        self.assertAlmostEqual(exits[-1][1], 99.0)

    def test_out_at_noon(self):
        d = make_day(long_setup())
        s, _ = orr.signal(d, orr.BASE)
        exits, k = orr.walk(d, s["e"], 1, s["entry"], s["stop"], s["F"], 102.6, orr.BASE)
        self.assertEqual(exits[-1][3], "time")
        self.assertEqual(d.m[k], hm("12:00"))

    def test_retest_must_open_outside(self):
        b = long_setup()
        b[hm("9:50")] = (99.8, 101.0, 99.7, 100.6)                                 # opens inside the range
        s, stage = orr.signal(make_day(b), orr.BASE)
        self.assertEqual(stage, "no retest")
        s, stage = orr.signal(make_day(b), orr.VARIANTS["retest may open inside"])
        self.assertEqual(stage, "trade")

    def test_limit_stop_at_far_side(self):
        s, _ = orr.signal(make_day(long_setup()), orr.VARIANTS["limit order, stop at far side"])
        self.assertAlmostEqual(s["stop"], 98.0)

    def test_displacement_needs_a_big_body(self):
        s, stage = orr.signal(make_day(long_setup(), body20=1.2), orr.BASE)       # body 1.2 < 1.5 x 1.2
        self.assertEqual(stage, "no displacement")
        s, stage = orr.signal(make_day(long_setup(), body20=1.2), orr.VARIANTS["displacement 1.0x"])
        self.assertEqual(stage, "trade")

    def test_no_entry_after_cutoff(self):
        cfg = orr.Config(last_entry=hm("9:54"))
        s, stage = orr.signal(make_day(long_setup()), cfg)
        self.assertNotEqual(stage, "trade")

    def test_limit_entry(self):
        d = make_day(long_setup())
        s, stage = orr.signal(d, orr.VARIANTS["limit order at the edge"])
        self.assertEqual(stage, "trade")
        self.assertEqual(d.m[s["e"]], hm("9:52"))                                  # first touch of 100
        self.assertAlmostEqual(s["entry"], 100.0)
        self.assertAlmostEqual(s["stop"], 99.0)                                    # middle of 98-100
        self.assertTrue(s["mid"])
        self.assertFalse(s["market"])

    def test_one_minute_turn(self):
        d = make_day(long_setup())
        s, stage = orr.signal(d, orr.VARIANTS["1-minute turn"])
        self.assertEqual(stage, "trade")
        self.assertEqual(d.m[s["e"]], hm("9:53"))                                  # the 9:52 candle turned
        self.assertAlmostEqual(s["stop"], 99.9 - 0.1)

    def test_short_mirror(self):
        """Flip every price around 99: the long becomes a short with mirrored levels."""
        d = make_day({k: (198 - o, 198 - l, 198 - h, 198 - c) for k, (o, h, l, c) in long_setup().items()})
        s, stage = orr.signal(d, orr.BASE)
        self.assertEqual((stage, s["side"]), ("trade", -1))
        self.assertAlmostEqual(s["entry"], 198 - 100.5)
        self.assertAlmostEqual(s["stop"], 198 - 99.8)
        self.assertAlmostEqual(s["F"], 198 - 101.2)


class LadderFills(unittest.TestCase):
    def path(self, low=1983.0, high=2010.0):
        """Long from 10:00 at 2000: down 0.5 a minute to `low`, then up 0.5 a minute."""
        b, x, mm = {}, 2000.0, hm("10:00")
        pts = list(np.arange(2000.0, low - 0.25, -0.5)) + list(np.arange(low + 0.5, high, 0.5))
        for p in pts:
            o, c = x, p
            b[mm] = (o, max(o, c) + 0.05, min(o, c) - 0.05, c)
            x, mm = p, mm + 1
        b[hm("10:00")] = (2000.0, 2000.05, 1999.95, 2000.0)
        return make_day(b, date="2021-03-03")

    def test_B_exits_up_A_target_in_dollars(self):
        d = self.path()
        r = ld.simulate(d, d.at(hm("10:00")), 1, ld.B)
        self.assertEqual((r["adds"], r["why"]), (2, "target"))
        self.assertAlmostEqual(r["gross_usd"], 150 * 0.0033 * 2000, places=6)
        self.assertAlmostEqual(r["lots"], 10.5)

    def test_C_trail_never_fills_the_second_add(self):
        d = self.path(low=1900.0)
        r = ld.simulate(d, d.at(hm("10:00")), 1, ld.C_TRAIL)
        L1 = 2000 * (1 - 0.0033)
        self.assertEqual((r["adds"], r["why"]), (1, "stop"))
        self.assertAlmostEqual(r["exit"], L1 * (1 - 0.0033))

    def test_C_ladder_stop_beyond_the_six_lots(self):
        d = self.path(low=1900.0)
        r = ld.simulate(d, d.at(hm("10:00")), 1, ld.C_LADDER)
        L2 = 2000 * (1 - 0.0033) * (1 - 0.005)
        self.assertEqual((r["adds"], r["why"]), (2, "stop"))
        self.assertAlmostEqual(r["exit"], L2 * (1 - 0.0033))

    def test_A_is_a_bracket(self):
        d = self.path()
        r = ld.simulate(d, d.at(hm("10:00")), 1, ld.A)
        self.assertEqual((r["why"], r["adds"]), ("stop", 0))
        self.assertAlmostEqual(r["gross_usd"], -150 * 0.0033 * 2000, places=6)
        self.assertAlmostEqual(r["R"], (r["gross_usd"] - r["cost_usd"]) / r["unit"])
        self.assertAlmostEqual(r["cost_usd"], 150 * (0.25 + 0.07 + 0.10 * 2))

    def test_costs_count_every_ounce(self):
        d = self.path()
        r = ld.simulate(d, d.at(hm("10:00")), 1, ld.B)                             # target: limit exit
        self.assertAlmostEqual(r["cost_usd"], 1050 * (0.25 + 0.07) + 150 * 0.10)


class RealCandles(unittest.TestCase):
    """Real gold, 2019-2023: candles, clock and indicators only. No trades."""

    @classmethod
    def setUpClass(cls):
        cls.df = md.frame("XAUUSD")
        cls.m = md.Market("XAUUSD", cls.df)

    def test_in_sample_cannot_see_2024(self):
        self.assertLess(self.df.index.max(), pd.Timestamp("2024-01-01", tz="UTC"))

    def test_five_minute_candles_match_pandas(self):
        for i in RNG.choice(len(self.m.days), 25, replace=False):
            d = self.m.days[i]
            one = pd.DataFrame({"o": d.o, "h": d.h, "l": d.l, "c": d.c},
                               index=pd.to_datetime(d.t, utc=True).tz_convert("America/New_York"))
            q = one.resample("5min").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
            np.testing.assert_allclose(q["o"], d.o5)
            np.testing.assert_allclose(q["h"], d.h5)
            np.testing.assert_allclose(q["l"], d.l5)
            np.testing.assert_allclose(q["c"], d.c5)
            np.testing.assert_array_equal(q.index.hour * 60 + q.index.minute, d.m5)

    def test_new_york_clock_in_summer_and_winter(self):
        by = {d.date: d for d in self.m.days}
        for day, utc in (("2021-07-14", "13:30"), ("2021-01-13", "14:30"), ("2019-03-12", "13:30"),
                         ("2022-11-08", "14:30")):
            d = by[pd.Timestamp(day)]
            t = pd.Timestamp(d.t[d.at(570)], tz="UTC")
            self.assertEqual(t.strftime("%H:%M"), utc)

    def test_no_stock_market_holidays(self):
        for h in ("2019-07-04", "2020-11-26", "2022-06-20", "2023-12-25"):
            self.assertNotIn(pd.Timestamp(h), set(self.m.dates))

    def test_body20_is_the_20_candles_before(self):
        c5 = md.candles(self.df, 5)
        body = (c5["close"] - c5["open"]).abs()
        for i in RNG.choice(len(self.m.days), 10, replace=False):
            d = self.m.days[i]
            k = int(np.searchsorted(d.m5, 600))                                    # the 10:00 candle
            start = pd.Timestamp(d.t[d.i5[k]], tz="UTC")
            before = body[body.index < start].iloc[-20:]
            self.assertAlmostEqual(d.body20[k], before.mean())

    def test_atr_and_labels_ignore_the_future(self):
        """Cutting the data at 10:30 New York leaves that morning's ATRs and labels unchanged."""
        for day in ("2020-03-16", "2021-06-01", "2022-10-13", "2023-08-02"):
            cut_at = pd.Timestamp(day + " 10:30").tz_localize("America/New_York")
            short = md.Market("XAUUSD", self.df[self.df.index < cut_at])
            a = next(x for x in self.m.days if x.date == pd.Timestamp(day))
            b = next(x for x in short.days if x.date == pd.Timestamp(day))
            n5 = len(b.m5) - 1                                                     # last candle may be cut
            np.testing.assert_allclose(a.atr5[:n5], b.atr5[:n5])
            np.testing.assert_allclose(a.body20[:n5], b.body20[:n5])
            self.assertAlmostEqual(a.adx, b.adx)
            self.assertAlmostEqual(a.atr_pct, b.atr_pct)


class RandomWalkEntries(unittest.TestCase):
    """On random-walk gold: scrambling every minute after an entry changes nothing about it."""

    def test_entry_ignores_later_minutes(self):
        df = md.frame("XAUUSD")
        df = df[(df.index >= "2020-06-01") & (df.index < "2021-01-01")]
        fake = md.Market("XAUUSD", md.coin_flip(df, 3))
        checked = 0
        for cfg in (orr.BASE, orr.VARIANTS["1-minute turn"], orr.VARIANTS["limit order at the edge"]):
            for d in fake.days[30:90]:
                s, _ = orr.signal(d, cfg)
                if s is None:
                    continue
                # A limit fill may use its own candle (did it touch the edge?); a next-open entry
                # may use only that candle's open.
                d2 = make_scrambled(d, s["e"], keep_whole_candle=cfg.entry == "limit")
                s2, _ = orr.signal(d2, cfg)
                for key in ("side", "e", "entry", "stop", "F"):
                    self.assertEqual(s[key], s2[key])
                checked += 1
        self.assertGreater(checked, 30)


def make_scrambled(d, e, keep_whole_candle):
    """Copy of day d with random prices from 1-minute candle e on (keeping e's open), or
    from e + 1 on if keep_whole_candle."""
    o, h, l, c = d.o.copy(), d.h.copy(), d.l.copy(), d.c.copy()
    a = e + 1 if keep_whole_candle else e
    n = len(o) - a
    if n > 0:
        keep = o[e]
        lvl = c[a - 1] + np.cumsum(RNG.normal(0, 2, n))
        o[a:], c[a:] = lvl, lvl + RNG.normal(0, 1, n)
        o[e] = keep
        h[a:] = np.maximum(o[a:], c[a:]) + 0.5
        l[a:] = np.minimum(o[a:], c[a:]) - 0.5
    return md.Day(d.date, d.t, d.m, o, h, l, c, d.body20, d.atr5, d.atr1)


if __name__ == "__main__":
    unittest.main()
