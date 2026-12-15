# Sortino Funding — Daily Price-Sortino / Funding-Filter Paper Simulation

A forward-only, paper-only MEXC USDT-settled perpetual study. Historical price performance determines the Sortino ranking. The current funding-rate direction determines whether a contract is eligible for the long or short side. Funding is **not** folded into the Sortino calculation.

## Deterministic strategy contract

- Universe: active MEXC cross-margin USDT-quoted and USDT-settled perpetuals, retaining every instrument category. No crypto-only, sector, beta or arbitrary category exclusion.
- Price signal: 61 consecutive completed MEXC `Day1` closes produce 60 simple daily close-to-close returns. Calculate zero-target Sortino from these price returns only, using downside RMS over all 60 observations and annualization by `sqrt(365)`.
- Long eligibility: current MEXC funding must be strictly negative, meaning shorts pay longs. Short eligibility: current funding must be strictly positive, meaning longs pay shorts. The current rate is fetched from the per-contract funding endpoint, including its `collectCycle` and `nextSettleTime` metadata.
- Economic hurdle: estimate the number of contract-specific funding settlements remaining between actual entry and the next daily rebalance. Project the current funding rate over those settlements, assuming the current rate remains unchanged. Require projected carry of at least 1.5x estimated round-trip friction. With the base 8 bp fee plus 5 bp slippage per entry/exit action, round-trip friction is 26 bp and the minimum projected daily funding return is **39 bp**. For an 8-hour cycle this is roughly 13 bp per settlement over three events; for a 4-hour cycle it is roughly 6.5 bp over six events.
- Settlement timing: the first settlement must be more than 15 seconds after actual entry. Count subsequent scheduled settlements through five minutes after the next daily decision boundary, excluding the final 15-second safety window. This grace reflects the first five-minute scheduled workflow that closes the old book after the daily candle close. A contract with a stale snapshot, missing cycle data, no in-window settlement, or insufficient projected carry is ineligible.
- Ranking: inspect candidates in price-Sortino order, highest first for longs and lowest first for shorts, selecting the first contract in each direction that clears the funding hurdle. Ties break alphabetically by symbol. Funding magnitude is not a rank key; the threshold is an eligibility filter. An API error during a candidate lookup blocks the decision instead of silently skipping the unknown candidate.
- Breadth and failure behavior: require at least 100 price-signal-ready contracts across the universe and at least one funding-eligible contract on each side. Incomplete candle acquisition blocks the cross-section. If one funding side has no eligible contract, the decision is not consumed and the next scheduled five-minute poll retries without changing the existing book.
- Portfolio: exactly one long and one short perpetual. Equal-exposure path uses 1.0x NAV long plus 1.0x NAV short (2.0x gross). Alternative path uses the same contracts, inverse 30-day price volatility, 2.0x initial gross normalization, and a common multiplier to match the equal path's trailing 60-day price-return volatility.
- Cadence: one portfolio decision for each newly completed UTC daily candle, normally executed by the first scheduled five-minute GitHub Actions poll that successfully completes the data and funding checks. Push/manual events are snapshot-only except for a single explicit operator-authorized push marker, which is consumed after successful publication. The override uses the latest completed candle and actual execution time; it does not edit candle history or backdate trades.
- The projected carry calculation assumes the current rate persists unchanged across the remaining settlement cycles. This is a scenario used to screen candidates, not a forecast or guaranteed payment. Actual settlement rates and cash flows are recorded separately. Funding sign is a proxy for which side is paying, not a direct measurement of short interest or open interest.

## Execution and accounting

- The paper engine uses public MEXC endpoints only. No private API keys, wallet access, real orders, transfers, testnet or leverage changes.
- New entries and exits use fresh current MEXC fair/mark prices at the actual successful run time. Signal boundary, execution timestamp and delay are recorded separately; no backdating.
- Funding P&L is calculated only from observed MEXC settlement records strictly inside each actual holding interval. Positive rates debit longs and credit shorts; negative rates reverse the cash flow. The simulation uses the disclosed entry-notional proxy because it does not reconstruct each settlement-time position value.
- Trading costs affect portfolio NAV, not Sortino selection. The primary paper assumption is an 8 bp fee plus 5 bp slippage per traded side, charged on entry and exit notional. Report sensitivities at 0, 2.5, 5 and 10 bp slippage, always adding the 8 bp fee.
- Initial paper NAV is 100 USDT per path. Fractional theoretical positions are used; quantity steps, minimum notionals, order-book depth, actual fills, margin and liquidation capacity are not validated.

## Persistence and outputs

- `market-data` branch: full universe snapshots, rolling per-contract daily candles under `data/candles/`, per-symbol funding eligibility and Sortino coverage, daily score/rank CSVs, held-position funding settlement history, and SHA-256 manifests.
- `paper-state` branch: account state, five-minute snapshots, append-only trade/funding/decision event journal.
- `main` branch: `PAPER_STATUS.md`, `PAPER_TRADE_JOURNAL.md`, equal-exposure and risk-matched inverse-volatility equity curves.
- GitHub Actions concurrency serializes writes. Daily watermarks and event identifiers make retries idempotent.
- The earlier daily multi-contract book is retained until the first scheduled daily rebalance under this strategy. Historical state and events are preserved; the new strategy does not rewrite or backdate old trades.

See [docs/PLAN.md](docs/PLAN.md) for the refined execution plan and [docs/STRATEGY.md](docs/STRATEGY.md) for the precise signal, funding and accounting contract.
