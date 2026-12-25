"""Filter, find setups, score and size them."""
from dataclasses import dataclass

from .indicators import atr, change, sma
from .setups import DETECTORS, INDEX, Setup, in_uptrend

SIX_MONTHS = 126


@dataclass
class Pick:
    symbol: str
    sector: str
    close: float
    date: str
    setup: Setup
    relative_strength: float   # 6-month return minus the index's
    contraction: float         # 10-day range over 50-day range, lower is tighter
    dry_up: float              # 10-day volume over 50-day volume
    turnover_cr: float
    score: float = 0.0
    quantity: int = 0


def market_regime(index):
    closes = [c.close for c in index]
    s50, s200, last = sma(closes, 50), sma(closes, 200), closes[-1]
    if last > s50 > s200:
        return "uptrend", last, s50, s200
    if last < s200:
        return "downtrend", last, s50, s200
    return "mixed", last, s50, s200


def position_size(setup, cfg):
    by_risk = cfg.capital * cfg.risk_per_trade / (setup.entry - setup.stop)
    by_cost = cfg.capital * cfg.max_position / setup.entry
    return int(min(by_risk, by_cost))


def score(p):
    """0-100: relative strength 40, reward:risk 30, tightness 15, volume 15."""
    rs = min(max(p.relative_strength / 0.40, 0), 1)
    rr = min(p.setup.reward_risk, 5) / 5
    tight = min(max(1.5 - p.contraction, 0), 1)
    dry = min(max(1.5 - p.dry_up, 0), 1)
    return round(40 * rs + 30 * rr + 15 * tight + 15 * dry, 1)


@dataclass
class Result:
    picks: list      # setups that pass every rule, best first
    near: list       # (symbol, setup): reward:risk between near_reward_risk and the minimum
    waiting: list    # (symbol, strength, close, 50-day average, base high): strong, no setup
    rejected: dict   # symbol -> reason


def scan(candles, universe, cfg):
    index = candles[INDEX]
    as_of = index[-1].date
    index_change = change([c.close for c in index], SIX_MONTHS)
    picks, rejected, near, waiting = [], {}, [], []
    for symbol, info in universe.items():
        c = candles.get(symbol)
        if not c or len(c) < cfg.min_history:
            rejected[symbol] = "not enough price history"
            continue
        if c[-1].date != as_of:
            rejected[symbol] = f"stale data, last candle {c[-1].date}"
            continue
        if float(info.get("promoter_pledge") or 0) > cfg.max_pledge:
            rejected[symbol] = "promoter pledge above limit"
            continue
        turnover = sum(x.close * x.volume for x in c[-20:]) / 20 / 1e7
        if turnover < cfg.min_turnover_cr:
            rejected[symbol] = "traded value too low"
            continue
        if not in_uptrend(c):
            rejected[symbol] = "not in an uptrend"
            continue
        strength = change([x.close for x in c], SIX_MONTHS) - index_change
        if strength <= 0:
            rejected[symbol] = "weaker than the index"
            continue
        found = [s for s in (d(c, cfg) for d in DETECTORS) if s]
        if not found:
            rejected[symbol] = "no setup today"
            closes = [x.close for x in c]
            waiting.append((symbol, strength, closes[-1], sma(closes, 50),
                            max(x.high for x in c[-cfg.base_lookback:])))
            continue
        usable = [s for s in found
                  if s.reward_risk >= cfg.min_reward_risk and s.stop_pct <= cfg.max_stop_pct]
        if not usable:
            best = max(found, key=lambda s: s.reward_risk)
            if best.reward_risk >= cfg.near_reward_risk and best.stop_pct <= cfg.max_stop_pct:
                near.append((symbol, best))
            rejected[symbol] = (f"{best.kind}: reward:risk {best.reward_risk:.1f}, "
                                f"stop {best.stop_pct:.1%}")
            continue
        setup = max(usable, key=lambda s: s.reward_risk)
        ten, fifty = c[-10:], c[-50:]
        span = lambda xs: max(x.high for x in xs) - min(x.low for x in xs)
        p = Pick(
            symbol, info.get("sector", ""), c[-1].close, as_of, setup, strength,
            contraction=span(ten) / span(fifty),
            dry_up=(sum(x.volume for x in ten) / 10) / (sum(x.volume for x in fifty) / 50),
            turnover_cr=turnover,
        )
        p.score, p.quantity = score(p), position_size(setup, cfg)
        picks.append(p)
    picks.sort(key=lambda p: p.score, reverse=True)
    near.sort(key=lambda x: x[1].reward_risk, reverse=True)
    waiting.sort(key=lambda x: x[1], reverse=True)
    return Result(picks, near, waiting, rejected)
