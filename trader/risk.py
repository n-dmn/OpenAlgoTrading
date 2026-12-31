"""Hard limits. Plain code that no model output can change."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    capital: float = 100_000          # what the strategy may treat as its own
    max_order_value: float = 10_000
    max_open_positions: int = 3
    max_entries_per_day: int = 2
    max_daily_loss: float = 2_000     # today's realised plus open loss; stops new buys
    max_entry_slippage: float = 0.01  # skip a buy this far above the trigger
    min_reward_risk_at_fill: float = 2.0


def quantity(planned, price, limits):
    """The scanner's size, cut down to the order value limit."""
    return max(0, min(int(planned), int(limits.max_order_value // price)))


def refuse_entry(symbol, price, setup, qty, state, day_pnl, limits):
    """Why this buy is not allowed, or None."""
    if price < setup.entry:
        return "price has not reached the trigger"
    if price > setup.entry * (1 + limits.max_entry_slippage):
        return "price is too far above the trigger"
    if price <= setup.stop or (setup.target - price) / (price - setup.stop) < limits.min_reward_risk_at_fill:
        return "reward:risk at this price is too low"
    if qty < 1:
        return "one share costs more than the order limit"
    if symbol in state["positions"]:
        return "already holding or unresolved"
    if symbol in state["traded_today"]:
        return "already traded today"
    if len(state["positions"]) >= limits.max_open_positions:
        return "open position limit reached"
    if state["entries_today"] >= limits.max_entries_per_day:
        return "daily entry limit reached"
    if day_pnl <= -limits.max_daily_loss:
        return "daily loss limit reached"
    return None
