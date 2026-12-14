# Sortino Funding — Forward Paper Status

**Status:** DAILY_DECISION_COMPLETE

**Last public-data cycle:** 2026-12-14T21:37:38Z
**Last processed daily close:** 2026-12-14T00:00:00Z
**Marking:** COMPLETE

## Strategy

60 completed daily returns; top 30% Sortino longs and top 30% inverted-return Sortino shorts; equal-notional 1.0x NAV long + 1.0x NAV short; daily rebalance. No positive-score gate. Funding is realized cash flow only.

## Portfolio paths

| Metric | Equal exposure | Risk-matched inverse volatility |
|---|---:|---:|
| Current marked NAV (USDT) | 99.74 | 99.78 |
| Return since activation | -0.26 | -0.22 |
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
| 0.0 bp (+ 8 bp fee) | 99.84 | 99.87 |
| 2.5 bp (+ 8 bp fee) | 99.79 | 99.83 |
| 5.0 bp (+ 8 bp fee) | 99.74 | 99.78 |
| 10.0 bp (+ 8 bp fee) | 99.64 | 99.70 |

## Latest signal diagnostics

- Signal-ready contracts: 950
- Long / short selections: 285 / 285
- Excluded for candle readiness/errors: 151
- Inverse-volatility risk match: 0.8301x

## Interpretation boundary

This is a forward paper shadow book, not real exchange execution. Positions use fractional theoretical units and are not lot-size, depth, fill, margin, liquidation or capacity validated. Funding uses observed MEXC settlement events and an entry-notional proxy; settlements are reconciled at the next daily close, so intraday snapshots can lag funding recognition until reconciliation. Fees/slippage are assumptions (8 bp fee plus the selected slippage sensitivity per traded side). Five-minute Actions polling is best-effort. No live orders or account access are used.

See [README.md](README.md), [docs/PLAN.md](docs/PLAN.md) and [docs/STRATEGY.md](docs/STRATEGY.md).
