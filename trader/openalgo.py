"""Small OpenAlgo API client. It cannot switch Analyzer mode: there is no such call here."""
import json
import urllib.error
import urllib.request


class OpenAlgoError(Exception):
    def __init__(self, message, sent_unknown=False):
        super().__init__(message)
        # True when an order may have reached OpenAlgo although no answer came back.
        self.sent_unknown = sent_unknown


class OpenAlgo:
    def __init__(self, base_url, api_key, timeout=20):
        self.base = base_url.rstrip("/") + "/api/v1/"
        self.key = api_key
        self.timeout = timeout

    def post(self, path, **body):
        """Errors never include the request body, because it holds the API key."""
        data = json.dumps({"apikey": self.key, **body}).encode()
        req = urllib.request.Request(self.base + path, data, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                answer = json.load(r)
        except urllib.error.HTTPError as e:
            try:
                why = json.load(e).get("message", "")
            except ValueError:
                why = ""
            raise OpenAlgoError(f"{path}: {e.code} {why}", sent_unknown=e.code >= 500) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            raise OpenAlgoError(f"{path}: {getattr(e, 'reason', e)}", sent_unknown=True) from None
        if answer.get("status") != "success":
            raise OpenAlgoError(f"{path}: {answer.get('message', 'refused')}")
        return answer

    def is_analyzer(self):
        """True only when OpenAlgo says it is in Analyzer (sandbox) mode."""
        data = self.post("analyzer")["data"]
        return data.get("analyze_mode") is True and data.get("mode") == "analyze"

    def ltp(self, symbol, exchange="NSE"):
        return float(self.post("quotes", symbol=symbol, exchange=exchange)["data"]["ltp"])

    def daily_history(self, symbol, exchange, start, end):
        return self.post("history", symbol=symbol, exchange=exchange, interval="D",
                         start_date=str(start), end_date=str(end))["data"]

    def timings(self, date):
        return self.post("market/timings", date=str(date))["data"]

    def market_order(self, strategy, symbol, action, quantity, product):
        return self.post("placeorder", strategy=strategy, symbol=symbol, exchange="NSE",
                         action=action, quantity=str(quantity), product=product,
                         pricetype="MARKET")

    def order_status(self, strategy, orderid):
        return self.post("orderstatus", strategy=strategy, orderid=orderid)["data"]
