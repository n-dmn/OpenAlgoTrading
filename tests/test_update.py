import datetime as dt
import unittest

from scanner.data import Candle
from scanner.update import IST, merge

OLD = [Candle("2026-12-22", 100, 102, 99, 100, 1000), Candle("2026-12-23", 100, 103, 99, 102, 1000)]
EVENING = dt.datetime(2026, 12, 24, 18, 0, tzinfo=IST)


def row(day, close, volume=1000):
    return [day, close, close + 1, close - 1, close, volume]


class UpdateTest(unittest.TestCase):
    def test_appends_new_day(self):
        out, ratio = merge(OLD, [row("2026-12-22", 100), row("2026-12-24", 105)], EVENING)
        self.assertEqual((out[-1].date, out[-1].close, len(out), ratio), ("2026-12-24", 105, 3, 1.0))

    def test_split_rescales_history(self):
        out, ratio = merge(OLD, [row("2026-12-22", 50), row("2026-12-24", 52)], EVENING)
        self.assertEqual((ratio, out[1].close, out[1].volume), (0.5, 51, 2000))

    def test_unfinished_candle_is_ignored(self):
        noon = EVENING.replace(hour=12)
        out, _ = merge(OLD, [row("2026-12-23", 102), row("2026-12-24", 105)], noon)
        self.assertEqual(out[-1].date, "2026-12-23")

    def test_bad_rows_are_refused(self):
        with self.assertRaises(ValueError):
            merge(OLD, [["2026-12-23", 100, 90, 99, 100, 1]], EVENING)
        with self.assertRaises(ValueError):
            merge(OLD, [row("2026-12-24", 105)], EVENING)


if __name__ == "__main__":
    unittest.main()
