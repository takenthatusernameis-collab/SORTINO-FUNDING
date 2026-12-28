# Sortino Funding — Forward Paper Status

**Status:** DAILY_DECISION_COMPLETE

**Last public-data cycle:** 2026-12-28T02:48:57Z
**Forward activation / first execution:** 2026-12-14T21:37:37Z
**Last daily signal boundary:** 2026-12-28T00:00:00Z
**Last completed daily candle open:** 2026-12-27T00:00:00Z
**Last paper execution:** 2026-12-28T02:48:55Z
**Daily signal-to-execution delay:** 2.82 hours
**Last processed daily close:** 2026-12-28T00:00:00Z
**Portfolio decision trigger:** first scheduled five-minute workflow after a completed MEXC Day1 close; one-time operator-authorized push overrides are explicitly recorded
**Marking:** COMPLETE

## Strategy

Calculate zero-target annualized Sortino from 60 completed daily price-only returns. Rank the long pool by highest Sortino and the short pool by lowest ordinary-return Sortino. A long requires negative current funding and a short requires positive current funding. The current funding rate is projected across the remaining contract-specific settlements through five minutes after the next daily close, less the exit safety buffer, reflecting the first scheduled rebalance poll; projected carry must be at least 1.5x the estimated entry-plus-exit friction. With the base 8 bp fee and 5 bp slippage per action, round-trip friction is 26 bp and the minimum projected funding return is 39 bp per daily holding window. This uses the current rate as a constant-rate scenario, not a guarantee of future settlements. Funding is not an input to Sortino; actual observed settlements are separately reconciled into P&L. Exactly one USDT perpetual is held per side. The daily decision is normally taken by the first scheduled five-minute workflow after a completed MEXC Day1 candle; a single explicitly authorized push may trigger the same decision using the latest completed candle and actual execution marks. The inverse-volatility pair uses the same contracts, inverse 30-day price volatility and a common multiplier to match the equal path's trailing 60-day price-return volatility.

## Portfolio paths

| Metric | Equal exposure | Risk-matched inverse volatility |
|---|---:|---:|
| Current marked NAV (USDT) | 28.37 | 40.67 |
| Return since activation | -71.63 | -59.33 |
| Realized price P&L (USDT) | -108.01 | -86.51 |
| Realized funding cash flow (USDT) | 41.22 | 33.49 |
| Estimated costs (USDT) | 4.84 | 6.32 |
| Cumulative traded notional (USDT) | 3726.33 | 4859.13 |
| Maximum marked drawdown | -78.33% | -90.16% |
| Open shadow positions | 2 | 2 |
| Gross exposure multiple (x) | 2.00 | 5.05 |
| Risk-match multiplier | 1.0000 | 2.5272 |

## Cost sensitivity

| Slippage per traded side | Equal-exposure NAV | Inverse-vol NAV |
|---:|---:|---:|
| 0.0 bp (+ 8 bp fee) | 30.24 | 43.10 |
| 2.5 bp (+ 8 bp fee) | 29.31 | 41.89 |
| 5.0 bp (+ 8 bp fee) | 28.37 | 40.67 |
| 10.0 bp (+ 8 bp fee) | 26.51 | 38.24 |

**Strategy rule revision:** The next normal daily decision will use Sortino-first queues plus side-specific above-average projected funding income and the existing 1.5x round-trip cost-coverage floor. Existing positions and the daily watermark were preserved during this code revision.

## Latest signal diagnostics

- Signal-ready contracts: 968
- Long / short selections: 1 / 1
- Excluded for candle readiness/errors: 105
- Funding candidates examined (long / short): 968 / 968
- Selected long / short funding-rate snapshots: -0.002242 / 0.003157
- Selected long / short projected settlement counts: 3 / 3
- Selected long / short projected funding returns: 67.3 / 94.7 bp
- Side-average projected funding income (long / short): 23.9 / 5.3 bp
- Directionally favorable funding-income samples (long / short): 257 / 436
- Funding round-trip cost / minimum coverage hurdle: 26.0 / 39.0 bp (1.5x)
- Selected long / short cost coverage: 2.59x / 3.64x
- Daily funding-filtered ranking: scan the full signal-ready universe in ordinary price-only Sortino order (highest first for longs, lowest first for shorts); choose the first candidate with side-favorable funding, projected side income strictly above the mean of fresh/in-window favorable opportunities on that side, and projected carry >=1.5x round-trip costs; no Sortino sign cutoff and funding never reorders ranks
- Selected long / short contracts: ['MASTOCK_USDT'] / ['CRMLSTOCK_USDT']
- Inverse-volatility common leverage multiplier: 2.527191x
- Equal-path 60-day portfolio return stdev target: 0.05667368
- Inverse-volatility 60-day stdev before common leverage: 0.02242557
- Inverse-volatility 60-day stdev after common leverage: 0.05667368
- Absolute risk-match error: 0.000000%

## Equity curves

### Equal exposure

![Equal-exposure equity and drawdown](equal_exposure_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 28.4480 |
| Short entry notional (USDT) | 28.4480 |
| Net entry exposure (USDT) | 0.0000 |
| Gross entry exposure (USDT) | 56.8961 |
| Gross entry exposure / initial NAV | 2.0000x |
| Net target weight / initial NAV | 0.0000x |
| Largest position (USDT / % NAV) | 28.4480 / 100.0000% |
| Average position entry notional (USDT) | 28.4480 |

#### Trade history

Ledger totals for this path: **2 open**, **596 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-27T01:44:31Z | 2026-12-28T02:48:55Z | DIA_USDT | long | CLOSED | 0.1596 | 28.8432 | 0.1446 | -2.2679 |
| 2026-12-27T01:44:31Z | 2026-12-28T02:48:55Z | DOS_USDT | short | CLOSED | 0.05747 | 28.8432 | 0.05356 | 1.8727 |
| 2026-12-28T02:48:55Z | — | CRMLSTOCK_USDT | short | OPEN | 3.299 | 28.4480 | — | — |
| 2026-12-28T02:48:55Z | — | MASTOCK_USDT | long | OPEN | 683.78 | 28.4480 | — | — |
| 2026-12-26T00:38:30Z | 2026-12-27T01:44:31Z | AT_USDT | long | CLOSED | 0.06004 | 32.0819 | 0.05158 | -4.4673 |
| 2026-12-26T00:38:30Z | 2026-12-27T01:44:31Z | RECALL_USDT | short | CLOSED | 0.01679 | 32.0819 | 0.01607 | 1.2287 |
| 2026-12-25T01:05:35Z | 2026-12-26T00:38:30Z | DIA_USDT | long | CLOSED | 0.1638 | 36.4008 | 0.1528 | -1.4716 |
| 2026-12-25T01:05:35Z | 2026-12-26T00:38:30Z | PEAQ_USDT | short | CLOSED | 0.01698 | 36.4008 | 0.01828 | -2.8473 |
| 2026-12-24T02:00:45Z | 2026-12-25T01:05:35Z | CYS_USDT | short | CLOSED | 0.03855 | 42.4033 | 0.04324 | -5.1875 |
| 2026-12-24T02:00:45Z | 2026-12-25T01:05:35Z | NVD_USDT | long | CLOSED | 4.768 | 42.4033 | 4.578 | -0.8150 |
| 2026-12-23T02:57:40Z | 2026-12-24T02:00:45Z | EDEN_USDT | long | CLOSED | 0.06115 | 40.3715 | 0.05798 | -2.0809 |
| 2026-12-23T02:57:40Z | 2026-12-24T02:00:45Z | HEI_USDT | short | CLOSED | 0.00987 | 40.3715 | 0.00902 | 4.1127 |
| 2026-12-22T03:51:35Z | 2026-12-23T02:57:40Z | H_USDT | short | CLOSED | 0.00409 | 47.6927 | 0.004146 | -0.6757 |
| 2026-12-22T03:51:35Z | 2026-12-23T02:57:40Z | INIT_USDT | long | CLOSED | 0.219 | 47.6927 | 0.17388 | -6.6455 |
| 2026-12-21T00:53:31Z | 2026-12-22T03:51:35Z | BTW_USDT | long | CLOSED | 1.753 | 53.9597 | 1.4764 | -4.0867 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

### Risk-matched inverse volatility

![Risk-matched inverse-volatility equity and drawdown](inverse_volatility_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 183.5651 |
| Short entry notional (USDT) | 23.3638 |
| Net entry exposure (USDT) | 160.2013 |
| Gross entry exposure (USDT) | 206.9289 |
| Gross entry exposure / initial NAV | 5.0544x |
| Net target weight / initial NAV | 3.9130x |
| Largest position (USDT / % NAV) | 183.5651 / 448.3705% |
| Average position entry notional (USDT) | 103.4644 |

#### Trade history

Ledger totals for this path: **2 open**, **596 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-28T02:48:55Z | — | MASTOCK_USDT | long | OPEN | 683.78 | 183.5651 | — | — |
| 2026-12-27T01:44:31Z | 2026-12-28T02:48:55Z | DOS_USDT | short | CLOSED | 0.05747 | 56.0164 | 0.05356 | 3.6370 |
| 2026-12-27T01:44:31Z | 2026-12-28T02:48:55Z | DIA_USDT | long | CLOSED | 0.1596 | 26.5973 | 0.1446 | -2.0913 |
| 2026-12-28T02:48:55Z | — | CRMLSTOCK_USDT | short | OPEN | 3.299 | 23.3638 | — | — |
| 2026-12-26T00:38:30Z | 2026-12-27T01:44:31Z | RECALL_USDT | short | CLOSED | 0.01679 | 178.5833 | 0.01607 | 6.8395 |
| 2026-12-26T00:38:30Z | 2026-12-27T01:44:31Z | AT_USDT | long | CLOSED | 0.06004 | 24.2081 | 0.05158 | -3.3709 |
| 2026-12-25T01:05:35Z | 2026-12-26T00:38:30Z | PEAQ_USDT | short | CLOSED | 0.01698 | 80.3099 | 0.01828 | -6.2819 |
| 2026-12-25T01:05:35Z | 2026-12-26T00:38:30Z | DIA_USDT | long | CLOSED | 0.1638 | 28.8317 | 0.1528 | -1.1656 |
| 2026-12-24T02:00:45Z | 2026-12-25T01:05:35Z | CYS_USDT | short | CLOSED | 0.03855 | 53.0236 | 0.04324 | -6.4867 |
| 2026-12-24T02:00:45Z | 2026-12-25T01:05:35Z | NVD_USDT | long | CLOSED | 4.768 | 48.9748 | 4.578 | -0.9414 |
| 2026-12-23T02:57:40Z | 2026-12-24T02:00:45Z | HEI_USDT | short | CLOSED | 0.00987 | 80.0897 | 0.00902 | 8.1588 |
| 2026-12-23T02:57:40Z | 2026-12-24T02:00:45Z | EDEN_USDT | long | CLOSED | 0.06115 | 33.8412 | 0.05798 | -1.7443 |
| 2026-12-22T03:51:35Z | 2026-12-23T02:57:40Z | H_USDT | short | CLOSED | 0.00409 | 74.9917 | 0.004146 | -1.0625 |
| 2026-12-22T03:51:35Z | 2026-12-23T02:57:40Z | INIT_USDT | long | CLOSED | 0.219 | 42.1230 | 0.17388 | -5.8694 |
| 2026-12-21T00:53:31Z | 2026-12-22T03:51:35Z | SQD_USDT | short | CLOSED | 0.00914 | 111.2775 | 0.00949 | -4.4964 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

## Interpretation boundary

This is a forward paper shadow book, not real exchange execution. Positions use fractional theoretical units and are not lot-size, depth, fill, margin, liquidation or capacity validated. Holdings change on the first scheduled five-minute workflow after each completed MEXC Day1 candle, or once through the explicit operator-authorized push marker; other events only mark the open book. Sortino uses historical price returns only and alone establishes candidate queue priority (highest first for longs, lowest first for shorts, with no score-sign cutoff). Funding is a later eligibility filter: intended-side projected income must be strictly above the mean of fresh, in-window, directionally favourable opportunities on that side and independently cover at least 1.5x estimated round-trip trading friction (26 bp base friction, 39 bp minimum projected carry). The projection assumes the current rate remains unchanged for subsequent settlements; funding is dynamic and future settlement rates can differ. These thresholds are eligibility screens, not guaranteed returns. Actual forward funding cash flow is reconciled from observed settlements using an entry-notional proxy. Fees/slippage are accounted separately (8 bp fee plus the selected slippage sensitivity per traded side). Five-minute Actions polling is best-effort. No live orders or account access are used.

See [README.md](README.md), [docs/PLAN.md](docs/PLAN.md) and [docs/STRATEGY.md](docs/STRATEGY.md).
