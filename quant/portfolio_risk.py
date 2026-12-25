"""Are the open positions really separate bets?

`covariance` and `risk_contributions` follow quantdesk/portfolio.py and the
usual Euler decomposition; MIT License, Copyright (c) 2026 DipperPol, see
quant/LICENSE. The other functions are our own.

`returns` maps symbol -> per-period returns. Every list must cover the same
dates in the same order; align them by date before calling.
`weights` maps symbol -> position value (rupees or share of capital).
"""
import math
from itertools import combinations
from statistics import covariance as _cov


def covariance(returns):
    """Sample covariance as {(a, b): value}."""
    lengths = {len(r) for r in returns.values()}
    if len(lengths) != 1 or min(lengths) < 2:
        raise ValueError("need equal-length return lists with at least 2 values")
    if not all(math.isfinite(x) for r in returns.values() for x in r):
        raise ValueError("returns contain a missing or infinite value")
    return {(a, b): _cov(returns[a], returns[b]) for a in returns for b in returns}


def _variance(weights, cov):
    return sum(weights[a] * weights[b] * cov[a, b] for a in weights for b in weights)


def volatility(weights, returns, periods=250):
    """Annualised volatility of the positions, in the unit of `weights`."""
    cov = covariance({s: returns[s] for s in weights})
    return math.sqrt(max(_variance(weights, cov), 0.0) * periods)


def risk_contributions(weights, returns):
    """Each position's share of portfolio variance: w_i (S w)_i / w'Sw.

    Shares add to 1. A position that offsets the others has a negative share.
    """
    cov = covariance({s: returns[s] for s in weights})
    total = _variance(weights, cov)
    if total <= 0:
        raise ValueError("portfolio has no variance")
    return {a: weights[a] * sum(weights[b] * cov[a, b] for b in weights) / total
            for a in weights}


def correlated_pairs(returns, threshold=0.7):
    """(a, b, correlation) for pairs at or above `threshold`, highest first."""
    cov = covariance(returns)
    found = []
    for a, b in combinations(returns, 2):
        scale = math.sqrt(cov[a, a] * cov[b, b])
        if scale and cov[a, b] / scale >= threshold:
            found.append((a, b, cov[a, b] / scale))
    return sorted(found, key=lambda x: x[2], reverse=True)
