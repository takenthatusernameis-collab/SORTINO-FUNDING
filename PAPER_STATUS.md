# Sortino Funding — Forward Paper Status

**Status:** DAILY_DECISION_COMPLETE

**Last public-data cycle:** 2026-12-23T02:57:42Z
**Forward activation / first execution:** 2026-12-14T21:37:37Z
**Last daily signal boundary:** 2026-12-23T00:00:00Z
**Last completed daily candle open:** 2026-12-22T00:00:00Z
**Last paper execution:** 2026-12-23T02:57:40Z
**Daily signal-to-execution delay:** 2.96 hours
**Last processed daily close:** 2026-12-23T00:00:00Z
**Portfolio decision trigger:** first scheduled five-minute workflow after a completed MEXC Day1 close; one-time operator-authorized push overrides are explicitly recorded
**Marking:** COMPLETE

## Strategy

Calculate zero-target annualized Sortino from 60 completed daily price-only returns. Rank the long pool by highest Sortino and the short pool by lowest ordinary-return Sortino. A long requires negative current funding and a short requires positive current funding. The current funding rate is projected across the remaining contract-specific settlements through five minutes after the next daily close, less the exit safety buffer, reflecting the first scheduled rebalance poll; projected carry must be at least 1.5x the estimated entry-plus-exit friction. With the base 8 bp fee and 5 bp slippage per action, round-trip friction is 26 bp and the minimum projected funding return is 39 bp per daily holding window. This uses the current rate as a constant-rate scenario, not a guarantee of future settlements. Funding is not an input to Sortino; actual observed settlements are separately reconciled into P&L. Exactly one USDT perpetual is held per side. The daily decision is normally taken by the first scheduled five-minute workflow after a completed MEXC Day1 candle; a single explicitly authorized push may trigger the same decision using the latest completed candle and actual execution marks. The inverse-volatility pair uses the same contracts, inverse 30-day price volatility and a common multiplier to match the equal path's trailing 60-day price-return volatility.

## Portfolio paths

| Metric | Equal exposure | Risk-matched inverse volatility |
|---|---:|---:|
| Current marked NAV (USDT) | 40.27 | 44.24 |
| Return since activation | -59.73 | -55.76 |
| Realized price P&L (USDT) | -93.42 | -80.72 |
| Realized funding cash flow (USDT) | 37.64 | 29.59 |
| Estimated costs (USDT) | 3.95 | 4.63 |
| Cumulative traded notional (USDT) | 3042.10 | 3562.50 |
| Maximum marked drawdown | -75.94% | -70.65% |
| Open shadow positions | 2 | 2 |
| Gross exposure multiple (x) | 2.00 | 2.57 |
| Risk-match multiplier | 1.0000 | 1.2834 |

## Cost sensitivity

| Slippage per traded side | Equal-exposure NAV | Inverse-vol NAV |
|---:|---:|---:|
| 0.0 bp (+ 8 bp fee) | 41.79 | 46.02 |
| 2.5 bp (+ 8 bp fee) | 41.03 | 45.13 |
| 5.0 bp (+ 8 bp fee) | 40.27 | 44.24 |
| 10.0 bp (+ 8 bp fee) | 38.75 | 42.46 |

**Strategy rule revision:** The next normal daily decision will use Sortino-first queues plus side-specific above-average projected funding income and the existing 1.5x round-trip cost-coverage floor. Existing positions and the daily watermark were preserved during this code revision.

## Latest signal diagnostics

- Signal-ready contracts: 961
- Long / short selections: 1 / 1
- Excluded for candle readiness/errors: 113
- Funding candidates examined (long / short): 961 / 961
- Selected long / short funding-rate snapshots: -0.000926 / 0.004658
- Selected long / short projected settlement counts: 6 / 6
- Selected long / short projected funding returns: 55.6 / 279.5 bp
- Side-average projected funding income (long / short): 20.9 / 6.2 bp
- Directionally favorable funding-income samples (long / short): 210 / 521
- Funding round-trip cost / minimum coverage hurdle: 26.0 / 39.0 bp (1.5x)
- Selected long / short cost coverage: 2.14x / 10.75x
- Daily funding-filtered ranking: scan the full signal-ready universe in ordinary price-only Sortino order (highest first for longs, lowest first for shorts); choose the first candidate with side-favorable funding, projected side income strictly above the mean of fresh/in-window favorable opportunities on that side, and projected carry >=1.5x round-trip costs; no Sortino sign cutoff and funding never reorders ranks
- Selected long / short contracts: ['EDEN_USDT'] / ['HEI_USDT']
- Inverse-volatility common leverage multiplier: 1.283372x
- Equal-path 60-day portfolio return stdev target: 0.20904343
- Inverse-volatility 60-day stdev before common leverage: 0.16288605
- Inverse-volatility 60-day stdev after common leverage: 0.20904343
- Absolute risk-match error: 0.000000%

## Equity curves

### Equal exposure

![Equal-exposure equity and drawdown](equal_exposure_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 40.3715 |
| Short entry notional (USDT) | 40.3715 |
| Net entry exposure (USDT) | 0.0000 |
| Gross entry exposure (USDT) | 80.7430 |
| Gross entry exposure / initial NAV | 2.0000x |
| Net target weight / initial NAV | 0.0000x |
| Largest position (USDT / % NAV) | 40.3715 / 100.0000% |
| Average position entry notional (USDT) | 40.3715 |

#### Trade history

Ledger totals for this path: **2 open**, **586 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-22T03:51:35Z | 2026-12-23T02:57:40Z | H_USDT | short | CLOSED | 0.00409 | 47.6927 | 0.004146 | -0.6757 |
| 2026-12-22T03:51:35Z | 2026-12-23T02:57:40Z | INIT_USDT | long | CLOSED | 0.219 | 47.6927 | 0.17388 | -6.6455 |
| 2026-12-23T02:57:40Z | — | EDEN_USDT | long | OPEN | 0.06115 | 40.3715 | — | — |
| 2026-12-23T02:57:40Z | — | HEI_USDT | short | OPEN | 0.00987 | 40.3715 | — | — |
| 2026-12-21T00:53:31Z | 2026-12-22T03:51:35Z | BTW_USDT | long | CLOSED | 1.753 | 53.9597 | 1.4764 | -4.0867 |
| 2026-12-21T00:53:31Z | 2026-12-22T03:51:35Z | SQD_USDT | short | CLOSED | 0.00914 | 53.9597 | 0.00949 | -2.1804 |
| 2026-12-20T02:10:44Z | 2026-12-21T00:53:31Z | BTW_USDT | long | CLOSED | 3.2009 | 85.8932 | 1.753 | -32.6108 |
| 2026-12-20T02:10:44Z | 2026-12-21T00:53:31Z | PLAY_USDT | short | CLOSED | 0.00568 | 85.8932 | 0.005632 | 0.6774 |
| 2026-12-19T01:48:41Z | 2026-12-20T02:10:44Z | HEI_USDT | short | CLOSED | 0.02045 | 91.4657 | 0.01856 | 8.4373 |
| 2026-12-19T01:48:41Z | 2026-12-20T02:10:44Z | O_USDT | long | CLOSED | 0.7011 | 91.4657 | 0.5191 | -14.0099 |
| 2026-12-18T01:55:50Z | 2026-12-19T01:48:41Z | BTW_USDT | long | CLOSED | 3.3589 | 85.2447 | 3.5446 | 7.5142 |
| 2026-12-18T01:55:50Z | 2026-12-19T01:48:41Z | CYS_USDT | short | CLOSED | 0.03664 | 85.2447 | 0.03723 | -1.2932 |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | BTW_USDT | long | CLOSED | 3.6301 | 91.4503 | 3.3589 | -2.9034 |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | THE_USDT | short | CLOSED | 0.02045 | 91.4503 | 0.02116 | -3.3022 |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BOTSTOCK_USDT | short | CLOSED | 17.67 | 104.8072 | 19.47 | -10.9628 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

### Risk-matched inverse volatility

![Risk-matched inverse-volatility equity and drawdown](inverse_volatility_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 33.8412 |
| Short entry notional (USDT) | 80.0897 |
| Net entry exposure (USDT) | -46.2485 |
| Gross entry exposure (USDT) | 113.9309 |
| Gross entry exposure / initial NAV | 2.5667x |
| Net target weight / initial NAV | -1.0419x |
| Largest position (USDT / % NAV) | 80.0897 / 180.4337% |
| Average position entry notional (USDT) | 56.9655 |

#### Trade history

Ledger totals for this path: **2 open**, **586 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-23T02:57:40Z | — | HEI_USDT | short | OPEN | 0.00987 | 80.0897 | — | — |
| 2026-12-22T03:51:35Z | 2026-12-23T02:57:40Z | H_USDT | short | CLOSED | 0.00409 | 74.9917 | 0.004146 | -1.0625 |
| 2026-12-22T03:51:35Z | 2026-12-23T02:57:40Z | INIT_USDT | long | CLOSED | 0.219 | 42.1230 | 0.17388 | -5.8694 |
| 2026-12-23T02:57:40Z | — | EDEN_USDT | long | OPEN | 0.06115 | 33.8412 | — | — |
| 2026-12-21T00:53:31Z | 2026-12-22T03:51:35Z | SQD_USDT | short | CLOSED | 0.00914 | 111.2775 | 0.00949 | -4.4964 |
| 2026-12-21T00:53:31Z | 2026-12-22T03:51:35Z | BTW_USDT | long | CLOSED | 1.753 | 45.9872 | 1.4764 | -3.4829 |
| 2026-12-20T02:10:44Z | 2026-12-21T00:53:31Z | PLAY_USDT | short | CLOSED | 0.00568 | 132.2691 | 0.005632 | 1.0432 |
| 2026-12-20T02:10:44Z | 2026-12-21T00:53:31Z | BTW_USDT | long | CLOSED | 3.2009 | 41.0944 | 1.753 | -15.6022 |
| 2026-12-19T01:48:41Z | 2026-12-20T02:10:44Z | HEI_USDT | short | CLOSED | 0.02045 | 110.7533 | 0.01856 | 10.2165 |
| 2026-12-19T01:48:41Z | 2026-12-20T02:10:44Z | O_USDT | long | CLOSED | 0.7011 | 54.0882 | 0.5191 | -8.2847 |
| 2026-12-18T01:55:50Z | 2026-12-19T01:48:41Z | CYS_USDT | short | CLOSED | 0.03664 | 89.9888 | 0.03723 | -1.3652 |
| 2026-12-18T01:55:50Z | 2026-12-19T01:48:41Z | BTW_USDT | long | CLOSED | 3.3589 | 60.4756 | 3.5446 | 5.3309 |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | THE_USDT | short | CLOSED | 0.02045 | 153.1040 | 0.02116 | -5.5284 |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | BTW_USDT | long | CLOSED | 3.6301 | 59.4016 | 3.3589 | -1.8859 |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BOTSTOCK_USDT | short | CLOSED | 17.67 | 261.1232 | 19.47 | -27.3135 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

## Interpretation boundary

This is a forward paper shadow book, not real exchange execution. Positions use fractional theoretical units and are not lot-size, depth, fill, margin, liquidation or capacity validated. Holdings change on the first scheduled five-minute workflow after each completed MEXC Day1 candle, or once through the explicit operator-authorized push marker; other events only mark the open book. Sortino uses historical price returns only and alone establishes candidate queue priority (highest first for longs, lowest first for shorts, with no score-sign cutoff). Funding is a later eligibility filter: intended-side projected income must be strictly above the mean of fresh, in-window, directionally favourable opportunities on that side and independently cover at least 1.5x estimated round-trip trading friction (26 bp base friction, 39 bp minimum projected carry). The projection assumes the current rate remains unchanged for subsequent settlements; funding is dynamic and future settlement rates can differ. These thresholds are eligibility screens, not guaranteed returns. Actual forward funding cash flow is reconciled from observed settlements using an entry-notional proxy. Fees/slippage are accounted separately (8 bp fee plus the selected slippage sensitivity per traded side). Five-minute Actions polling is best-effort. No live orders or account access are used.

See [README.md](README.md), [docs/PLAN.md](docs/PLAN.md) and [docs/STRATEGY.md](docs/STRATEGY.md).
