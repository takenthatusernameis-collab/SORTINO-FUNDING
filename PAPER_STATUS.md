# Sortino Funding — Forward Paper Status

**Status:** DAILY_DECISION_COMPLETE

**Last public-data cycle:** 2026-12-20T02:10:45Z
**Forward activation / first execution:** 2026-12-14T21:37:37Z
**Last daily signal boundary:** 2026-12-20T00:00:00Z
**Last completed daily candle open:** 2026-12-19T00:00:00Z
**Last paper execution:** 2026-12-20T02:10:44Z
**Daily signal-to-execution delay:** 2.18 hours
**Last processed daily close:** 2026-12-20T00:00:00Z
**Portfolio decision trigger:** first scheduled five-minute workflow after a completed MEXC Day1 close; one-time operator-authorized push overrides are explicitly recorded
**Marking:** COMPLETE

## Strategy

Calculate zero-target annualized Sortino from 60 completed daily price-only returns. Rank the long pool by highest Sortino and the short pool by lowest ordinary-return Sortino. A long requires negative current funding and a short requires positive current funding. The current funding rate is projected across the remaining contract-specific settlements through five minutes after the next daily close, less the exit safety buffer, reflecting the first scheduled rebalance poll; projected carry must be at least 1.5x the estimated entry-plus-exit friction. With the base 8 bp fee and 5 bp slippage per action, round-trip friction is 26 bp and the minimum projected funding return is 39 bp per daily holding window. This uses the current rate as a constant-rate scenario, not a guarantee of future settlements. Funding is not an input to Sortino; actual observed settlements are separately reconciled into P&L. Exactly one USDT perpetual is held per side. The daily decision is normally taken by the first scheduled five-minute workflow after a completed MEXC Day1 candle; a single explicitly authorized push may trigger the same decision using the latest completed candle and actual execution marks. The inverse-volatility pair uses the same contracts, inverse 30-day price volatility and a common multiplier to match the equal path's trailing 60-day price-return volatility.

## Portfolio paths

| Metric | Equal exposure | Risk-matched inverse volatility |
|---|---:|---:|
| Current marked NAV (USDT) | 85.67 | 73.63 |
| Return since activation | -14.33 | -26.37 |
| Realized price P&L (USDT) | -34.23 | -42.03 |
| Realized funding cash flow (USDT) | 23.07 | 19.24 |
| Estimated costs (USDT) | 3.17 | 3.58 |
| Cumulative traded notional (USDT) | 2438.16 | 2756.80 |
| Maximum marked drawdown | -27.95% | -39.87% |
| Open shadow positions | 2 | 2 |
| Gross exposure multiple (x) | 2.00 | 2.35 |
| Risk-match multiplier | 1.0000 | 1.1736 |

## Cost sensitivity

| Slippage per traded side | Equal-exposure NAV | Inverse-vol NAV |
|---:|---:|---:|
| 0.0 bp (+ 8 bp fee) | 86.89 | 75.01 |
| 2.5 bp (+ 8 bp fee) | 86.28 | 74.32 |
| 5.0 bp (+ 8 bp fee) | 85.67 | 73.63 |
| 10.0 bp (+ 8 bp fee) | 84.45 | 72.25 |

**Strategy rule revision:** The next normal daily decision will use Sortino-first queues plus side-specific above-average projected funding income and the existing 1.5x round-trip cost-coverage floor. Existing positions and the daily watermark were preserved during this code revision.

## Latest signal diagnostics

- Signal-ready contracts: 956
- Long / short selections: 1 / 1
- Excluded for candle readiness/errors: 134
- Funding candidates examined (long / short): 956 / 956
- Selected long / short funding-rate snapshots: -0.002205 / 0.000833
- Selected long / short projected settlement counts: 22 / 6
- Selected long / short projected funding returns: 485.1 / 50.0 bp
- Side-average projected funding income (long / short): 24.3 / 6.3 bp
- Directionally favorable funding-income samples (long / short): 156 / 486
- Funding round-trip cost / minimum coverage hurdle: 26.0 / 39.0 bp (1.5x)
- Selected long / short cost coverage: 18.66x / 1.92x
- Daily funding-filtered ranking: scan the full signal-ready universe in ordinary price-only Sortino order (highest first for longs, lowest first for shorts); choose the first candidate with side-favorable funding, projected side income strictly above the mean of fresh/in-window favorable opportunities on that side, and projected carry >=1.5x round-trip costs; no Sortino sign cutoff and funding never reorders ranks
- Selected long / short contracts: ['BTW_USDT'] / ['PLAY_USDT']
- Inverse-volatility common leverage multiplier: 1.173634x
- Equal-path 60-day portfolio return stdev target: 0.20196978
- Inverse-volatility 60-day stdev before common leverage: 0.17208922
- Inverse-volatility 60-day stdev after common leverage: 0.20196978
- Absolute risk-match error: 0.000000%

## Equity curves

### Equal exposure

![Equal-exposure equity and drawdown](equal_exposure_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 85.8932 |
| Short entry notional (USDT) | 85.8932 |
| Net entry exposure (USDT) | 0.0000 |
| Gross entry exposure (USDT) | 171.7863 |
| Gross entry exposure / initial NAV | 2.0000x |
| Net target weight / initial NAV | 0.0000x |
| Largest position (USDT / % NAV) | 85.8932 / 100.0000% |
| Average position entry notional (USDT) | 85.8932 |

#### Trade history

Ledger totals for this path: **2 open**, **580 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-19T01:48:41Z | 2026-12-20T02:10:44Z | HEI_USDT | short | CLOSED | 0.02045 | 91.4657 | 0.01856 | 8.4373 |
| 2026-12-19T01:48:41Z | 2026-12-20T02:10:44Z | O_USDT | long | CLOSED | 0.7011 | 91.4657 | 0.5191 | -14.0099 |
| 2026-12-20T02:10:44Z | — | BTW_USDT | long | OPEN | 3.2009 | 85.8932 | — | — |
| 2026-12-20T02:10:44Z | — | PLAY_USDT | short | OPEN | 0.00568 | 85.8932 | — | — |
| 2026-12-18T01:55:50Z | 2026-12-19T01:48:41Z | BTW_USDT | long | CLOSED | 3.3589 | 85.2447 | 3.5446 | 7.5142 |
| 2026-12-18T01:55:50Z | 2026-12-19T01:48:41Z | CYS_USDT | short | CLOSED | 0.03664 | 85.2447 | 0.03723 | -1.2932 |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | BTW_USDT | long | CLOSED | 3.6301 | 91.4503 | 3.3589 | -2.9034 |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | THE_USDT | short | CLOSED | 0.02045 | 91.4503 | 0.02116 | -3.3022 |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BOTSTOCK_USDT | short | CLOSED | 17.67 | 104.8072 | 19.47 | -10.9628 |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BTW_USDT | long | CLOSED | 3.7622 | 104.8072 | 3.6301 | -2.3941 |
| 2026-12-15T02:25:41Z | 2026-12-16T09:16:09Z | BTW_USDT | long | CLOSED | 3.8511 | 101.3210 | 3.7622 | 0.7081 |
| 2026-12-15T02:25:41Z | 2026-12-16T09:16:09Z | FIGHT_USDT | short | CLOSED | 0.042946 | 101.3210 | 0.04184 | 2.7781 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | 0G_USDT | short | CLOSED | 0.0764 | 0.3509 | 0.0739 | 0.0106 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | 1000000BABYDOGE_USDT | short | CLOSED | 0.0002042 | 0.3509 | 0.0002003 | 0.0058 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | 1INCH_USDT | short | CLOSED | 0.04661 | 0.3509 | 0.04552 | 0.0073 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

### Risk-matched inverse volatility

![Risk-matched inverse-volatility equity and drawdown](inverse_volatility_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 41.0944 |
| Short entry notional (USDT) | 132.2691 |
| Net entry exposure (USDT) | -91.1747 |
| Gross entry exposure (USDT) | 173.3634 |
| Gross entry exposure / initial NAV | 2.3473x |
| Net target weight / initial NAV | -1.2345x |
| Largest position (USDT / % NAV) | 132.2691 / 179.0868% |
| Average position entry notional (USDT) | 86.6817 |

#### Trade history

Ledger totals for this path: **2 open**, **580 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-20T02:10:44Z | — | PLAY_USDT | short | OPEN | 0.00568 | 132.2691 | — | — |
| 2026-12-19T01:48:41Z | 2026-12-20T02:10:44Z | HEI_USDT | short | CLOSED | 0.02045 | 110.7533 | 0.01856 | 10.2165 |
| 2026-12-19T01:48:41Z | 2026-12-20T02:10:44Z | O_USDT | long | CLOSED | 0.7011 | 54.0882 | 0.5191 | -8.2847 |
| 2026-12-20T02:10:44Z | — | BTW_USDT | long | OPEN | 3.2009 | 41.0944 | — | — |
| 2026-12-18T01:55:50Z | 2026-12-19T01:48:41Z | CYS_USDT | short | CLOSED | 0.03664 | 89.9888 | 0.03723 | -1.3652 |
| 2026-12-18T01:55:50Z | 2026-12-19T01:48:41Z | BTW_USDT | long | CLOSED | 3.3589 | 60.4756 | 3.5446 | 5.3309 |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | THE_USDT | short | CLOSED | 0.02045 | 153.1040 | 0.02116 | -5.5284 |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | BTW_USDT | long | CLOSED | 3.6301 | 59.4016 | 3.3589 | -1.8859 |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BOTSTOCK_USDT | short | CLOSED | 17.67 | 261.1232 | 19.47 | -27.3135 |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BTW_USDT | long | CLOSED | 3.7622 | 74.9155 | 3.6301 | -1.7113 |
| 2026-12-15T02:25:41Z | 2026-12-16T09:16:09Z | BTW_USDT | long | CLOSED | 3.8511 | 193.7835 | 3.7622 | 1.3543 |
| 2026-12-15T02:25:41Z | 2026-12-16T09:16:09Z | FIGHT_USDT | short | CLOSED | 0.042946 | 69.4807 | 0.04184 | 1.9051 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | USDC_USDT | long | CLOSED | 1.00011 | 17.8444 | 1.00008 | -0.0458 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | EUR_USDT | short | CLOSED | 1.0749 | 3.9130 | 1.0746 | -0.0091 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | TRY_USDT | short | CLOSED | 0.01953 | 3.6268 | 0.0195 | -0.0034 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

## Interpretation boundary

This is a forward paper shadow book, not real exchange execution. Positions use fractional theoretical units and are not lot-size, depth, fill, margin, liquidation or capacity validated. Holdings change on the first scheduled five-minute workflow after each completed MEXC Day1 candle, or once through the explicit operator-authorized push marker; other events only mark the open book. Sortino uses historical price returns only and alone establishes candidate queue priority (highest first for longs, lowest first for shorts, with no score-sign cutoff). Funding is a later eligibility filter: intended-side projected income must be strictly above the mean of fresh, in-window, directionally favourable opportunities on that side and independently cover at least 1.5x estimated round-trip trading friction (26 bp base friction, 39 bp minimum projected carry). The projection assumes the current rate remains unchanged for subsequent settlements; funding is dynamic and future settlement rates can differ. These thresholds are eligibility screens, not guaranteed returns. Actual forward funding cash flow is reconciled from observed settlements using an entry-notional proxy. Fees/slippage are accounted separately (8 bp fee plus the selected slippage sensitivity per traded side). Five-minute Actions polling is best-effort. No live orders or account access are used.

See [README.md](README.md), [docs/PLAN.md](docs/PLAN.md) and [docs/STRATEGY.md](docs/STRATEGY.md).
