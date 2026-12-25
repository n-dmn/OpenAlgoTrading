"""Turn scan results into a Markdown report."""
from .scan import market_regime
from .setups import INDEX


def markdown(result, candles, cfg):
    regime, last, s50, s200 = market_regime(candles[INDEX])
    lines = [
        f"# Watchlist, data to {candles[INDEX][-1].date}",
        "",
        f"Nifty 50 is in a **{regime}**: close {last:,.0f}, "
        f"50-day {s50:,.0f}, 200-day {s200:,.0f}.",
        f"Sizes assume capital of Rs {cfg.capital:,.0f}.",
        "",
        "| Stock | Setup | Score | Buy above | Stop | Target | Reward:risk | Stop % | Qty | vs Nifty 6m |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for p in result.picks:
        s = p.setup
        lines.append(
            f"| {p.symbol} | {s.kind} | {p.score:.0f} | {s.entry:,.1f} | {s.stop:,.1f} | "
            f"{s.target:,.1f} | {s.reward_risk:.1f} | {s.stop_pct:.1%} | {p.quantity} | "
            f"{p.relative_strength:+.0%} |")
    lines += ["", "## Close, but reward too small for the risk", "",
              "| Stock | Setup | Buy above | Stop | Target | Reward:risk |",
              "| --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {sym} | {s.kind} | {s.entry:,.1f} | {s.stop:,.1f} | {s.target:,.1f} | "
              f"{s.reward_risk:.1f} |" for sym, s in result.near]
    lines += ["", "## Strong trend, waiting for a setup (top 10 against the index)", "",
              "| Stock | vs Nifty 6m | Close | 50-day average | 120-day high |",
              "| --- | --- | --- | --- | --- |"]
    lines += [f"| {sym} | {rs:+.0%} | {close:,.1f} | {s50:,.1f} | {high:,.1f} |"
              for sym, rs, close, s50, high in result.waiting[:10]]
    rejected = result.rejected
    lines += ["", f"## Left out ({len(rejected)})", ""]
    lines += [f"- {sym}: {why}" for sym, why in sorted(rejected.items())]
    return "\n".join(lines) + "\n"


def message(result, candles, cfg):
    """The same scan as short plain text, for a phone."""
    regime = market_regime(candles[INDEX])[0]
    lines = [f"Watchlist, data to {candles[INDEX][-1].date}", f"Nifty 50: {regime}", ""]
    if not result.picks:
        lines.append("No stock passed every rule.")
    for p in result.picks:
        s = p.setup
        lines.append(f"{p.symbol} ({s.kind}): buy above {s.entry:,.1f}, stop {s.stop:,.1f}, "
                     f"target {s.target:,.1f}, R:R {s.reward_risk:.1f}, qty {p.quantity}")
    if result.near:
        lines += ["", "Close, reward too small: " + ", ".join(
            f"{sym} {s.reward_risk:.1f}" for sym, s in result.near[:5])]
    lines += ["", "Rules not backtested. Check news and results dates before acting."]
    return "\n".join(lines) + "\n"
