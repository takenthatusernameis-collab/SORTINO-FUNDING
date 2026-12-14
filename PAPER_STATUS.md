# Sortino Funding — Forward Paper Status

**Status:** SNAPSHOT_ONLY

**Last public-data cycle:** 2026-12-14T23:39:52Z
**Forward activation / first execution:** 2026-12-14T21:37:37Z
**Last daily signal boundary:** not yet processed
**Last completed daily candle open:** not yet processed
**Last paper execution:** not yet executed
**Daily signal-to-execution delay:** not available
**Last processed daily close:** not yet processed
**Portfolio decision trigger:** first scheduled five-minute workflow after a completed MEXC Day1 close
**Marking:** COMPLETE

## Strategy

Calculate zero-target annualized Sortino from 60 completed daily price-only returns. Select the highest-Sortino contract among those with a strictly negative current funding rate for the long leg, and the lowest-Sortino contract among those with a strictly positive current funding rate for the short leg. The next contract-specific settlement must occur after the entry safety window and before the next daily rebalance. Funding is an eligibility filter, not an input to Sortino; actual observed settlements are separately reconciled into P&L. Exactly one USDT perpetual is held per side. The daily decision is taken only by the first scheduled five-minute workflow after a completed MEXC Day1 candle. The inverse-volatility pair uses the same contracts, inverse 30-day price volatility and a common multiplier to match the equal path's trailing 60-day price-return volatility.

## Portfolio paths

| Metric | Equal exposure | Risk-matched inverse volatility |
|---|---:|---:|
| Current marked NAV (USDT) | 100.97 | 100.85 |
| Return since activation | 0.97 | 0.85 |
| Realized price P&L (USDT) | 0.00 | 0.00 |
| Realized funding cash flow (USDT) | 0.00 | 0.00 |
| Estimated costs (USDT) | 0.26 | 0.22 |
| Cumulative traded notional (USDT) | 200.00 | 166.01 |
| Maximum marked drawdown | -0.26% | -0.22% |
| Open shadow positions | 570 | 570 |
| Gross exposure multiple (x) | 2.00 | 1.66 |
| Risk-match multiplier | 1.0000 | 0.8301 |

## Cost sensitivity

| Slippage per traded side | Equal-exposure NAV | Inverse-vol NAV |
|---:|---:|---:|
| 0.0 bp (+ 8 bp fee) | 101.07 | 100.93 |
| 2.5 bp (+ 8 bp fee) | 101.02 | 100.89 |
| 5.0 bp (+ 8 bp fee) | 100.97 | 100.85 |
| 10.0 bp (+ 8 bp fee) | 100.87 | 100.76 |

**Strategy transition:** the prior book remains open until the first scheduled workflow after a completed daily close. Push/manual validation cycles are snapshot-only; previous positions are then closed with fresh marks and observed funding before the two-contract funding-filtered book is opened.

## Equity curves

### Equal exposure

![Equal-exposure equity and drawdown](equal_exposure_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 285 / 285 |
| Long entry notional (USDT) | 100.0000 |
| Short entry notional (USDT) | 100.0000 |
| Net entry exposure (USDT) | 0.0000 |
| Gross entry exposure (USDT) | 200.0000 |
| Gross entry exposure / initial NAV | 2.0000x |
| Net target weight / initial NAV | 0.0000x |
| Largest position (USDT / % NAV) | 0.3509 / 0.3509% |
| Average position entry notional (USDT) | 0.3509 |

#### Trade history

Ledger totals for this path: **570 open**, **0 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-14T21:37:37Z | — | 0G_USDT | short | OPEN | 0.0764 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | 1000000BABYDOGE_USDT | short | OPEN | 0.0002042 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | 1INCH_USDT | short | OPEN | 0.04661 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | 2Z_USDT | short | OPEN | 0.01281 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | AALSTOCK_USDT | long | OPEN | 12.742 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | AAPLSTOCK_USDT | long | OPEN | 333.17 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | ABNBSTOCK_USDT | long | OPEN | 185.95 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | ABTSTOCK_USDT | long | OPEN | 103.61 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | ACH_USDT | short | OPEN | 0.00283 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | ACNSTOCK_USDT | long | OPEN | 234.86 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | ACT_USDT | long | OPEN | 0.007428 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | ACU_USDT | long | OPEN | 0.09026 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | ADA_USDT | short | OPEN | 0.1194 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | AEON1_USDT | short | OPEN | 0.01178 | 0.3509 | — | — |
| 2026-12-14T21:37:37Z | — | AERO_USDT | short | OPEN | 0.3283 | 0.3509 | — | — |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

### Risk-matched inverse volatility

![Risk-matched inverse-volatility equity and drawdown](inverse_volatility_equity_curve.svg)

#### Exposure (entry-notional basis)

| Measure | Value |
|---|---:|
| Open positions (long / short) | 285 / 285 |
| Long entry notional (USDT) | 83.0063 |
| Short entry notional (USDT) | 83.0063 |
| Net entry exposure (USDT) | -0.0000 |
| Gross entry exposure (USDT) | 166.0126 |
| Gross entry exposure / initial NAV | 1.6601x |
| Net target weight / initial NAV | -0.0000x |
| Largest position (USDT / % NAV) | 17.8444 / 17.8444% |
| Average position entry notional (USDT) | 0.2913 |

#### Trade history

Ledger totals for this path: **570 open**, **0 closed**, **0 unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).

| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |
|---|---|---|---|---|---:|---:|---:|---:|
| 2026-12-14T21:37:37Z | — | USDC_USDT | long | OPEN | 1.00011 | 17.8444 | — | — |
| 2026-12-14T21:37:37Z | — | EUR_USDT | short | OPEN | 1.0749 | 3.9130 | — | — |
| 2026-12-14T21:37:37Z | — | TRY_USDT | short | OPEN | 0.01953 | 3.6268 | — | — |
| 2026-12-14T21:37:37Z | — | AUD_USDT | short | OPEN | 0.6459 | 2.7186 | — | — |
| 2026-12-14T21:37:37Z | — | TLT_USDT | long | OPEN | 82.57 | 1.2960 | — | — |
| 2026-12-14T21:37:37Z | — | BPSTOCK_USDT | short | OPEN | 41.96 | 0.8684 | — | — |
| 2026-12-14T21:37:37Z | — | COSTSTOCK_USDT | long | OPEN | 1036.73 | 0.8402 | — | — |
| 2026-12-14T21:37:37Z | — | XLU_USDT | long | OPEN | 42.233 | 0.8376 | — | — |
| 2026-12-14T21:37:37Z | — | INDA_USDT | long | OPEN | 53.36 | 0.8102 | — | — |
| 2026-12-14T21:37:37Z | — | LEAD_USDT | long | OPEN | 1866.43 | 0.7931 | — | — |
| 2026-12-14T21:37:37Z | — | SUN_USDT | short | OPEN | 0.013254 | 0.7864 | — | — |
| 2026-12-14T21:37:37Z | — | BRKBSTOCK_USDT | long | OPEN | 562.49 | 0.7858 | — | — |
| 2026-12-14T21:37:37Z | — | OXYSTOCK_USDT | short | OPEN | 49.27 | 0.7697 | — | — |
| 2026-12-14T21:37:37Z | — | MCDSTOCK_USDT | long | OPEN | 287.44 | 0.7514 | — | — |
| 2026-12-14T21:37:37Z | — | AAPLSTOCK_USDT | long | OPEN | 333.17 | 0.7393 | — | — |

Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.

Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).

## Interpretation boundary

This is a forward paper shadow book, not real exchange execution. Positions use fractional theoretical units and are not lot-size, depth, fill, margin, liquidation or capacity validated. Holdings change only on the first scheduled five-minute workflow after each completed MEXC Day1 candle; other workflow events mark the open book but do not trade. Sortino uses historical price returns only; the current funding-rate sign is an eligibility filter (negative for an intended long receiver, positive for an intended short receiver), with each contract's next settlement required to fall before the next daily rebalance. Current rates are dynamic indicators, not guaranteed settlement rates. Actual forward funding cash flow is reconciled from observed settlements using an entry-notional proxy. Fees/slippage are assumptions (8 bp fee plus the selected slippage sensitivity per traded side). Five-minute Actions polling is best-effort. No live orders or account access are used.

See [README.md](README.md), [docs/PLAN.md](docs/PLAN.md) and [docs/STRATEGY.md](docs/STRATEGY.md).
