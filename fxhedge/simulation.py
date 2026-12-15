"""Distribution of EUR/USD at maturity under the market-implied (risk-neutral) lognormal model.

The simulation carries no house view: its mean is the forward and its spread is implied volatility.
"""
import numpy as np


def simulate_spot(forward, vol, t, n=200_000, seed=7):
    rng = np.random.default_rng(seed)
    z = rng.standard_normal(n)
    return forward * np.exp(-0.5 * vol ** 2 * t + vol * np.sqrt(t) * z)


def summarise(eur):
    return {
        "p5": float(np.percentile(eur, 5)),
        "median": float(np.median(eur)),
        "p95": float(np.percentile(eur, 95)),
        "min": float(eur.min()),
    }
