# OpenAlgoTrading

Agent-assisted swing and positional trading for NSE cash equity. It holds the scanner and two Claude skills in `skills/`: `evening-scan` and `telegram`.

## Run the scanner

Python 3.12, no extra packages.

    python -m unittest
    python -m scanner --capital 1000000

It reads `data/candles.csv.gz` and `data/universe.csv` and writes `reports/watchlist-<date>.md`.

## What it does

1. Universe: `data/universe.csv`, built from a Tickertape screen of the Nifty 500
   (within 15% of the 52-week high, 26-week return over 10%, ROE over 12%, positive
   earnings growth, debt to equity under 1.5, market cap over Rs 5,000 crore).
2. Gates: promoter pledge, traded value, uptrend (50-day above a rising 200-day),
   6-month return ahead of the Nifty 50.
3. Setups: breakout (measured-move target) and pullback (previous-high target).
4. Only reward:risk of 2.5 or more with a stop within 8% is listed as a pick.
5. Score 0-100: relative strength 40, reward:risk 30, range tightness 15, volume dry-up 15.

All thresholds are in `scanner/config.py`.

## Limits

- Reward:risk compares distances. It says nothing about how often the target is reached.
- The rules have not been backtested.
- The universe file does not refresh itself.
- News, filings, ASM/GSM lists and results dates are not checked by the code yet.

## Paper-trade through OpenAlgo

`trader/` runs the scanner's setups through a local OpenAlgo in Analyzer (sandbox) mode. It has no
live mode.

1. In OpenAlgo, turn **Analyzer mode** on, sign in to Zerodha, and copy your API key.
2. Add `OPENALGO_API_KEY=...` to `.env` (see `.env.example`).
3. Start it, then watch what it does:

       docker compose up -d --build
       docker compose logs -f

Once a day it reads daily candles from OpenAlgo and scans. Then once a minute in market hours it
buys a pick whose price has traded through the trigger, and sells at the stop or target.

- Stop every order: create a file named `KILL` in `state/`. Delete it to resume. Stops and targets
  are not watched while it exists, or while the runner is not running.
- Records: `state/events.jsonl` (everything) and `state/state.json` (what it holds).
- It refuses to send orders when OpenAlgo is not in Analyzer mode. The mode is one switch for the
  whole of OpenAlgo, so switching to live for manual trading pauses the runner.
- An order whose outcome is unknown engages `KILL` and is never retried. Check the order book, then
  fix that symbol in `state/state.json`.

## Set up Telegram

In a terminal in this folder:

    python -m notify setup

It asks for the bot token from @BotFather without showing it, finds your chat id, saves both to
`.env` (ignored by git) and sends a test message.

## Connect Zerodha (read-only)

Needs a Kite Connect app at developers.kite.trade on the paid plan (historical data), with its
redirect URL set to `http://127.0.0.1`. Then, once each trading day:

    python -m broker.kite login

The key, secret and session stay in `.env`. The code only reads; it has no order functions.
The session itself could place orders, so keep `.env` private.

## Schedule the evening scan

In the Claude desktop app, Code tab: **Scheduled** (or **Routines**), new task, turn on
**Only on this computer**, pick this folder, Weekdays, 6:30 PM. Instructions:

    Read skills/evening-scan/SKILL.md and follow it. Only read data and send Telegram messages.

Press **Run now** once and approve the prompts. Allow only reading market data and running
`scanner` and `notify`. The app must be open and the computer awake.

## Refresh prices

`python -m scanner.update fetch` adds new candles through Kite Connect. Without it, the
evening-scan skill uses the Kite connector. `python -m scanner.fetch_kite` rebuilds the full history.
