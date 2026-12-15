"""EUR proceeds at maturity of a USD receivable under each hedging strategy.

Every function takes the EUR/USD spot at maturity (scalar or numpy array) and returns
the EUR amount the exporter ends up with, after option premiums carried to maturity.
"""
from dataclasses import dataclass

import numpy as np

from . import pricing


@dataclass(frozen=True)
class Market:
    spot: float      # EUR/USD today, USD per EUR
    r_usd: float     # 6-month USD money-market rate, simple
    r_eur: float     # 6-month EUR money-market rate, simple
    vol: float       # EUR/USD implied volatility, annualised
    t: float         # years to maturity

    @property
    def forward(self) -> float:
        return pricing.cip_forward(self.spot, self.r_usd, self.r_eur, self.t)


def unhedged(usd, s_t):
    return usd / np.asarray(s_t, dtype=float)


def forward_hedge(usd, mkt: Market, s_t):
    return np.full_like(np.asarray(s_t, dtype=float), usd / mkt.forward)


def option_premium_eur_at_maturity(usd, strike, mkt: Market):
    """Premium of EUR calls covering the USD amount, paid in EUR today and carried to maturity."""
    notional_eur = usd / strike
    premium_usd = notional_eur * pricing.gk_call(mkt.spot, strike, mkt.r_usd, mkt.r_eur, mkt.vol, mkt.t)
    return premium_usd / mkt.spot * (1 + mkt.r_eur * mkt.t)


def option_hedge(usd, strike, mkt: Market, s_t):
    """Bought EUR call / USD put: worst conversion rate is the strike, upside kept, premium paid."""
    s_t = np.asarray(s_t, dtype=float)
    return usd / np.minimum(s_t, strike) - option_premium_eur_at_maturity(usd, strike, mkt)


def collar_hedge(usd, cap, floor, s_t):
    """Zero-cost collar: USD converted at spot clamped between the floor and the cap."""
    return usd / np.clip(np.asarray(s_t, dtype=float), floor, cap)


def mix(weights_and_results):
    """Combine strategies applied to parts of the exposure: [(weight, eur_array), ...]."""
    return sum(w * r for w, r in weights_and_results)
