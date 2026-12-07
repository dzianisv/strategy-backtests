# Strategy backtests

Backtests of four manager strategies (Go Global, Impulse S&P 500,
InterBalance, Rational Diversification; PDFs Nov 2026, not included)
as far as public data allows. Plan and limitations: [plan.md](plan.md).

- **Impulse** = rule replica: weekly rebalance into top 25 S&P 500 names
  by prior 30-trading-day return, equal-weight and return-weighted,
  trading costs 0/10/50 bp. Universe is **current constituents —
  survivorship bias flatters results**, especially pre-2015. It is
  momentum, but not the classic Jegadeesh & Titman (1993) 3–12-month
  winners/losers form (Levy, 1967, described relative strength earlier):
  Impulse's 30-day weekly rule sits in short-horizon reversal territory.
- **Other three** = static allocation proxies with ETFs at today's
  disclosed allocation, monthly rebalanced. **Proxy ≠ manager**: no
  active rotation or stock picking.
- Data: Yahoo Finance daily adjusted close. Taxes ignored.
  Fee scenarios are hypothetical (manager fees undisclosed).

Run: `python3 scripts/backtest.py` (caches prices in `data/`, gitignored).
Full metrics: [results/metrics.csv](results/metrics.csv).

![Growth of $1M, common period](charts/growth_1m.png)

## Results — common period 2014-09-18..2026-12-04

| Strategy | CAGR | Vol | Sharpe | MaxDD | Worst year | 2022 | Beta vs SPY | Alpha/yr | R² |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Impulse return-w, 0bp costs | 23.4% | 26.3% | 0.93 | −37.6% | −30.3% (2022) | −30.3% | 0.97 | +11.0% | 0.42 |
| Impulse return-w, 10bp | 18.3% | 26.3% | 0.77 | −41.1% | −33.6% (2022) | −33.6% | 0.97 | +6.8% | 0.42 |
| Impulse equal-w, 10bp | 16.8% | 23.1% | 0.79 | −35.0% | −26.3% (2022) | −26.3% | 0.94 | +5.0% | 0.52 |
| Impulse return-w, 50bp | −0.3% | 26.4% | 0.12 | −67.6% | −45.1% (2022) | −45.1% | 0.97 | -10.3% | 0.42 |
| Go Global proxy | 7.3% | 9.2% | 0.81 | −18.8% | −12.9% (2022) | −12.9% | 0.46 | +0.0% | 0.78 |
| Rational Diversification proxy | 6.9% | 10.6% | 0.68 | −22.8% | −8.9% (2022) | −8.9% | 0.57 | -1.5% | 0.91 |
| InterBalance proxy | 5.4% | 7.4% | 0.75 | −19.2% | −13.8% (2022) | −13.8% | 0.36 | -0.7% | 0.74 |
| Benchmark SPY | 13.0% | 17.5% | 0.79 | −33.7% | −18.2% (2022) | −18.2% | 1.00 | 0.0% | 1.00 |
| Benchmark ACWI | 9.9% | 16.9% | 0.64 | −33.5% | −18.4% (2022) | −18.4% | 0.94 | -2.2% | 0.95 |
| Benchmark 60/40 SPY/BND | 8.7% | 10.8% | 0.82 | −21.7% | −15.9% (2022) | −15.9% | 0.61 | -0.2% | 0.96 |

Beta/alpha: OLS regression of daily excess returns on SPY, risk-free rate = BIL daily return; alpha annualized arithmetically (daily intercept × 252). Impulse alpha is flattered by survivorship bias.

Impulse one-way turnover ≈ 21×/year. At 10bp per trade, cost drag
≈ 4–5%/yr; at 50bp the strategy is dead. Taxes on weekly turnover
(not modelled) would cut further.

Fee scenarios (common period, CAGR): Go Global 6.7/6.2/5.1%,
InterBalance 4.9/4.3/3.3%, Rational 6.3/5.8/4.7%,
Impulse return-w 10bp 17.7/17.1/15.9% at 0.5/1/2% annual fee.

Impulse tax breakeven (approximation: gains realized and taxed annually):
above a 29% tax rate its after-tax CAGR falls below SPY's 13.0% pre-tax
CAGR. If SPY is taxed at sale, the threshold is 35% at a 15% SPY tax
rate and 39% at 23.8%. A 1%/2% annual manager fee lowers the threshold
to 24%/18%. Risk-adjusted, Impulse is already worse at zero tax:
Sharpe 0.77 vs SPY 0.79.

## Results — max period each

| Strategy | Period | CAGR | Vol | Sharpe | MaxDD | Worst year |
|---|---|---:|---:|---:|---:|---:|
| Impulse return-w, 10bp | 2000-02..2026-12 | 10.9% | 29.3% | 0.50 | −75.2% | −65.4% |
| Impulse equal-w, 10bp | 2000-02..2026-12 | 11.6% | 25.6% | 0.56 | −68.0% | −54.8% |
| Go Global proxy | 2014-09..2026-12 | 7.3% | 9.2% | 0.81 | −18.8% | −12.9% |
| InterBalance proxy | 2008-03..2026-12 | 5.2% | 8.1% | 0.67 | −24.6% | −13.8% |
| Rational Diversification proxy | 2007-05..2026-12 | 5.6% | 12.8% | 0.48 | −40.6% | −27.6% |
| Benchmark SPY | 2000-01..2026-12 | 8.1% | 19.3% | 0.50 | −55.2% | −36.8% |
| Benchmark 60/40 | 2007-04..2026-12 | 7.7% | 11.8% | 0.69 | −35.7% | −21.4% |

## Read

- Impulse is short-horizon momentum (30 trading days, weekly), unlike
  classic Jegadeesh & Titman (1993) 3–12-month momentum and Levy's
  (1967) relative strength; short horizons carry reversal risk.
  It worked in 2014–2026 even after 10bp costs, but with
  −41% drawdown, −34% in 2022, 21× turnover, and survivorship-flattered
  universe. Over 2000–2026 CAGR falls to ~11% with −68…−75% drawdown.
  It is not "moderately aggressive".
- Allocation proxies all lag 60/40 on CAGR in the common period;
  Go Global proxy has the best Sharpe of the three (0.81, same as 60/40)
  with smaller drawdown. InterBalance proxy is calmest but 5.4% gross
  leaves little after fees/taxes/inflation.
- None of this validates manager skill: proxies freeze today's
  allocation, Impulse replica uses today's index members, fees/taxes
  are scenarios, not disclosed facts.
