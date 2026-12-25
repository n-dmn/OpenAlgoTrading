"""How good a series of returns is, how bad it can get, and whether it is luck.

Adapted from quantdesk/risk.py in DipperPol/quant-formulas-trading,
MIT License, Copyright (c) 2026 DipperPol. See quant/LICENSE.

`returns` are simple per-period returns (0.01 is +1%), oldest first. Annual
figures use `periods` sessions a year; 250 is close to the NSE calendar.
Losses from VaR and CVaR are positive numbers; max_drawdown is negative.
"""
import math
from statistics import NormalDist, fmean, stdev

PERIODS = 250
EULER_GAMMA = 0.5772156649015329
_NORMAL = NormalDist()


def _clean(returns, at_least=2):
    r = [float(x) for x in returns]
    if len(r) < at_least:
        raise ValueError(f"need at least {at_least} returns")
    if not all(math.isfinite(x) for x in r):
        raise ValueError("returns contain a missing or infinite value")
    return r


def _ratio(gain, risk):
    """gain / risk, with no risk giving +-inf, or nan when there is no gain either."""
    if risk:
        return gain / risk
    return math.copysign(math.inf, gain) if gain else math.nan


def sharpe(returns, rf=0.0, periods=PERIODS):
    """Annualised Sharpe ratio (Sharpe 1994). `rf` is an annual rate."""
    excess = [x - rf / periods for x in _clean(returns)]
    return math.sqrt(periods) * _ratio(fmean(excess), stdev(excess))


def sortino(returns, target=0.0, periods=PERIODS):
    """Annualised Sortino ratio. `target` is a per-period return.

    Downside deviation averages the squared shortfalls over ALL periods.
    """
    excess = [x - target for x in _clean(returns)]
    downside = math.sqrt(fmean(min(x, 0.0) ** 2 for x in excess))
    return math.sqrt(periods) * _ratio(fmean(excess), downside)


def max_drawdown(returns):
    """Worst fall from a peak of the compounded equity curve, starting capital included."""
    equity = peak = 1.0
    worst = 0.0
    for x in _clean(returns, 1):
        equity *= 1 + x
        peak = max(peak, equity)
        worst = min(worst, equity / peak - 1)
    return worst


def cagr(returns, periods=PERIODS):
    """Compound annual growth rate. Unreliable on much less than a year of data."""
    r = _clean(returns, 1)
    return math.prod(1 + x for x in r) ** (periods / len(r)) - 1


def calmar(returns, periods=PERIODS):
    """CAGR / |max drawdown| over the whole series (Young's original uses 36 months)."""
    return _ratio(cagr(returns, periods), abs(max_drawdown(returns)))


def _quantile(ordered, q):
    """Linear interpolation between order statistics, as numpy does by default."""
    position = q * (len(ordered) - 1)
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (position - low) * (ordered[high] - ordered[low])


def _check_alpha(alpha):
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")


def var_historical(returns, alpha=0.05):
    """Loss that history exceeded in a share `alpha` of periods."""
    _check_alpha(alpha)
    return -_quantile(sorted(_clean(returns)), alpha)


def var_parametric(returns, alpha=0.05):
    """Value at risk if returns were normal. Understates fat tails."""
    _check_alpha(alpha)
    r = _clean(returns)
    return -(fmean(r) + stdev(r) * _NORMAL.inv_cdf(alpha))


def cvar(returns, alpha=0.05):
    """Expected shortfall: average loss over exactly the worst `alpha` share.

    When alpha * n is not whole, the boundary return counts in part
    (Acerbi and Tasche, 2002). This differs from the source library.
    """
    _check_alpha(alpha)
    ordered = sorted(_clean(returns))
    tail = alpha * len(ordered)
    whole = math.floor(tail)
    return -(sum(ordered[:whole]) + (tail - whole) * ordered[whole]) / tail


def psr_from_stats(sr, n, skewness, kurt, sr_benchmark=0.0):
    """Probabilistic Sharpe ratio (Bailey and Lopez de Prado, 2012).

    `sr` and `sr_benchmark` are per period, NOT annualised. `kurt` is 3 for a
    normal distribution. Returns the probability the true Sharpe beats the benchmark.
    """
    spread = 1 - skewness * sr + (kurt - 1) / 4 * sr ** 2
    if n < 2 or spread <= 0:
        raise ValueError("too few or too extreme returns for this estimate")
    return _NORMAL.cdf((sr - sr_benchmark) * math.sqrt(n - 1) / math.sqrt(spread))


def probabilistic_sharpe(returns, sr_benchmark=0.0):
    """psr_from_stats measured from the returns. Benchmark is per period."""
    r = _clean(returns)
    mean, sd = fmean(r), stdev(r)
    m2, m3, m4 = (fmean((x - mean) ** k for x in r) for k in (2, 3, 4))
    if not sd:
        raise ValueError("returns do not vary")
    return psr_from_stats(mean / sd, len(r), m3 / m2 ** 1.5, m4 / m2 ** 2, sr_benchmark)


def expected_max_sharpe(n_trials, sr_variance):
    """Best Sharpe expected from `n_trials` independent strategies that have no edge.

    `sr_variance` is the variance of the trials' per-period Sharpe ratios.
    """
    if n_trials < 1 or sr_variance < 0:
        raise ValueError("need n_trials >= 1 and sr_variance >= 0")
    if n_trials == 1:
        return 0.0
    return math.sqrt(sr_variance) * (
        (1 - EULER_GAMMA) * _NORMAL.inv_cdf(1 - 1 / n_trials)
        + EULER_GAMMA * _NORMAL.inv_cdf(1 - 1 / (n_trials * math.e)))


def deflated_sharpe(returns, n_trials, sr_variance):
    """Deflated Sharpe ratio (Bailey and Lopez de Prado, 2014).

    Use it on the strategy kept after trying `n_trials` variations. Below 0.95,
    treat the result as not distinguishable from luck.
    """
    return probabilistic_sharpe(returns, expected_max_sharpe(n_trials, sr_variance))
