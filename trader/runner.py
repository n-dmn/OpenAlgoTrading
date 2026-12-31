"""Paper-trade the scanner's setups through OpenAlgo's Analyzer mode.

    python -m trader.runner          run until stopped
    python -m trader.runner once     one cycle, then exit

This program has no live mode. It sends an order only when OpenAlgo reports Analyzer mode,
and it stops itself if an order answer does not say it stayed in the sandbox.
A file named KILL in the state folder stops every order, buys and sells.
"""
import dataclasses
import datetime as dt
import json
import os
import pathlib
import sys
import time

from notify.__main__ import read_env, send
from scanner.config import Config
from scanner.data import load_candles, load_universe, save_candles
from scanner.scan import scan
from scanner.setups import INDEX, Setup
from scanner.update import OVERLAP_DAYS, merge

from . import llm, risk
from .openalgo import OpenAlgo, OpenAlgoError

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ROOT = pathlib.Path(__file__).resolve().parent.parent
STRATEGY = "swing-scanner"
PRODUCT = "CNC"
OPEN_AT, CLOSE_AT = dt.time(9, 20), dt.time(15, 20)
MAX_CANDLE_AGE_DAYS = 5   # covers a long weekend; older signals are not traded


def now_ist():
    return dt.datetime.now(IST)


class Runner:
    def __init__(self, client, state_dir, env, limits=risk.Limits(), clock=now_ist, notify=None):
        self.api, self.env, self.limits, self.clock = client, env, limits, clock
        self.dir = pathlib.Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.notify = notify or (lambda text: None)
        self.state_file = self.dir / "state.json"
        self.signals = None        # (date, [(symbol, sector, Setup, planned quantity, candles)])
        self.last_said = None
        self.state = {"positions": {}, "date": "", "entries_today": 0,
                      "traded_today": [], "realised_today": 0.0, "vetoed": []}
        if self.state_file.exists():
            self.state.update(json.loads(self.state_file.read_text()))

    # --- records ---

    def log(self, event, **fields):
        row = {"time": self.clock().isoformat(timespec="seconds"), "event": event, **fields}
        with open(self.dir / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)

    def say(self, event, **fields):
        """Log a condition once, not on every cycle."""
        if self.last_said != (event, fields):
            self.last_said = (event, fields)
            self.log(event, **fields)

    def tell(self, text):
        try:
            self.notify(f"[paper] {text}")
        except (Exception, SystemExit) as e:   # notify exits on failure; keep trading
            self.log("notify_failed", error=type(e).__name__)

    def save(self):
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1))
        tmp.replace(self.state_file)

    # --- safety ---

    def killed(self):
        return (self.dir / "KILL").exists()

    def kill(self, why):
        (self.dir / "KILL").write_text(why + "\n")
        self.log("kill_switch", reason=why)
        self.tell(f"Kill switch engaged: {why}")

    def may_order(self):
        """Read fresh before every order."""
        if self.killed():
            self.say("blocked", reason="kill switch")
            return False
        if not self.api.is_analyzer():
            self.say("blocked", reason="OpenAlgo is not in Analyzer mode")
            return False
        return True

    def send_order(self, symbol, action, qty):
        """The order id, or None. Never retries."""
        self.log("order_sending", symbol=symbol, action=action, quantity=qty)
        try:
            answer = self.api.market_order(STRATEGY, symbol, action, qty, PRODUCT)
        except OpenAlgoError as e:
            self.log("order_failed", symbol=symbol, error=str(e), outcome_unknown=e.sent_unknown)
            if e.sent_unknown:
                self.kill(f"{action} {symbol} may or may not have been placed; check the order book")
            return None
        if answer.get("mode") != "analyze":
            self.kill(f"{action} {symbol} was not answered by the sandbox; check Zerodha now")
            return None
        return answer["orderid"]

    def fill(self, orderid):
        """(state, average price). State is "complete", "dead" (will never fill) or "waiting"."""
        try:
            data = self.api.order_status(STRATEGY, orderid)
        except OpenAlgoError as e:
            self.log("status_failed", orderid=orderid, error=str(e))
            return "waiting", None
        status = str(data.get("order_status", "")).lower()
        if status in ("rejected", "cancelled"):
            return "dead", None
        price = float(data.get("average_price") or 0)
        return ("complete", price) if status == "complete" and price else ("waiting", None)

    # --- data and signals ---

    def refresh_candles(self, today):
        stored = self.dir / "candles.csv.gz"
        candles = load_candles(stored if stored.exists() else ROOT / "data" / "candles.csv.gz")
        start = dt.date.fromisoformat(max(c[-1].date for c in candles.values())) - dt.timedelta(OVERLAP_DAYS)
        for symbol in sorted(candles):
            name, exchange = ("NIFTY", "NSE_INDEX") if symbol == INDEX else (symbol, "NSE")
            try:
                rows = [history_row(r) for r in self.api.daily_history(name, exchange, start, today)]
                candles[symbol], ratio = merge(candles[symbol], rows, self.clock())
                if ratio != 1.0:
                    self.log("history_rescaled", symbol=symbol, ratio=round(ratio, 4))
            except (OpenAlgoError, ValueError, KeyError, TypeError) as e:
                self.log("history_failed", symbol=symbol, error=str(e))
            time.sleep(float(self.env.get("HISTORY_PAUSE", "0.4")))
        save_candles(stored, candles)
        return candles

    def load_signals(self, today):
        if self.signals and self.signals[0] == today:
            return self.signals[1]
        candles = self.refresh_candles(today)
        last = dt.date.fromisoformat(candles[INDEX][-1].date)
        found = []
        if last >= today or (today - last).days > MAX_CANDLE_AGE_DAYS:
            self.say("stale_data", latest=str(last))
            return []          # not cached, so the next cycle tries again
        else:
            universe = load_universe(ROOT / "data" / "universe.csv")
            result = scan(candles, universe, Config(capital=self.limits.capital))
            found = [(p.symbol, p.sector, p.setup, p.quantity, candles[p.symbol]) for p in result.picks]
        self.signals = (today, found)
        self.log("signals", session=str(last), symbols=[f[0] for f in found])
        return found

    # --- trading ---

    def roll_day(self, today):
        if self.state["date"] != str(today):
            self.state.update(date=str(today), entries_today=0, traded_today=[],
                              realised_today=0.0, vetoed=[])
            self.save()

    def day_pnl(self, prices):
        """Closed trades today plus the open result of what is held, measured from the fill."""
        held = sum((prices[s] - p["price"]) * p["quantity"]
                   for s, p in self.state["positions"].items() if s in prices and p["price"])
        return self.state["realised_today"] + held

    def exits(self):
        prices = {}
        for symbol, pos in list(self.state["positions"].items()):
            if pos["status"] in ("sending", "selling"):
                # An order whose outcome nobody knows. Only a person can settle it.
                self.say("unresolved", symbol=symbol, status=pos["status"])
                continue
            if pos["status"] == "pending":
                status, price = self.fill(pos["orderid"])
                if status == "dead":
                    del self.state["positions"][symbol]
                    self.save()
                    self.log("buy_not_filled", symbol=symbol)
                if status != "complete":
                    continue
                pos.update(status="open", price=price)
                self.save()
                self.log("filled", symbol=symbol, price=price)
            try:
                prices[symbol] = ltp = self.api.ltp(symbol)
            except OpenAlgoError as e:
                self.log("quote_failed", symbol=symbol, error=str(e))
                continue
            if pos["status"] == "closing":
                self.settle(symbol)
                continue
            reason = "stop" if ltp <= pos["stop"] else "target" if ltp >= pos["target"] else None
            if not reason or not self.may_order():
                continue
            pos["status"] = "selling"
            self.save()
            orderid = self.send_order(symbol, "SELL", pos["quantity"])
            if orderid:
                pos.update(status="closing", exit_orderid=orderid, exit_reason=reason)
                self.save()
                self.settle(symbol)
            elif not self.killed():            # a clear refusal: still held
                pos["status"] = "open"
                self.save()
        return prices

    def settle(self, symbol):
        pos = self.state["positions"][symbol]
        status, price = self.fill(pos["exit_orderid"])
        if status == "dead":
            pos["status"] = "open"
            self.save()
        if status != "complete":
            return
        pnl = (price - pos["price"]) * pos["quantity"]
        self.state["realised_today"] += pnl
        del self.state["positions"][symbol]
        self.save()
        self.log("closed", symbol=symbol, price=price, reason=pos["exit_reason"], pnl=round(pnl, 2))
        self.tell(f"Sold {pos['quantity']} {symbol} at {price} ({pos['exit_reason']}), P&L {pnl:.0f}")

    def entries(self, signals, prices):
        for symbol, sector, setup, planned, candles in signals:
            if symbol in self.state["vetoed"]:
                continue
            try:
                price = self.api.ltp(symbol)
            except OpenAlgoError as e:
                self.log("quote_failed", symbol=symbol, error=str(e))
                continue
            qty = risk.quantity(planned, price, self.limits)
            if risk.refuse_entry(symbol, price, setup, qty, self.state,
                                 self.day_pnl(prices), self.limits):
                continue
            approve, why = llm.review(self.env, llm.prompt(symbol, sector, setup, price, candles))
            self.log("review", symbol=symbol, approve=approve, reason=why)
            if not approve:
                self.state["vetoed"].append(symbol)
                self.save()
                continue
            if not self.may_order():
                return
            # Written before sending, so a crash cannot lead to a second buy.
            self.state["positions"][symbol] = {
                "status": "sending", "quantity": qty, "price": None,
                "stop": setup.stop, "target": setup.target}
            self.state["traded_today"].append(symbol)
            self.state["entries_today"] += 1
            self.save()
            orderid = self.send_order(symbol, "BUY", qty)
            if not orderid:
                if not self.killed():          # a clear refusal: nothing is held
                    del self.state["positions"][symbol]
                    self.save()
                continue
            fill = self.fill(orderid)[1]
            self.state["positions"][symbol].update(
                status="open" if fill else "pending", orderid=orderid, price=fill)
            self.save()
            self.tell(f"Bought {qty} {symbol} near {price}. Stop {setup.stop:.1f}, "
                      f"target {setup.target:.1f}. {why}")

    def market_open(self, now):
        if now.weekday() > 4 or not OPEN_AT <= now.time() <= CLOSE_AT:
            return False
        return any(t["exchange"] == "NSE" for t in self.api.timings(now.date()))

    def cycle(self):
        now = self.clock()
        self.roll_day(now.date())
        if self.killed():
            self.say("blocked", reason="kill switch")
            return
        if not self.market_open(now):
            self.say("market_closed", date=str(now.date()))
            return
        if not self.may_order():
            return
        prices = self.exits()
        self.entries(self.load_signals(now.date()), prices)


def history_row(r):
    """[date, open, high, low, close, volume] from an OpenAlgo history row."""
    stamp = r["timestamp"]
    if isinstance(stamp, (int, float)):
        stamp = dt.datetime.fromtimestamp(stamp, IST).isoformat()
    return [str(stamp)[:10], r["open"], r["high"], r["low"], r["close"], r["volume"]]


def limits_from(env):
    """Limits can be set in .env as TRADER_<NAME>."""
    values = {}
    for f in dataclasses.fields(risk.Limits):
        raw = env.get(f"TRADER_{f.name.upper()}")
        if raw:
            values[f.name] = type(f.default)(raw)
    return risk.Limits(**values)


def main(argv):
    if argv not in ([], ["once"]):
        raise SystemExit(__doc__)
    env = {**read_env(), **os.environ}
    if not env.get("OPENALGO_API_KEY"):
        raise SystemExit("Put OPENALGO_API_KEY in .env (OpenAlgo web page, API Key).")
    client = OpenAlgo(env.get("OPENALGO_URL", "http://127.0.0.1:5000"), env["OPENALGO_API_KEY"])
    notify = send if env.get("TELEGRAM_BOT_TOKEN") else None
    runner = Runner(client, env.get("TRADER_STATE", ROOT / "state"), env,
                    limits_from(env), notify=notify)
    runner.log("started", limits=dataclasses.asdict(runner.limits),
               llm=env.get("LLM_PROVIDER", "none"))
    while True:
        try:
            runner.cycle()
        except OpenAlgoError as e:
            runner.say("openalgo_error", error=str(e))
        if argv:
            return
        time.sleep(int(env.get("TRADER_INTERVAL", "60")))


if __name__ == "__main__":
    main(sys.argv[1:])
