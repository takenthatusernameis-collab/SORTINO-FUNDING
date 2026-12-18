# Sortino Funding — Forward Paper Status

**Status:** DAILY_DECISION_COMPLETE

**Last public-data cycle:** 2026-12-18T01:55:51Z
**Forward activation / first execution:** 2026-12-14T21:37:37Z
**Last daily signal boundary:** 2026-12-18T00:00:00Z
**Last completed daily candle open:** 2026-12-17T00:00:00Z
**Last paper execution:** 2026-12-18T01:55:50Z
**Daily signal-to-execution delay:** 1.93 hours
**Last processed daily close:** 2026-12-18T00:00:00Z
**Portfolio decision trigger:** first scheduled five-minute workflow after a completed MEXC Day1 close; one-time operator-authorized push overrides are explicitly recorded
**Marking:** COMPLETE

## Strategy

Calculate zero-target annualized Sortino from 60 completed daily price-only returns. Rank the long pool by highest Sortino and the short pool by lowest ordinary-return Sortino. A long requires negative current funding and a short requires positive current funding. The current funding rate is projected across the remaining contract-specific settlements through five minutes after the next daily close, less the exit safety buffer, reflecting the first scheduled rebalance poll; projected carry must be at least 1.5x the estimated entry-plus-exit friction. With the base 8 bp fee and 5 bp slippage per action, round-trip friction is 26 bp and the minimum projected funding return is 39 bp per daily holding window. This uses the current rate as a constant-rate scenario, not a guarantee of future settlements. Funding is not an input to Sortino; actual observed settlements are separately reconciled into P&L. Exactly one USDT perpetual is held per side. The daily decision is normally taken by the first scheduled five-minute workflow after a completed MEXC Day1 candle; a single explicitly authorized push may trigger the same decision using the latest completed candle and actual execution marks. The inverse-volatility pair uses the same contracts, inverse 30-day price volatility and a common multiplier to match the equal path's trailing 60-day price-return volatility.

## Portfolio paths

| Metric | Equal exposure | Risk-matched inverse volatility |
|---|---:|---:|
| Current marked NAV (USDT) | 85.02 | 67.76 |
| Return since activation | -14.98 | -32.24 |
| Realized price P&L (USDT) | -22.28 | -40.12 |
| Realized funding cash flow (USDT) | 9.59 | 10.64 |
| Estimated costs (USDT) | 2.28 | 2.76 |
| Cumulative traded notional (USDT) | 1756.13 | 2122.77 |
| Maximum marked drawdown | -22.43% | -38.41% |
| Open shadow positions | 2 | 2 |
| Gross exposure multiple (x) | 2.00 | 2.21 |
| Risk-match multiplier | 1.0000 | 1.1070 |

## Cost sensitivity

| Slippage per traded side | Equal-exposure NAV | Inverse-vol NAV |
|---:|---:|---:|
| 0.0 bp (+ 8 bp fee) | 85.90 | 68.83 |
| 2.5 bp (+ 8 bp fee) | 85.46 | 68.30 |
| 5.0 bp (+ 8 bp fee) | 85.02 | 67.76 |
| 10.0 bp (+ 8 bp fee) | 84.14 | 66.70 |

**Strategy rule revision:** The next normal daily decision will use Sortino-first queues plus side-specific above-average projected funding income and the existing 1.5x round-trip cost-coverage floor. Existing positions and the daily watermark were preserved during this code revision.

## Latest signal diagnostics

- Signal-ready contracts: 958
- Long / short selections: 1 / 1
- Excluded for candle readiness/errors: 144
- Funding candidates examined (long / short): 958 / 958
- Selected long / short funding-rate snapshots: -0.00301 / 0.001112
- Selected long / short projected settlement counts: 23 / 6
- Selected long / short projected funding returns: 692.3 / 66.7 bp
- Side-average projected funding income (long / short): 26.5 / 7.9 bp
- Directionally favorable funding-income samples (long / short): 161 / 556
- Funding round-trip cost / minimum coverage hurdle: 26.0 / 39.0 bp (1.5x)
- Selected long / short cost coverage: 26.63x / 2.57x
- Daily funding-filtered ranking: scan the full signal-ready universe in ordinary price-only Sortino order (highest first for longs, lowest first for shorts); choose the first candidate with side-favorable funding, projected side income strictly above the mean of fresh/in-window favorable opportunities on that side, and projected carry >=1.5x round-trip costs; no Sortino sign cutoff and funding never reorders ranks
- Selected long / short contracts: ['BTW_USDT'] / ['CYS_USDT']
- Inverse-volatility common leverage multiplier: 1.107006x
- Equal-path 60-day portfolio return stdev target: 0.20439231
- Inverse-volatility 60-day stdev before common leverage: 0.18463521
- Inverse-volatility 60-day stdev after common leverage: 0.20439231
- Absolute risk-match error: 0.000000%

## Equity curves

### Equal exposure

![Equal-exposure equity and drawdown](equal_exposure_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 85.2447 |
| Short entry notional (USDT) | 85.2447 |
| Net entry exposure (USDT) | 0.0000 |
| Gross entry exposure (USDT) | 170.4894 |
| Gross entry exposure / initial NAV | 2.0000x |
| Net target weight / initial NAV | 0.0000x |
| Largest position (USDT / % NAV) | 85.2447 / 100.0000% |
| Average position entry notional (USDT) | 85.2447 |

#### Trade history

Ledger totals for this path: **2 open**, **576 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | BTW_USDT | long | CLOSED | 3.6301 | 91.4503 | 3.3589 | -2.9034 |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | THE_USDT | short | CLOSED | 0.02045 | 91.4503 | 0.02116 | -3.3022 |
| 2026-12-18T01:55:50Z | — | BTW_USDT | long | OPEN | 3.3589 | 85.2447 | — | — |
| 2026-12-18T01:55:50Z | — | CYS_USDT | short | OPEN | 0.03664 | 85.2447 | — | — |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BOTSTOCK_USDT | short | CLOSED | 17.67 | 104.8072 | 19.47 | -10.9628 |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BTW_USDT | long | CLOSED | 3.7622 | 104.8072 | 3.6301 | -2.3941 |
| 2026-12-15T02:25:41Z | 2026-12-16T09:16:09Z | BTW_USDT | long | CLOSED | 3.8511 | 101.3210 | 3.7622 | 0.7081 |
| 2026-12-15T02:25:41Z | 2026-12-16T09:16:09Z | FIGHT_USDT | short | CLOSED | 0.042946 | 101.3210 | 0.04184 | 2.7781 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | 0G_USDT | short | CLOSED | 0.0764 | 0.3509 | 0.0739 | 0.0106 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | 1000000BABYDOGE_USDT | short | CLOSED | 0.0002042 | 0.3509 | 0.0002003 | 0.0058 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | 1INCH_USDT | short | CLOSED | 0.04661 | 0.3509 | 0.04552 | 0.0073 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | 2Z_USDT | short | CLOSED | 0.01281 | 0.3509 | 0.01237 | 0.0112 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | AALSTOCK_USDT | long | CLOSED | 12.742 | 0.3509 | 12.708 | -0.0018 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | AAPLSTOCK_USDT | long | CLOSED | 333.17 | 0.3509 | 333.26 | -0.0008 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | ABNBSTOCK_USDT | long | CLOSED | 185.95 | 0.3509 | 186.31 | -0.0002 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

### Risk-matched inverse volatility

![Risk-matched inverse-volatility equity and drawdown](inverse_volatility_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 1 / 1 |
| Long entry notional (USDT) | 60.4756 |
| Short entry notional (USDT) | 89.9888 |
| Net entry exposure (USDT) | -29.5132 |
| Gross entry exposure (USDT) | 150.4644 |
| Gross entry exposure / initial NAV | 2.2140x |
| Net target weight / initial NAV | -0.4343x |
| Largest position (USDT / % NAV) | 89.9888 / 132.4142% |
| Average position entry notional (USDT) | 75.2322 |

#### Trade history

Ledger totals for this path: **2 open**, **576 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | THE_USDT | short | CLOSED | 0.02045 | 153.1040 | 0.02116 | -5.5284 |
| 2026-12-18T01:55:50Z | — | CYS_USDT | short | OPEN | 0.03664 | 89.9888 | — | — |
| 2026-12-18T01:55:50Z | — | BTW_USDT | long | OPEN | 3.3589 | 60.4756 | — | — |
| 2026-12-17T01:07:05Z | 2026-12-18T01:55:50Z | BTW_USDT | long | CLOSED | 3.6301 | 59.4016 | 3.3589 | -1.8859 |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BOTSTOCK_USDT | short | CLOSED | 17.67 | 261.1232 | 19.47 | -27.3135 |
| 2026-12-16T09:16:09Z | 2026-12-17T01:07:05Z | BTW_USDT | long | CLOSED | 3.7622 | 74.9155 | 3.6301 | -1.7113 |
| 2026-12-15T02:25:41Z | 2026-12-16T09:16:09Z | BTW_USDT | long | CLOSED | 3.8511 | 193.7835 | 3.7622 | 1.3543 |
| 2026-12-15T02:25:41Z | 2026-12-16T09:16:09Z | FIGHT_USDT | short | CLOSED | 0.042946 | 69.4807 | 0.04184 | 1.9051 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | USDC_USDT | long | CLOSED | 1.00011 | 17.8444 | 1.00008 | -0.0458 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | EUR_USDT | short | CLOSED | 1.0749 | 3.9130 | 1.0746 | -0.0091 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | TRY_USDT | short | CLOSED | 0.01953 | 3.6268 | 0.0195 | -0.0034 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | AUD_USDT | short | CLOSED | 0.6459 | 2.7186 | 0.6454 | -0.0046 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | TLT_USDT | long | CLOSED | 82.57 | 1.2960 | 82.66 | -0.0029 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | BPSTOCK_USDT | short | CLOSED | 41.96 | 0.8684 | 41.35 | 0.0104 |
| 2026-12-14T21:37:37Z | 2026-12-15T02:25:41Z | COSTSTOCK_USDT | long | CLOSED | 1036.73 | 0.8402 | 1038.47 | 0.0002 |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

## Interpretation boundary

This is a forward paper shadow book, not real exchange execution. Positions use fractional theoretical units and are not lot-size, depth, fill, margin, liquidation or capacity validated. Holdings change on the first scheduled five-minute workflow after each completed MEXC Day1 candle, or once through the explicit operator-authorized push marker; other events only mark the open book. Sortino uses historical price returns only and alone establishes candidate queue priority (highest first for longs, lowest first for shorts, with no score-sign cutoff). Funding is a later eligibility filter: intended-side projected income must be strictly above the mean of fresh, in-window, directionally favourable opportunities on that side and independently cover at least 1.5x estimated round-trip trading friction (26 bp base friction, 39 bp minimum projected carry). The projection assumes the current rate remains unchanged for subsequent settlements; funding is dynamic and future settlement rates can differ. These thresholds are eligibility screens, not guaranteed returns. Actual forward funding cash flow is reconciled from observed settlements using an entry-notional proxy. Fees/slippage are accounted separately (8 bp fee plus the selected slippage sensitivity per traded side). Five-minute Actions polling is best-effort. No live orders or account access are used.

See [README.md](README.md), [docs/PLAN.md](docs/PLAN.md) and [docs/STRATEGY.md](docs/STRATEGY.md).
