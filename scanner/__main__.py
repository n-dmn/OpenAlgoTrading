import argparse
import pathlib

from .config import Config
from .data import load_candles, load_universe
from .report import markdown, message
from .scan import scan

ap = argparse.ArgumentParser(description="Scan NSE stocks for swing setups.")
ap.add_argument("--candles", default="data/candles.csv.gz")
ap.add_argument("--universe", default="data/universe.csv")
ap.add_argument("--capital", type=float, default=Config.capital)
ap.add_argument("--out", default="reports")
args = ap.parse_args()

cfg = Config(capital=args.capital)
candles = load_candles(args.candles)
result = scan(candles, load_universe(args.universe), cfg)
text = markdown(result, candles, cfg)
out = pathlib.Path(args.out)
out.mkdir(exist_ok=True)
(out / f"watchlist-{candles['NIFTY 50'][-1].date}.md").write_text(text, encoding="utf-8")
(out / "message.txt").write_text(message(result, candles, cfg), encoding="utf-8")
print(text)
