"""Pricing building blocks from International Finance.

Quote convention: EUR/USD = USD per 1 EUR (EUR is the base, USD the quote currency).
For Garman-Kohlhagen the "domestic" currency is USD and the "foreign" currency is EUR.
"""
from math import exp, log, sqrt

from scipy.optimize import brentq
from scipy.stats import norm


def cip_forward(spot: float, r_usd: float, r_eur: float, t: float) -> float:
    """Covered interest parity with simple money-market rates: F = S (1 + i_usd T) / (1 + i_eur T)."""
    return spot * (1 + r_usd * t) / (1 + r_eur * t)


def money_market_hedge_eur(usd_amount: float, spot: float, r_usd: float, r_eur: float, t: float) -> float:
    """EUR locked in by a money-market hedge of a USD receivable.

    1. Borrow the present value of the USD receivable today: USD / (1 + i_usd T).
    2. Convert it to EUR at spot.
    3. Deposit the EUR until T: multiply by (1 + i_eur T).
    The receivable repays the USD loan at T. By CIP this equals USD / F.
    """
    usd_borrowed = usd_amount / (1 + r_usd * t)
    return usd_borrowed / spot * (1 + r_eur * t)


def continuous_rate(simple_rate: float, t: float) -> float:
    """Convert a simple money-market rate to the continuously compounded rate over the same period."""
    return log(1 + simple_rate * t) / t


def _d1_d2(spot, strike, r_usd_c, r_eur_c, vol, t):
    d1 = (log(spot / strike) + (r_usd_c - r_eur_c + 0.5 * vol ** 2) * t) / (vol * sqrt(t))
    return d1, d1 - vol * sqrt(t)


def gk_call(spot, strike, r_usd, r_eur, vol, t):
    """Garman-Kohlhagen price of a EUR call / USD put, in USD per 1 EUR of notional.

    r_usd and r_eur are simple money-market rates; they are converted to continuous rates so that
    the model forward equals the CIP forward.
    """
    rd, rf = continuous_rate(r_usd, t), continuous_rate(r_eur, t)
    d1, d2 = _d1_d2(spot, strike, rd, rf, vol, t)
    return spot * exp(-rf * t) * norm.cdf(d1) - strike * exp(-rd * t) * norm.cdf(d2)


def gk_put(spot, strike, r_usd, r_eur, vol, t):
    """Garman-Kohlhagen price of a EUR put / USD call, in USD per 1 EUR of notional."""
    rd, rf = continuous_rate(r_usd, t), continuous_rate(r_eur, t)
    d1, d2 = _d1_d2(spot, strike, rd, rf, vol, t)
    return strike * exp(-rd * t) * norm.cdf(-d2) - spot * exp(-rf * t) * norm.cdf(-d1)


def zero_cost_put_strike(usd_amount, cap_strike, spot, r_usd, r_eur, vol, t):
    """Strike of the sold EUR put that pays for the bought EUR call (zero-cost collar).

    Both legs cover the full USD amount: call notional = USD / K_cap EUR, put notional = USD / K_floor EUR.
    """
    call_cost = usd_amount / cap_strike * gk_call(spot, cap_strike, r_usd, r_eur, vol, t)

    def gap(k_floor):
        return usd_amount / k_floor * gk_put(spot, k_floor, r_usd, r_eur, vol, t) - call_cost

    return brentq(gap, spot * 0.5, cap_strike)
