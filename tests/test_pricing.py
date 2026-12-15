import numpy as np
import pytest

from fxhedge import pricing, strategies as st

S, RU, RE, V, T = 1.0853, 0.0452, 0.03131, 0.08, 0.5
MKT = st.Market(S, RU, RE, V, T)


def test_money_market_hedge_equals_forward():
    assert pricing.money_market_hedge_eur(2e6, S, RU, RE, T) == pytest.approx(2e6 / MKT.forward)


def test_forward_above_spot_when_usd_rates_higher():
    assert MKT.forward > S


def test_put_call_parity():
    k = 1.10
    rd, rf = pricing.continuous_rate(RU, T), pricing.continuous_rate(RE, T)
    lhs = pricing.gk_call(S, k, RU, RE, V, T) - pricing.gk_put(S, k, RU, RE, V, T)
    rhs = S * np.exp(-rf * T) - k * np.exp(-rd * T)
    assert lhs == pytest.approx(rhs, abs=1e-12)


def test_gk_forward_matches_cip():
    rd, rf = pricing.continuous_rate(RU, T), pricing.continuous_rate(RE, T)
    assert S * np.exp((rd - rf) * T) == pytest.approx(MKT.forward)


def test_zero_cost_collar_costs_nothing():
    cap = 1.11
    floor = pricing.zero_cost_put_strike(2e6, cap, S, RU, RE, V, T)
    call = 2e6 / cap * pricing.gk_call(S, cap, RU, RE, V, T)
    put = 2e6 / floor * pricing.gk_put(S, floor, RU, RE, V, T)
    assert call == pytest.approx(put, rel=1e-9)
    assert floor < MKT.forward < cap


def test_collar_bounds():
    cap, floor = 1.11, 1.07
    s = np.linspace(0.9, 1.3, 50)
    eur = st.collar_hedge(2e6, cap, floor, s)
    assert eur.min() == pytest.approx(2e6 / cap)
    assert eur.max() == pytest.approx(2e6 / floor)


def test_option_floor_is_strike_minus_premium():
    k = 1.11
    worst = st.option_hedge(2e6, k, MKT, np.array([1.5]))[0]
    assert worst == pytest.approx(2e6 / k - st.option_premium_eur_at_maturity(2e6, k, MKT))
