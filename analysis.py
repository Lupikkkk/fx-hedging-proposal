"""Runs the client case and returns every number the proposal uses."""
import numpy as np

import market_data as md
from fxhedge import pricing, simulation, strategies as st


def run(usd=md.USD_RECEIVABLE, cap=md.CAP_STRIKE, vol=md.VOL, forward_share=0.5):
    mkt = st.Market(md.SPOT, md.R_USD, md.R_EUR, vol, md.T)
    floor = pricing.zero_cost_put_strike(usd, cap, mkt.spot, mkt.r_usd, mkt.r_eur, mkt.vol, mkt.t)
    premium = st.option_premium_eur_at_maturity(usd, cap, mkt)
    premium_today = premium / (1 + mkt.r_eur * mkt.t)

    def results(s):
        fwd = st.forward_hedge(usd, mkt, s)
        col = st.collar_hedge(usd, cap, floor, s)
        return {
            "Unhedged": st.unhedged(usd, s),
            "Forward": fwd,
            "Option": st.option_hedge(usd, cap, mkt, s),
            "Collar": col,
            "Recommended": st.mix([(forward_share, fwd), (1 - forward_share, col)]),
        }

    sims = simulation.simulate_spot(mkt.forward, mkt.vol, mkt.t)
    dist = {k: simulation.summarise(v) for k, v in results(sims).items()}
    grid = np.linspace(0.98, 1.20, 221)
    scen_rates = [1.00, 1.05, mkt.forward, 1.15, 1.20]
    scen = {k: v for k, v in results(np.array(scen_rates)).items()}

    return dict(
        mkt=mkt, usd=usd, forward_share=forward_share, cap=cap, floor=floor, premium=premium, premium_today=premium_today,
        spot_value=usd / mkt.spot, forward_value=usd / mkt.forward,
        mmh_value=pricing.money_market_hedge_eur(usd, mkt.spot, mkt.r_usd, mkt.r_eur, mkt.t),
        sens_per_cent=usd / mkt.spot - usd / (mkt.spot + 0.01),
        dist=dist, grid=grid, grid_results=results(grid), scen_rates=scen_rates, scen=scen,
        call_px=pricing.gk_call(mkt.spot, cap, mkt.r_usd, mkt.r_eur, mkt.vol, mkt.t),
    )


if __name__ == "__main__":
    r = run()
    m = r["mkt"]
    print(f"forward {m.forward:.4f}  floor {r['floor']:.4f}  premium@T {r['premium']:,.0f}  today {r['premium_today']:,.0f}")
    print(f"spot value {r['spot_value']:,.0f}  fwd value {r['forward_value']:,.0f}  mmh {r['mmh_value']:,.0f}  per cent {r['sens_per_cent']:,.0f}")
    for k, d in r["dist"].items():
        print(f"{k:40s} p5 {d['p5']:,.0f}  med {d['median']:,.0f}  p95 {d['p95']:,.0f}  min {d['min']:,.0f}")
    print("scen", [round(x, 4) for x in r["scen_rates"]])
    for k, v in r["scen"].items():
        print(f"{k:40s}", [f"{x:,.0f}" for x in v])
