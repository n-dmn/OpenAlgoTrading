import datetime as dt
import json
import tempfile
import unittest

from scanner.setups import Setup
from trader import llm, risk
from trader.openalgo import OpenAlgoError
from trader.runner import IST, Runner, history_row

NOON = dt.datetime(2026, 12, 28, 12, 0, tzinfo=IST)     # a Monday
SETUP = Setup("breakout", entry=100.0, stop=95.0, target=120.0, note="")


class Fake:
    def __init__(self):
        self.analyzer, self.price, self.orders = True, 100.2, []
        self.answer_mode, self.error = "analyze", None

    def is_analyzer(self):
        return self.analyzer

    def ltp(self, symbol, exchange="NSE"):
        return self.price

    def timings(self, date):
        return [{"exchange": "NSE"}]

    def market_order(self, strategy, symbol, action, quantity, product):
        self.orders.append((action, symbol, quantity))
        if self.error:
            raise self.error
        return {"status": "success", "orderid": str(len(self.orders)), "mode": self.answer_mode}

    def order_status(self, strategy, orderid):
        return {"order_status": "complete", "average_price": self.price}


class RunnerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.api = tmp.name, Fake()
        self.runner = self.make()

    def make(self, env=None):
        r = Runner(self.api, self.dir, env or {}, clock=lambda: NOON)
        r.log = lambda event, **fields: None
        r.signals = (NOON.date(), [("ABC", "IT", SETUP, 500, [])])
        return r

    def test_buys_once_within_the_order_limit_and_sells_at_target(self):
        self.runner.cycle()
        self.runner.cycle()
        self.assertEqual(self.api.orders, [("BUY", "ABC", 99)])
        self.api.price = 121.0
        self.runner.cycle()
        self.assertEqual(self.api.orders[-1], ("SELL", "ABC", 99))
        self.assertEqual(self.runner.state["positions"], {})
        self.runner.cycle()                       # not bought again the same day
        self.assertEqual(len(self.api.orders), 2)

    def test_no_order_in_live_mode(self):
        self.api.analyzer = False
        self.runner.cycle()
        self.assertEqual(self.api.orders, [])

    def test_kill_file_stops_orders(self):
        self.runner.kill("test")
        self.runner.cycle()
        self.assertEqual(self.api.orders, [])

    def test_an_answer_from_outside_the_sandbox_engages_the_kill_switch(self):
        self.api.answer_mode = None
        self.runner.cycle()
        self.assertTrue(self.runner.killed())

    def test_unknown_outcome_is_never_retried_even_after_restart(self):
        self.api.error = OpenAlgoError("timed out", sent_unknown=True)
        self.runner.cycle()
        self.assertTrue(self.runner.killed())
        (self.runner.dir / "KILL").unlink()
        self.api.error, self.api.price = None, 90.0
        self.make().cycle()
        self.assertEqual(len(self.api.orders), 1)

    def test_clear_refusal_holds_nothing(self):
        self.api.error = OpenAlgoError("insufficient funds")
        self.runner.cycle()
        self.assertEqual(self.runner.state["positions"], {})
        self.assertFalse(self.runner.killed())

    def test_model_failure_blocks_the_buy(self):
        self.runner = self.make({"LLM_PROVIDER": "anthropic"})   # no key set
        self.runner.cycle()
        self.assertEqual(self.api.orders, [])


class RiskTest(unittest.TestCase):
    def test_refusals(self):
        state = {"positions": {}, "traded_today": [], "entries_today": 0}
        limits = risk.Limits()

        def why(price=100.2, day_pnl=0, **changes):
            return risk.refuse_entry("ABC", price, SETUP, 10, {**state, **changes}, day_pnl, limits)

        self.assertIsNone(why())
        for refused in (why(price=99), why(price=102), why(day_pnl=-2000), why(entries_today=2),
                        why(positions={"A": 1, "B": 1, "C": 1})):
            self.assertIsNotNone(refused)


class ParseTest(unittest.TestCase):
    def test_verdict_needs_a_literal_true(self):
        self.assertTrue(llm.verdict('{"approve": true, "reason": "ok"}')[0])
        for text in ('{"approve": "true"}', "yes", "{}", ""):
            self.assertFalse(llm.verdict(text)[0])

    def test_history_row_takes_seconds_or_text(self):
        row = {"open": 1, "high": 2, "low": 1, "close": 2, "volume": 3}
        stamp = int(dt.datetime(2026, 12, 24, tzinfo=IST).timestamp())
        for value in (stamp, "2026-12-24 00:00:00+05:30"):
            self.assertEqual(history_row({**row, "timestamp": value})[0], "2026-12-24")


if __name__ == "__main__":
    unittest.main()
