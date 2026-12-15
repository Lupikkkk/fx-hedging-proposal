"""Market inputs and client case. Update these values to re-run the proposal on a new date."""

AS_OF = "11 December 2026"

# EUR/USD spot, USD per EUR (close on 11 Dec 2026, per market reports)
SPOT = 1.0853
# 6-month Euribor fixing, 11 Dec 2026
R_EUR = 0.03131
# 6-month US Treasury bill par yield, 3 Dec 2026 (US Treasury)
R_USD = 0.0452
# 6-month EUR/USD implied volatility: ASSUMPTION, no free live quote; replace with a dealer quote
VOL = 0.08
# Maturity: receivable due in 6 months (mid-June 2027)
T = 0.5

# Client case (fictional)
CLIENT = "Daugava Timber SIA (fictional)"
USD_RECEIVABLE = 2_000_000
CAP_STRIKE = 1.11          # worst EUR/USD rate the client accepts in the collar and option
SOURCES = [
    ("EUR/USD 1.0853, 11 Dec 2026", "https://www.tradingnews.com/news/eur-usd-sits-at-1-0853-into-cpi-after-fed-hike-1-0860-reclaim-targets-1-1010-usd-before-ecb"),
    ("6M Euribor 3.131%, 11 Dec 2026", "https://www.euribor.com.es/dia/2026-12-11/?plazo=6m"),
    ("6M US Treasury par yield 4.52%, 3 Dec 2026", "https://fedratecalc.com/6-month-treasury-bill-rate/"),
]
