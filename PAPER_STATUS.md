# Sortino Funding — Forward Paper Status

**Status:** DAILY_DECISION_COMPLETE

**Last public-data cycle:** 2027-01-01T03:00:29Z
**Forward activation / first execution:** 2026-12-14T21:37:37Z
**Last daily signal boundary:** 2027-01-01T00:00:00Z
**Last completed daily candle open:** 2026-12-31T00:00:00Z
**Last paper execution:** 2027-01-01T03:00:28Z
**Daily signal-to-execution delay:** 3.01 hours
**Last processed daily close:** 2027-01-01T00:00:00Z
**Portfolio decision trigger:** first scheduled five-minute workflow after a completed MEXC Day1 close; one-time operator-authorized push overrides are explicitly recorded
**Marking:** COMPLETE

## Strategy

Calculate zero-target annualized Sortino from 60 completed daily price-only returns. Rank the long pool by highest Sortino and the short pool by lowest ordinary-return Sortino. A long requires negative current funding and a short requires positive current funding. The current funding rate is projected across the remaining contract-specific settlements through five minutes after the next daily close, less the exit safety buffer, reflecting the first scheduled rebalance poll; projected carry must be at least 1.5x the estimated entry-plus-exit friction. With the base 8 bp fee and 5 bp slippage per action, round-trip friction is 26 bp and the minimum projected funding return is 39 bp per daily holding window. This uses the current rate as a constant-rate scenario, not a guarantee of future settlements. Funding is not an input to Sortino; actual observed settlements are separately reconciled into P&L. Exactly one USDT perpetual is held per side. The daily decision is normally taken by the first scheduled five-minute workflow after a completed MEXC Day1 candle; a single explicitly authorized push may trigger the same decision using the latest completed candle and actual execution marks. The inverse-volatility pair uses the same contracts, inverse 30-day price volatility and a common multiplier to match the equal path's trailing 60-day price-return volatility.

## Portfolio paths

| Metric | Equal exposure | Risk-matched inverse volatility |
|---|---:|---:|
| Current marked NAV (USDT) | 15.18 | 24.85 |
| Return since activation | -84.82 | -75.15 |
| Realized price P&L (USDT) | -122.00 | -102.69 |
| Realized funding cash flow (USDT) | 42.48 | 35.12 |
| Estimated costs (USDT) | 5.30 | 7.57 |
| Cumulative traded notional (USDT) | 4077.66 | 5824.60 |
| Maximum marked drawdown | -86.27% | -90.16% |
| Open shadow positions | 2 | 2 |
| Gross exposure multiple (x) | 2.00 | 1.95 |
| Risk-match multiplier | 1.0000 | 0.9742 |

## Cost sensitivity

| Slippage per traded side | Equal-exposure NAV | Inverse-vol NAV |
|---:|---:|---:|
| 0.0 bp (+ 8 bp fee) | 17.21 | 27.76 |
| 2.5 bp (+ 8 bp fee) | 16.19 | 26.31 |
| 5.0 bp (+ 8 bp fee) | 15.18 | 24.85 |
| 10.0 bp (+ 8 bp fee) | 13.14 | 21.94 |

**Strategy rule revision:** The next normal daily decision will use Sortino-first queues plus side-specific above-average projected funding income and the existing 1.5x round-trip cost-coverage floor. Existing positions and the daily watermark were preserved during this code revision.

## Latest signal diagnostics

- Signal-ready contracts: 975
- Long / short selections: 1 / 1
- Excluded for candle readiness/errors: 98
- Funding candidates examined (long / short): 975 / 975
- Selected long / short funding-rate snapshots: -0.002308 / 0.000866
- Selected long / short projected settlement counts: 6 / 6
- Selected long / short projected funding returns: 138.5 / 52.0 bp
- Side-average projected funding income (long / short): 16.5 / 6.4 bp
- Directionally favorable funding-income samples (long / short): 145 / 558
- Funding round-trip cost / minimum coverage hurdle: 26.0 / 39.0 bp (1.5x)
- Selected long / short cost coverage: 5.33x / 2.00x
- Daily funding-filtered ranking: scan the full signal-ready universe in ordinary price-only Sortino order (highest first for longs, lowest first for shorts); choose the first candidate with side-favorable funding, projected side income strictly above the mean of fresh/in-window favorable opportunities on that side, and projected carry >=1.5x round-trip costs; no Sortino sign cutoff and funding never reorders ranks
- Selected long / short contracts: ['BANANA_USDT'] / ['DOS_USDT']
- Inverse-volatility common leverage multiplier: 0.974163x
- Equal-path 60-day portfolio return stdev target: 0.08153829
- Inverse-volatility 60-day stdev before common leverage: 0.08370084
- Inverse-volatility 60-day stdev after common leverage: 0.08153829
- Absolute risk-match error: 0.000000%

## Equity curves

### Equal exposure

![Equal-exposure equity and drawdown](equal_exposure_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 15.2146 |
| Short entry notional (USDT) | 15.2146 |
| Net entry exposure (USDT) | 0.0000 |
| Gross entry exposure (USDT) | 30.4292 |
| Gross entry exposure / initial NAV | 2.0000x |
| Net target weight / initial NAV | 0.0000x |
| Largest position (USDT / % NAV) | 15.2146 / 100.0000% |
| Average position entry notional (USDT) | 15.2146 |

#### Trade history

Ledger totals for this path: **2 open**, **604 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-31T01:50:44Z | 2027-01-01T03:00:28Z | FTNTSTOCK_USDT | long | CLOSED | 216.64 | 17.7930 | 213.29 | -0.2687 |
| 2026-12-31T01:50:44Z | 2027-01-01T03:00:28Z | TRUTH_USDT | short | CLOSED | 0.00423 | 17.7930 | 0.004776 | -2.3097 |
| 2027-01-01T03:00:28Z | — | BANANA_USDT | long | OPEN | 5.264 | 15.2146 | — | — |
| 2027-01-01T03:00:28Z | — | DOS_USDT | short | OPEN | 0.05613 | 15.2146 | — | — |
| 2026-12-30T00:36:20Z | 2026-12-31T01:50:44Z | EBAYSTOCK_USDT | short | CLOSED | 98.63 | 21.3881 | 95.6 | 0.5961 |
| 2026-12-30T00:36:20Z | 2026-12-31T01:50:44Z | ICNT_USDT | long | CLOSED | 0.3628 | 21.3881 | 0.2853 | -4.1912 |
| 2026-12-29T03:43:13Z | 2026-12-30T00:36:20Z | CRMLSTOCK_USDT | short | CLOSED | 3.61 | 25.6497 | 4.316 | -5.1006 |
| 2026-12-29T03:43:13Z | 2026-12-30T00:36:20Z | DIA_USDT | long | CLOSED | 0.1491 | 25.6497 | 0.1513 | 0.8390 |
| 2026-12-28T02:48:55Z | 2026-12-29T03:43:13Z | CRMLSTOCK_USDT | short | CLOSED | 3.299 | 28.4480 | 3.61 | -2.6001 |
| 2026-12-28T02:48:55Z | 2026-12-29T03:43:13Z | MASTOCK_USDT | long | CLOSED | 683.78 | 28.4480 | 679.2 | -0.1982 |
| 2026-12-27T01:44:31Z | 2026-12-28T02:48:55Z | DIA_USDT | long | CLOSED | 0.1596 | 28.8432 | 0.1446 | -2.2679 |
| 2026-12-27T01:44:31Z | 2026-12-28T02:48:55Z | DOS_USDT | short | CLOSED | 0.05747 | 28.8432 | 0.05356 | 1.8727 |
| 2026-12-26T00:38:30Z | 2026-12-27T01:44:31Z | AT_USDT | long | CLOSED | 0.06004 | 32.0819 | 0.05158 | -4.4673 |
| 2026-12-26T00:38:30Z | 2026-12-27T01:44:31Z | RECALL_USDT | short | CLOSED | 0.01679 | 32.0819 | 0.01607 | 1.2287 |
| 2026-12-25T01:05:35Z | 2026-12-26T00:38:30Z | DIA_USDT | long | CLOSED | 0.1638 | 36.4008 | 0.1528 | -1.4716 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

### Risk-matched inverse volatility

![Risk-matched inverse-volatility equity and drawdown](inverse_volatility_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 22.1301 |
| Short entry notional (USDT) | 26.4133 |
| Net entry exposure (USDT) | -4.2832 |
| Gross entry exposure (USDT) | 48.5434 |
| Gross entry exposure / initial NAV | 1.9483x |
| Net target weight / initial NAV | -0.1719x |
| Largest position (USDT / % NAV) | 26.4133 / 106.0118% |
| Average position entry notional (USDT) | 24.2717 |

#### Trade history

Ledger totals for this path: **2 open**, **604 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-31T01:50:44Z | 2027-01-01T03:00:28Z | FTNTSTOCK_USDT | long | CLOSED | 216.64 | 58.7314 | 213.29 | -0.8869 |
| 2027-01-01T03:00:28Z | — | DOS_USDT | short | OPEN | 0.05613 | 26.4133 | — | — |
| 2027-01-01T03:00:28Z | — | BANANA_USDT | long | OPEN | 5.264 | 22.1301 | — | — |
| 2026-12-31T01:50:44Z | 2027-01-01T03:00:28Z | TRUTH_USDT | short | CLOSED | 0.00423 | 19.8662 | 0.004776 | -2.5788 |
| 2026-12-30T00:36:20Z | 2026-12-31T01:50:44Z | EBAYSTOCK_USDT | short | CLOSED | 98.63 | 170.6012 | 95.6 | 4.7546 |
| 2026-12-30T00:36:20Z | 2026-12-31T01:50:44Z | ICNT_USDT | long | CLOSED | 0.3628 | 17.3305 | 0.2853 | -3.3961 |
| 2026-12-29T03:43:13Z | 2026-12-30T00:36:20Z | CRMLSTOCK_USDT | short | CLOSED | 3.61 | 57.4776 | 4.316 | -11.4298 |
| 2026-12-29T03:43:13Z | 2026-12-30T00:36:20Z | DIA_USDT | long | CLOSED | 0.1491 | 28.3190 | 0.1513 | 0.9263 |
| 2026-12-28T02:48:55Z | 2026-12-29T03:43:13Z | MASTOCK_USDT | long | CLOSED | 683.78 | 183.5651 | 679.2 | -1.2790 |
| 2026-12-28T02:48:55Z | 2026-12-29T03:43:13Z | CRMLSTOCK_USDT | short | CLOSED | 3.299 | 23.3638 | 3.61 | -2.1354 |
| 2026-12-27T01:44:31Z | 2026-12-28T02:48:55Z | DOS_USDT | short | CLOSED | 0.05747 | 56.0164 | 0.05356 | 3.6370 |
| 2026-12-27T01:44:31Z | 2026-12-28T02:48:55Z | DIA_USDT | long | CLOSED | 0.1596 | 26.5973 | 0.1446 | -2.0913 |
| 2026-12-26T00:38:30Z | 2026-12-27T01:44:31Z | RECALL_USDT | short | CLOSED | 0.01679 | 178.5833 | 0.01607 | 6.8395 |
| 2026-12-26T00:38:30Z | 2026-12-27T01:44:31Z | AT_USDT | long | CLOSED | 0.06004 | 24.2081 | 0.05158 | -3.3709 |
| 2026-12-25T01:05:35Z | 2026-12-26T00:38:30Z | PEAQ_USDT | short | CLOSED | 0.01698 | 80.3099 | 0.01828 | -6.2819 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

## Interpretation boundary

This is a forward paper shadow book, not real exchange execution. Positions use fractional theoretical units and are not lot-size, depth, fill, margin, liquidation or capacity validated. Holdings change on the first scheduled five-minute workflow after each completed MEXC Day1 candle, or once through the explicit operator-authorized push marker; other events only mark the open book. Sortino uses historical price returns only and alone establishes candidate queue priority (highest first for longs, lowest first for shorts, with no score-sign cutoff). Funding is a later eligibility filter: intended-side projected income must be strictly above the mean of fresh, in-window, directionally favourable opportunities on that side and independently cover at least 1.5x estimated round-trip trading friction (26 bp base friction, 39 bp minimum projected carry). The projection assumes the current rate remains unchanged for subsequent settlements; funding is dynamic and future settlement rates can differ. These thresholds are eligibility screens, not guaranteed returns. Actual forward funding cash flow is reconciled from observed settlements using an entry-notional proxy. Fees/slippage are accounted separately (8 bp fee plus the selected slippage sensitivity per traded side). Five-minute Actions polling is best-effort. No live orders or account access are used.

See [README.md](README.md), [docs/PLAN.md](docs/PLAN.md) and [docs/STRATEGY.md](docs/STRATEGY.md).
