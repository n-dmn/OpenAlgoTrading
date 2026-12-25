"""Add new daily candles fetched through the Kite connector.

    python -m scanner.update plan              what to fetch, as JSON
    python -m scanner.update apply ROWS.json   merge {symbol: [[date, o, h, l, c, v], ...]}
"""
import csv
import datetime as dt
import json
import sys

from .data import Candle, load_candles, save_candles
from .setups import INDEX

CANDLES = "data/candles.csv.gz"
INSTRUMENTS = "data/instruments.csv"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
OVERLAP_DAYS = 7
CLOSED_AT = dt.time(15, 45)


def plan(candles, tokens):
    newest = max(c[-1].date for c in candles.values())
    start = dt.date.fromisoformat(newest) - dt.timedelta(OVERLAP_DAYS)
    return {"from_date": str(start),
            "symbols": {s: tokens[s] for s in sorted(candles) if s in tokens}}


def parse(row):
    day = str(row[0])[:10]
    dt.date.fromisoformat(day)
    o, h, low, c, v = (float(x) for x in row[1:6])
    if not (0 < low <= min(o, c) and max(o, c) <= h and v >= 0):
        raise ValueError(f"prices do not fit together on {day}")
    return Candle(day, o, h, low, c, v)


def merge(old, rows, now):
    """Return (candles, price ratio). The ratio is not 1 after a split or bonus."""
    new = {c.date: c for c in map(parse, rows)}
    if now.time() < CLOSED_AT:
        new.pop(str(now.date()), None)          # today's candle is not final yet
    have = {c.date: c for c in old}
    shared = sorted(set(new) & set(have))
    if not shared:
        raise ValueError("no day in common with the stored history")
    ratio = new[shared[0]].close / have[shared[0]].close
    if abs(ratio - 1) <= 0.005:
        ratio = 1.0
    else:
        old = [Candle(c.date, c.open * ratio, c.high * ratio, c.low * ratio,
                      c.close * ratio, c.volume / ratio) for c in old]
    merged = {c.date: c for c in old}
    merged.update(new)
    return [merged[d] for d in sorted(merged)], ratio


def apply(candles, rows, now):
    """Merge rows into candles in place and return a list of problems."""
    notes = []
    for symbol in sorted(candles):
        if symbol not in rows:
            notes.append(f"{symbol}: nothing fetched")
            continue
        try:
            candles[symbol], ratio = merge(candles[symbol], rows[symbol], now)
        except (ValueError, TypeError, IndexError) as e:
            notes.append(f"{symbol}: skipped, {e}")
            continue
        if ratio != 1.0:
            notes.append(f"{symbol}: history rescaled by {ratio:.4f}, check for a split or bonus")
    return notes


def main(argv):
    candles = load_candles(CANDLES)
    if argv[:1] == ["plan"]:
        with open(INSTRUMENTS, newline="") as f:
            tokens = {r["symbol"]: int(r["instrument_token"]) for r in csv.DictReader(f)}
        print(json.dumps(plan(candles, tokens)))
    elif len(argv) == 2 and argv[0] == "apply":
        with open(argv[1], encoding="utf-8-sig") as f:
            rows = json.load(f)
        for note in apply(candles, rows, dt.datetime.now(IST)):
            print(note)
        save_candles(CANDLES, candles)
        print(f"latest session: {candles[INDEX][-1].date}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
