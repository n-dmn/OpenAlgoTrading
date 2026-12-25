"""Read-only Zerodha Kite Connect client. It has no order functions.

    python -m broker.kite login   sign in (once a day) and save the session to .env
    python -m broker.kite check   show whether the session and historical data work
"""
import datetime as dt
import getpass
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

from notify.__main__ import read_env, write_env

API = "https://api.kite.trade"
LOGIN = "https://kite.zerodha.com/connect/login?v=3&api_key="
NIFTY_50 = 256265


class KiteError(Exception):
    def __init__(self, message, signed_out=False):
        super().__init__(message)
        self.signed_out = signed_out


def request(path, headers=None, data=None):
    req = urllib.request.Request(API + path, data=data,
                                 headers={"X-Kite-Version": "3", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)["data"]
    except urllib.error.HTTPError as e:
        try:
            body = json.load(e)
        except ValueError:
            body = {}
        raise KiteError(f"Kite refused the request: {e.code} {body.get('message', '')}",
                        body.get("error_type") == "TokenException") from None
    except urllib.error.URLError as e:
        raise KiteError(f"Could not reach Kite: {e.reason}") from None


def get(path, env=None):
    """Every read goes through here, and it can only send GET requests."""
    env = env or {**read_env(), **os.environ}
    key, token = env.get("KITE_API_KEY"), env.get("KITE_ACCESS_TOKEN")
    if not key or not token:
        raise KiteError("Not signed in. Run: python -m broker.kite login", True)
    return request(path, {"Authorization": f"token {key}:{token}"})


def daily_candles(instrument_token, start, end):
    """Rows of [timestamp, open, high, low, close, volume]."""
    query = urllib.parse.urlencode({"from": str(start), "to": str(end)})
    return get(f"/instruments/historical/{instrument_token}/day?{query}")["candles"]


def request_token(pasted):
    """Accept the whole redirect address, or the token alone."""
    pasted = pasted.strip()
    if "://" not in pasted:
        return pasted
    found = urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query).get("request_token")
    if not found:
        raise KiteError("That address has no request_token in it.")
    return found[0]


def checksum(key, token, secret):
    return hashlib.sha256((key + token + secret).encode()).hexdigest()


def login():
    env = read_env()
    key = env.get("KITE_API_KEY") or input("API key: ").strip()
    secret = env.get("KITE_API_SECRET") or getpass.getpass("API secret (nothing will show): ").strip()
    url = LOGIN + urllib.parse.quote(key)
    print(f"Sign in to Zerodha in your browser. If it does not open, go to:\n{url}")
    webbrowser.open(url)
    token = request_token(input("After signing in, paste the full address from the browser bar: "))
    session = request("/session/token", data=urllib.parse.urlencode(
        {"api_key": key, "request_token": token,
         "checksum": checksum(key, token, secret)}).encode())
    write_env({"KITE_API_KEY": key, "KITE_API_SECRET": secret,
               "KITE_ACCESS_TOKEN": session["access_token"]})
    print(f"Signed in as {session.get('user_name', 'unknown')}. Saved to .env.")
    check()


def check():
    print(f"Session works for {get('/user/profile').get('user_name', 'unknown')}.")
    today = dt.date.today()
    rows = daily_candles(NIFTY_50, today - dt.timedelta(10), today)
    print(f"Historical data works, latest Nifty session {rows[-1][0][:10]}.")


def main(argv):
    commands = {"login": login, "check": check}
    if len(argv) != 1 or argv[0] not in commands:
        raise SystemExit(__doc__)
    try:
        commands[argv[0]]()
    except KiteError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main(sys.argv[1:])
