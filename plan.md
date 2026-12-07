# Strategy backtests — plan

Four manager strategy PDFs (Go Global, Impulse S&P 500, InterBalance,
Rational Diversification, Nov 2026) disclose allocations and past returns but
no fees, no volatility, no max drawdown, and no position-level history.
This repo backtests what can be backtested from public data, and labels the
rest as untestable.

## Hypotheses

1. **Impulse rule replica.** Weekly rebalance into the top 5% of S&P 500
   constituents by prior 30-trading-day return. PDF says weight depends on
   return strength, formula undisclosed, so test both equal weight and
   return-proportional weight (positive part). Expectation: high CAGR in
   momentum regimes, deep drawdowns and high turnover; costs matter.
2. **Go Global allocation proxy.** Current allocation held static:
   stocks 47% (US 64% / China 17% / Europe 15% / LatAm 4% of equity),
   commodities 11%, crypto 2%, cash+short/medium bonds 29%, long bonds 11%.
3. **InterBalance allocation proxy.** Stocks 37%, bonds 55%, alternatives
   5%, cash 3%.
4. **Rational Diversification allocation proxy.** Stocks 61% (geography
   normalized), cash 32%, bonds 4%, commodities 3%.

Proxies 2–4 are **not the managers**: no active rotation, no stock picking,
current allocation frozen over history. They answer "what would this
allocation have done", not "what did the manager do".

## Data

- Yahoo Finance chart API, daily adjusted close (dividends reinvested),
  keyless. Cached under `data/` (gitignored).
- S&P 500 constituents: current Wikipedia list. **Survivorship bias**:
  today's members only; companies that left the index (bankrupt, acquired,
  demoted) are missing, and current members are included before they joined.
  This flatters Impulse, materially over long horizons.
- ETF proxies: SPY (US), MCHI (China), VGK (Europe), ILF (LatAm),
  VWO (EM Asia), EFA (developed ex-US), DBC (commodities), GLD (gold/alt),
  BIL (cash/T-bills), SHY+IEF (short/medium bonds), TLT (long bonds),
  BND (aggregate bonds), BTC-USD (crypto), ACWI (global stocks benchmark).
- Benchmarks: SPY, ACWI, 60/40 SPY/BND monthly rebalanced.

## Method

- Impulse: signal at week-end close (last trading day), prior 30 trading
  days return, top 25 names (≈5% of 503), hold next week, weights drift.
  Trading costs 0 / 10 / 50 bp on total traded weight
  (`sum |Δw| × bp`). Turnover reported one-way (`0.5 × sum |Δw|`).
- Proxies: monthly rebalance to target weights, weights drift intra-month.
- Management-fee scenarios 0.5% / 1% / 2% per year applied daily on top.
- Taxes ignored (stated, not modelled): jurisdiction-dependent; Impulse
  weekly turnover would create large short-term tax drag in many regimes.
- Metrics: CAGR, volatility, Sharpe (rf=0), max drawdown, worst calendar
  year, 2022 return, beta/alpha/R² vs SPY (OLS on daily excess returns,
  risk-free = BIL; alpha annualized arithmetically, daily intercept × 252). Common period (all series available) and each
  strategy's max period.

## Limitations

- Survivorship + lookahead in Impulse universe (current constituents).
- Impulse exact weighting, cash rule, and execution timing undisclosed;
  replica is exact-ish, not exact.
- Proxies freeze today's allocation; managers rotate, so proxy ≠ manager.
- ETF inception dates bound history (BTC-USD from 2014, ACWI from 2008).
- No taxes, no slippage beyond bp scenarios, no manager fees known —
  fee scenarios are hypothetical.
- Past allocation performance does not validate manager skill or promises.
