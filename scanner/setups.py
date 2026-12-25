"""Trend filter and the two setups: breakout and pullback."""
from dataclasses import dataclass

from .indicators import atr, sma

INDEX = "NIFTY 50"


@dataclass
class Setup:
    kind: str
    entry: float    # buy only if price trades through this
    stop: float
    target: float
    note: str

    @property
    def reward_risk(self):
        return (self.target - self.entry) / (self.entry - self.stop)

    @property
    def stop_pct(self):
        return (self.entry - self.stop) / self.entry


def in_uptrend(candles):
    closes = [c.close for c in candles]
    s50, s200 = sma(closes, 50), sma(closes, 200)
    s200_before = sma(closes, 200, len(closes) - 20)
    if None in (s50, s200, s200_before):
        return False
    return closes[-1] > s200 and s50 > s200 and s200 > s200_before


def breakout(candles, cfg):
    """Price sits just under a high that has held for at least two weeks.

    Target is a measured move: the depth of the base added to the pivot.
    """
    window = candles[-cfg.base_lookback:]
    pivot_i = max(range(len(window)), key=lambda i: window[i].high)
    pivot = window[pivot_i].high
    last, a = candles[-1].close, atr(candles)
    if len(window) - 1 - pivot_i < 10 or not pivot * (1 - cfg.breakout_near) <= last <= pivot:
        return None
    base_low = min(c.low for c in window[pivot_i:])
    entry = pivot * 1.002
    # Stop under the last 10 sessions, never closer than 1.5 ATR.
    stop = min(min(c.low for c in candles[-10:]) - 0.25 * a, entry - 1.5 * a)
    target = pivot + (pivot - base_low)
    return Setup("breakout", entry, stop, target,
                 f"{len(window) - 1 - pivot_i} sessions under {pivot:,.1f}")


def pullback(candles, cfg):
    """An uptrend that has come back to its 50-day average and may turn up.

    Target is the previous high, so no projection is involved.
    """
    closes = [c.close for c in candles]
    s50, a, last = sma(closes, 50), atr(candles), candles[-1]
    recent_low = min(c.low for c in candles[-10:])
    high = max(c.high for c in candles[-cfg.base_lookback:])
    if not (recent_low <= s50 + a and last.close >= s50 - 0.5 * a):
        return None
    if last.close > high * 0.95:
        return None
    entry = max(c.high for c in candles[-3:]) * 1.002
    stop = min(recent_low - 0.25 * a, entry - 1.5 * a)
    return Setup("pullback", entry, stop, high,
                 f"back near 50-day average {s50:,.1f}")


DETECTORS = (breakout, pullback)
