![FX Hedging Proposal](assets/banner.png)

# FX Hedging Proposal

[![tests](https://github.com/Lupikkkk/fx-hedging-proposal/actions/workflows/tests.yml/badge.svg)](https://github.com/Lupikkkk/fx-hedging-proposal/actions/workflows/tests.yml)

A Python model of what a bank's **FX sales desk** prepares for a corporate client with currency risk, and the client proposal it produces. It follows the desk's workflow:

1. **Measure.** How many euros a USD receivable is worth today, and how much the company loses for every cent EUR/USD rises.
2. **Price.** The 6-month forward from **covered interest parity**, cross-checked with a **money-market hedge**; EUR calls and puts with **Garman-Kohlhagen**; a **zero-cost collar** whose sold strike is solved so that it pays for the bought one.
3. **Compare.** Euros received under each strategy at every EUR/USD rate at maturity, and the 5th to 95th percentile range over 200,000 simulated paths priced off the market.
4. **Recommend.** A hedge the client can act on, written up as a three-page proposal: [`reports/fx_hedging_proposal.pdf`](reports/fx_hedging_proposal.pdf).

The pricing is written from scratch and tested against identities that must hold: the money-market hedge equals the forward, put-call parity, the model forward equals the CIP forward, and the collar costs exactly zero.

![Payoff by strategy](reports/payoff.png)

## The question the project answers

**A Latvian exporter will receive USD 2,000,000 in six months and pays its costs in euros. How should it hedge?**

If the euro strengthens before the dollars arrive, they buy fewer euros. The company can lock in a rate with a forward and give up any gain, buy an option and pay a premium upfront, or use a collar that costs nothing but caps the gain. Each choice trades certainty against cost against upside, and the right one depends on what the client cannot afford to lose.

`python main.py` prices every strategy on market data from 11 December 2026, writes the numbers to [`reports/summary.md`](reports/summary.md) and builds the client PDF.

## Results

The client: Daugava Timber SIA, a wood-products exporter. **The company is made up**; the market data is real. EUR/USD spot 1.0853, 6-month Euribor 3.131%, 6-month US Treasury bill 4.52%, implied volatility 8% (an assumption; see Limitations). At spot the receivable is worth EUR 1,842,808, and **every 1-cent rise in EUR/USD costs the company EUR 16,825**. Every number in this section is in [`reports/summary.md`](reports/summary.md).

**Strategies** (EUR received in June 2027)

| Strategy | Cost today | Worst case | Best case |
|---|---:|---:|---:|
| Do nothing | none | 1,670,541 (5th percentile) | unlimited |
| Forward at 1.0927 | none | 1,830,293 | 1,830,293 |
| EUR call option, strike 1.1100 | 27,862 | 1,773,504 | unlimited |
| Zero-cost collar 1.0750–1.1100 | none | 1,801,802 | 1,860,419 |
| **50% forward + 50% collar** | **none** | **1,816,047** | **1,845,356** |

**Verdict.** Doing nothing is the only choice with real downside: one time in twenty the company ends up EUR 160k below the forward. The forward removes that risk completely, but if the dollar strengthens the company gives up the gain. The option keeps all of the upside, but at 8% volatility the premium (EUR 27,862) pushes its worst case EUR 57k below the forward's. The collar protects at the same 1.1100 for free, paid for by giving up gains below 1.0750.

The proposal recommends **half forward, half collar**. The company is guaranteed at least EUR 1,816,047, only EUR 14k below the forward, keeps a share of any gain up to EUR 1,845,356, and pays nothing today. The 90% range of outcomes narrows from EUR 342k unhedged to EUR 29k.

**Why the forward is worse than spot.** The forward rate (1.0927) is above spot (1.0853), so locking it in gives EUR 12,515 less than converting at today's rate. This is not a fee. Dollar rates are higher than euro rates, and covered interest parity passes that difference into the forward. The money-market hedge (borrow USD, convert, deposit EUR) gives exactly the same EUR 1,830,293.

![Range of outcomes](reports/range.png)

## Quick start

```bash
pip install -r requirements.txt

python main.py                                   # the case above: numbers, charts, summary.md and the PDF
python main.py --usd 5000000 --cap 1.12 --vol 0.07 --forward-share 0.75   # another client
pytest -q                                        # 7 tests
```

Market inputs and the client case are in [`market_data.py`](market_data.py). Change them to re-run the proposal on a new date.

## Project structure

```
fxhedge/
  pricing.py      CIP forward, money-market hedge, Garman-Kohlhagen calls and puts, zero-cost collar strike
  strategies.py   EUR received under each strategy, option premium carried to maturity
  simulation.py   lognormal EUR/USD paths centred on the forward, percentile summary
market_data.py    spot, rates, volatility, client case and sources
analysis.py       runs the case and returns every number
main.py           command-line report, charts, reports/summary.md and the client PDF
tests/            parity checks, collar zero cost, payoff bounds
```

## Methodology

| Component | Method |
|---|---|
| Quote | EUR/USD = USD per 1 EUR. In Garman-Kohlhagen USD is the domestic currency, EUR the foreign |
| Forward | F = S · (1 + i_USD · T) / (1 + i_EUR · T), simple money-market rates |
| Money-market hedge | EUR = USD / (1 + i_USD · T) / S · (1 + i_EUR · T), equal to USD / F |
| EUR call | C = S·e^(−r_EUR·T)·N(d₁) − K·e^(−r_USD·T)·N(d₂), with continuous rates r = ln(1 + i·T)/T so the model forward matches CIP |
| EUR put | P = K·e^(−r_USD·T)·N(−d₂) − S·e^(−r_EUR·T)·N(−d₁) |
| Option hedge | EUR received = USD / min(S_T, K) − premium carried to T |
| Zero-cost collar | Buy EUR call at the cap, sell EUR put at the floor; floor solved by Brent's method so both premiums match. EUR received = USD / clip(S_T, floor, cap) |
| Simulation | S_T = F · exp(−σ²T/2 + σ√T·Z), 200,000 draws, risk-neutral: the range the market prices, not a forecast |

## Limitations

- Implied volatility (8%) is an assumption: no free source publishes a live 6-month EUR/USD quote. Higher volatility makes the option dearer and lowers the collar floor.
- Prices are mid-market. A bank's executable quote adds a margin, so worst cases would be slightly lower.
- The 6-month US Treasury bill yield stands in for the USD money-market rate. An interbank USD rate would move the forward by a few pips.
- The receivable is assumed certain. A late or partial payment would call for a window forward or a smaller forward.
- One maturity and one currency pair. A real client book has several invoices, which a desk would hedge in layers over time.

---
Author: Artem Lubkivskyi, BSc Economics and Business, Stockholm School of Economics in Riga
