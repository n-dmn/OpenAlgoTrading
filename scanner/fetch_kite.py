"""Rebuild data/candles.csv.gz from Kite Connect (needs the paid data plan).

    python -m broker.kite login
    python -m scanner.fetch_kite
"""
import csv
import datetime as dt
import time

from broker.kite import KiteError, daily_candles

from .data import save_candles
from .update import CANDLES, INSTRUMENTS, parse


def fetch(tokens, days=730, pause=0.4, candles_for=daily_candles):
    """pause keeps the calls under Kite's historical-data rate limit."""
    end = dt.date.today()
    out = {}
    for symbol, token in tokens.items():
        rows = candles_for(token, end - dt.timedelta(days=days), end)
        if rows:
            out[symbol] = [parse(r) for r in rows]
        time.sleep(pause)
    return out


if __name__ == "__main__":
    with open(INSTRUMENTS, newline="") as f:
        tokens = {r["symbol"]: int(r["instrument_token"]) for r in csv.DictReader(f)}
    try:
        save_candles(CANDLES, fetch(tokens))
    except KiteError as e:
        raise SystemExit(str(e))
