import datetime as dt
import unittest

from scanner.config import Config
from scanner.data import Candle
from scanner.indicators import atr, change, sma
from scanner.scan import position_size, scan
from scanner.setups import Setup, breakout, in_uptrend

CFG = Config()


def series(closes, volume=1_000_000):
    day = dt.date(2025, 1, 1)
    return [Candle(str(day + dt.timedelta(i)), c, c * 1.01, c * 0.99, c, volume)
            for i, c in enumerate(closes)]


def base_under_high():
    """Long rise, a peak, a dip, then a quiet return to just under the peak."""
    rise = [100 + i for i in range(220)]
    dip = [319 - 3 * i for i in range(1, 11)]
    recover = [289 + 2.6 * i for i in range(1, 11)]
    return series(rise + dip + recover)


class ScannerTest(unittest.TestCase):
    def test_indicators(self):
        self.assertEqual(sma([1, 2, 3, 4], 2), 3.5)
        self.assertIsNone(sma([1], 2))
        self.assertAlmostEqual(change([100, 110], 1), 0.10)
        self.assertAlmostEqual(atr(series([100] * 20)), 2.0)

    def test_uptrend(self):
        self.assertTrue(in_uptrend(series([100 + i for i in range(230)])))
        self.assertFalse(in_uptrend(series([400 - i for i in range(230)])))

    def test_breakout_levels_are_ordered(self):
        s = breakout(base_under_high(), CFG)
        self.assertIsNotNone(s)
        self.assertLess(s.stop, s.entry)
        self.assertLess(s.entry, s.target)

    def test_size_respects_risk_and_cost(self):
        wide = Setup("x", entry=100, stop=50, target=300, note="")
        tight = Setup("x", entry=100, stop=99.5, target=110, note="")
        self.assertEqual(position_size(wide, CFG), 200)    # risk limit
        self.assertEqual(position_size(tight, CFG), 1000)  # cost limit

    def test_stale_and_pledged_stocks_are_rejected(self):
        index = series([100] * 240)
        candles = {"NIFTY 50": index, "OLD": index[:-1], "PLEDGED": index}
        universe = {"OLD": {}, "PLEDGED": {"promoter_pledge": "50"}}
        result = scan(candles, universe, CFG)
        self.assertEqual(result.picks, [])
        self.assertIn("stale", result.rejected["OLD"])
        self.assertIn("pledge", result.rejected["PLEDGED"])


if __name__ == "__main__":
    unittest.main()
