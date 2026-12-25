"""Refresh data/candles.csv.gz from Kite Connect (needs the paid data plan).

    set KITE_API_KEY and KITE_ACCESS_TOKEN, then: python -m scanner.fetch_kite
"""
import datetime as dt
import os
import time

from .data import Candle, load_universe, save_candles
from .setups import INDEX


def fetch(kite, symbols, days=730, pause=0.4):
    """pause keeps the calls under Kite's historical-data rate limit."""
    tokens = {i["tradingsymbol"]: i["instrument_token"] for i in kite.instruments("NSE")}
    end = dt.date.today()
    start = end - dt.timedelta(days=days)
    out = {}
    for symbol in [INDEX, *symbols]:
        if symbol not in tokens:
            print(f"skipped {symbol}: not in the NSE instrument list")
            continue
        rows = kite.historical_data(tokens[symbol], start, end, "day")
        out[symbol] = [Candle(r["date"].strftime("%Y-%m-%d"), r["open"], r["high"],
                              r["low"], r["close"], r["volume"]) for r in rows]
        time.sleep(pause)
    return out


if __name__ == "__main__":
    from kiteconnect import KiteConnect

    kite = KiteConnect(api_key=os.environ["KITE_API_KEY"])
    kite.set_access_token(os.environ["KITE_ACCESS_TOKEN"])
    save_candles("data/candles.csv.gz", fetch(kite, load_universe("data/universe.csv")))
