"""Download 1-minute BID candles from Dukascopy's free public chart feed.

Four markets, one file per phase, so the final-test years stay sealed:
  data/<market>_1m_in_sample.csv.gz       October 2018 to end of 2023 (2018 is warm-up only)
  data/<market>_1m_out_of_sample.csv.gz   2024 to November 2026

The out-of-sample file is refused unless --rules-locked is passed. Pass it only after
RULES.md is fingerprinted and the rules are locked.

Also writes data/spread_<market>_<phase>.json: the median bid-ask spread by year, from
hourly bid and ask closes at 10:00, 11:00 and 12:00 New York (the hours this method trades).

Usage:
  python3 src/download_data.py [XAUUSD NAS100 SPX EURUSD] [in_sample|out_of_sample] [--rules-locked]

Set PAT_HOME to keep data/, results/ and report/ somewhere other than this folder.
"""
import gzip
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.environ.get("PAT_HOME", os.path.join(HERE, ".."))
DATA = os.path.join(HOME, "data")
# Gold, then the three markets for the market-type check.
MARKETS = {"XAUUSD": "XAU/USD", "NAS100": "USATECH.IDX/USD", "SPX": "USA500.IDX/USD", "EURUSD": "EUR/USD"}
UTC = timezone.utc
PHASES = {"in_sample": (datetime(2018, 10, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)),
          "out_of_sample": (datetime(2024, 1, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC))}
URL = "https://freeserv.dukascopy.com/2.0/index.php"


def fetch(instrument, start_ms, interval="1MIN", side="B", limit=30000):
    """One page of candles starting at start_ms."""
    query = urllib.parse.urlencode({
        "path": "chart/json3", "splits": "true", "stocks": "true",
        "time_direction": "N", "jsonp": "cb", "last_update": start_ms,
        "offer_side": side, "instrument": instrument,
        "interval": interval, "limit": limit})
    headers = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip",
               "Referer": "https://freeserv.dukascopy.com/2.0/?path=chart/index"}
    for attempt in range(10):
        try:
            req = urllib.request.Request(f"{URL}?{query}", headers=headers)
            with urllib.request.urlopen(req, timeout=40) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
            text = raw.decode()
            return json.loads(text[text.index("(") + 1: text.rindex(")")])
        except Exception as e:                                # noqa: BLE001
            print(f"    retry {attempt + 1}: {e}", flush=True)
            time.sleep(2 + 3 * attempt)
    raise RuntimeError(f"gave up on {instrument} at {start_ms}")


def fetch_range(instrument, start, end, interval, side="B", log=False):
    cur, stop = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    rows, pages = [], 0
    while cur < stop:
        page = [p for p in fetch(instrument, cur, interval, side) if p[0] >= cur]
        if not page:
            break
        rows += [p for p in page if p[0] < stop]
        cur, pages = page[-1][0] + 1, pages + 1
        if log and pages % 50 == 0:
            print(f"    {pages} pages, up to {datetime.fromtimestamp(cur / 1000, UTC):%Y-%m-%d}", flush=True)
        time.sleep(0.15)                                      # be polite
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume"])
    df = df.drop_duplicates("t").sort_values("t")
    df["time"] = pd.to_datetime(df.pop("t"), unit="ms", utc=True)
    return df.set_index("time")


def spreads(name, start, end, bid_1m):
    """Median ask-minus-bid by year, at the 10:00, 11:00 and 12:00 New York hourly closes."""
    bid = bid_1m["close"].resample("1h").last().dropna()
    ask = fetch_range(MARKETS[name], start, end, "1HOUR", "A")["close"]
    s = (ask - bid).dropna()
    s = s[s > 0]
    ny = s.index.tz_convert("America/New_York")
    s = s[(ny.hour >= 9) & (ny.hour <= 11)]                  # candles starting 9, 10, 11 close at 10, 11, 12
    return {str(y): round(float(v), 6) for y, v in s.groupby(s.index.year).median().items()}


def main(names, phases):
    os.makedirs(DATA, exist_ok=True)
    for name in names:
        for phase in phases:
            start, end = PHASES[phase]
            out = os.path.join(DATA, f"{name}_1m_{phase}.csv.gz")
            if os.path.exists(out):
                print(f"{name} {phase}: already downloaded", flush=True)
                df = pd.read_csv(out, index_col="time", parse_dates=["time"])
            else:
                t0 = time.time()
                df = fetch_range(MARKETS[name], start, end, "1MIN", log=True)
                df.to_csv(out + ".part", compression={"method": "gzip", "mtime": 1})
                os.replace(out + ".part", out)
                print(f"{name} {phase}: {len(df):,} bars {df.index[0]} -> {df.index[-1]} "
                      f"{os.path.getsize(out) / 1e6:.1f} MB in {time.time() - t0:.0f}s", flush=True)
            path = os.path.join(DATA, f"spread_{name}_{phase}.json")
            if not os.path.exists(path):
                with open(path, "w") as f:
                    json.dump(spreads(name, start, end, df), f, indent=1)
            print("   median spread, NY morning:", open(path).read().replace("\n", ""), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    phases = [x for x in a if x in PHASES] or ["in_sample"]
    if "out_of_sample" in phases and "--rules-locked" not in a:
        sys.exit("Refusing to download 2024 onwards: the rules are not locked. "
                 "Pass --rules-locked only after locking them.")
    main([x for x in a if x in MARKETS] or list(MARKETS), phases)
