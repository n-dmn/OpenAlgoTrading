"""Each formula against a hand calculation, a published figure or a simulation."""
import math
import random
import unittest
from statistics import NormalDist, fmean

from quant import metrics as m
from quant import portfolio_risk as pr


class Performance(unittest.TestCase):
    def test_sharpe_by_hand(self):
        # mean 0.02, sample sd 0.01
        self.assertAlmostEqual(m.sharpe([0.01, 0.02, 0.03], periods=1), 2.0)
        self.assertAlmostEqual(m.sharpe([0.01, 0.02, 0.03], periods=4), 4.0)
        self.assertAlmostEqual(m.sharpe([0.01, 0.02, 0.03], rf=0.01, periods=1), 1.0)

    def test_sortino_by_hand(self):
        # mean 0.01; shortfalls (0, -0.01, 0) over all 3 periods
        self.assertAlmostEqual(m.sortino([0.03, -0.01, 0.01], periods=1),
                               0.01 / math.sqrt(0.0001 / 3))

    def test_no_risk(self):
        self.assertEqual(m.sortino([0.01, 0.02]), math.inf)
        self.assertEqual(m.sharpe([0.01, 0.01]), math.inf)
        self.assertTrue(math.isnan(m.sharpe([0.0, 0.0])))
        self.assertEqual(m.calmar([0.01, 0.02]), math.inf)

    def test_drawdown_cagr_calmar(self):
        r = [0.10, -0.50, 0.20]
        self.assertAlmostEqual(m.max_drawdown(r), -0.5)
        self.assertAlmostEqual(m.max_drawdown([-0.1, 0.05]), -0.1)  # from starting capital
        self.assertAlmostEqual(m.cagr(r, periods=3), 1.1 * 0.5 * 1.2 - 1)
        self.assertAlmostEqual(m.calmar(r, periods=3), -0.34 / 0.5)

    def test_bad_input_is_refused(self):
        for bad in ([], [0.01], [0.01, float("nan")]):
            with self.assertRaises(ValueError):
                m.sharpe(bad)


class Tail(unittest.TestCase):
    # -10% to +9% in 1% steps: 20 returns
    r = [i / 100 for i in range(-10, 10)]

    def test_historical(self):
        self.assertAlmostEqual(m.var_historical(self.r, 0.10), -(-0.09 + 0.9 * 0.01))
        self.assertAlmostEqual(m.cvar(self.r, 0.10), 0.095)           # two worst
        self.assertAlmostEqual(m.cvar(self.r, 0.125), (0.10 + 0.09 + 0.5 * 0.08) / 2.5)

    def test_shortfall_is_at_least_var(self):
        rng = random.Random(1)
        for n in (2, 7, 33, 250):
            r = [rng.gauss(0, 0.02) for _ in range(n)]
            for alpha in (0.01, 0.05, 0.3):
                self.assertGreaterEqual(m.cvar(r, alpha) + 1e-12, m.var_historical(r, alpha))

    def test_parametric(self):
        r = [-0.01, 0.01]  # mean 0, sample sd 0.01 * sqrt(2)
        self.assertAlmostEqual(m.var_parametric(r, 0.05), 1.6448536 * 0.01 * math.sqrt(2))


class Luck(unittest.TestCase):
    """Numerical example in Bailey and Lopez de Prado, The Deflated Sharpe Ratio (2014)."""
    sr, n, var = 2.5 / math.sqrt(250), 1250, 0.5 / 250

    def dsr(self, trials, skewness=-3, kurt=10):
        return m.psr_from_stats(self.sr, self.n, skewness, kurt,
                                m.expected_max_sharpe(trials, self.var))

    def test_published_figures(self):
        self.assertAlmostEqual(m.expected_max_sharpe(100, self.var), 0.1132, places=4)
        self.assertAlmostEqual(self.dsr(100), 0.9004, places=4)
        self.assertAlmostEqual(self.dsr(46), 0.9505, places=4)
        self.assertAlmostEqual(self.dsr(88, 0, 3), 0.9505, places=4)

    def test_expected_max_against_simulation(self):
        rng = random.Random(2)
        best = fmean(max(rng.gauss(0, 1) for _ in range(100)) for _ in range(4000))
        self.assertAlmostEqual(m.expected_max_sharpe(100, 1.0), best, delta=0.05)

    def test_moments_from_returns(self):
        r = [-0.01, 0.01, -0.01, 0.01, 0.03]
        mean = 0.006
        d = [x - mean for x in r]
        m2, m3, m4 = (fmean(x ** k for x in d) for k in (2, 3, 4))
        sr = mean / math.sqrt(sum(x * x for x in d) / 4)
        z = sr * 2 / math.sqrt(1 - m3 / m2 ** 1.5 * sr + (m4 / m2 ** 2 - 1) / 4 * sr ** 2)
        self.assertAlmostEqual(m.probabilistic_sharpe(r), NormalDist().cdf(z))
        self.assertAlmostEqual(m.deflated_sharpe(r, 1, 0.01), m.probabilistic_sharpe(r))
        self.assertLess(m.deflated_sharpe(r, 50, 0.01), m.probabilistic_sharpe(r))


class Portfolio(unittest.TestCase):
    a = [0.01, -0.01, 0.01, -0.01]
    b = [0.02, 0.02, -0.02, -0.02]     # uncorrelated with a, twice as volatile

    def test_contributions_by_hand(self):
        got = pr.risk_contributions({"A": 1, "B": 1}, {"A": self.a, "B": self.b})
        self.assertAlmostEqual(got["A"], 0.2)
        self.assertAlmostEqual(got["B"], 0.8)

    def test_contributions_match_derivative(self):
        rng = random.Random(3)
        market = [rng.gauss(0, 0.01) for _ in range(120)]
        rets = {s: [k * x + rng.gauss(0, 0.01) for x in market]
                for s, k in (("A", 1.0), ("B", 1.5), ("C", -0.5))}
        w = {"A": 50000.0, "B": 30000.0, "C": 20000.0}
        got = pr.risk_contributions(w, rets)
        self.assertAlmostEqual(sum(got.values()), 1.0)
        vol, h = pr.volatility(w, rets), 1.0
        for s in w:
            bumped = pr.volatility({**w, s: w[s] + h}, rets)
            self.assertAlmostEqual(got[s], w[s] * (bumped - vol) / h / vol, places=4)

    def test_volatility_by_hand(self):
        # sample variance of a is 0.0004 / 3
        self.assertAlmostEqual(pr.volatility({"A": 1}, {"A": self.a}, periods=3), 0.02)

    def test_correlated_pairs(self):
        rets = {"A": self.a, "B": self.b, "C": [2 * x for x in self.a]}
        (first, second, rho), = pr.correlated_pairs(rets)
        self.assertEqual((first, second), ("A", "C"))
        self.assertAlmostEqual(rho, 1.0)

    def test_misaligned_series_are_refused(self):
        with self.assertRaises(ValueError):
            pr.covariance({"A": self.a, "B": self.b[:-1]})


if __name__ == "__main__":
    unittest.main()
