"""Candle storage: one gzipped CSV holding every symbol."""
import csv
import gzip
from collections import defaultdict
from typing import NamedTuple

FIELDS = ["symbol", "date", "open", "high", "low", "close", "volume"]


class Candle(NamedTuple):
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float


def load_candles(path):
    out = defaultdict(list)
    with gzip.open(path, "rt", newline="") as f:
        for r in csv.DictReader(f):
            out[r["symbol"]].append(Candle(r["date"], *(float(r[k]) for k in FIELDS[2:])))
    for candles in out.values():
        candles.sort(key=lambda c: c.date)
    return dict(out)


def save_candles(path, by_symbol):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for symbol, candles in sorted(by_symbol.items()):
            for c in candles:
                w.writerow([symbol, *c])


def load_universe(path):
    with open(path, newline="") as f:
        return {r["symbol"]: r for r in csv.DictReader(f)}
