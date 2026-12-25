"""Every threshold the scanner uses, in one place."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    capital: float = 1_000_000
    risk_per_trade: float = 0.01      # loss at the stop, as a share of capital
    max_position: float = 0.10        # cost of one position, as a share of capital
    min_reward_risk: float = 2.5
    near_reward_risk: float = 1.5    # listed as "close", not tradable
    max_stop_pct: float = 0.08        # skip setups with a wider stop than this
    min_turnover_cr: float = 25.0     # 20-day average traded value, Rs crore
    min_history: int = 210            # sessions needed for the 200-day average
    breakout_near: float = 0.05       # within 5% under the pivot
    base_lookback: int = 120          # sessions searched for the base
    max_pledge: float = 10.0          # promoter pledge, percent
