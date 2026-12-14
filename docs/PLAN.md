# Implementation plan — daily price Sortino with funding-direction eligibility

## Objective

Test a simple daily cross-sectional ranking strategy where price history determines the Sortino ranking and current funding direction determines whether a contract is eligible to be held on the long or short side. Funding is not added to the Sortino return series. Actual settlement cash flows and trade costs are still included in the forward paper NAV.

The portfolio holds at most one USDT perpetual long and one USDT perpetual short. It uses the MEXC cross-margin USDT-settled universe without arbitrary asset-category exclusions.

## Iteratively refined execution prompt

### Draft 1 — initial intent

> Return the decision cadence to daily candles. Rank perpetuals using Sortino, but also require funding conditions that allow the position to earn funding. Include actual funding payments and trading fees/slippage in the simulation.

### Draft 2 — separate ranking from eligibility

> Calculate each asset's Sortino from historical daily close-to-close price returns only. Do not mix funding, fees or slippage into that score. First identify candidates with funding conditions favourable to the intended side; then choose the best Sortino-ranked long and the weakest Sortino-ranked short from their respective eligible candidate sets. Record actual funding settlements and execution costs separately in portfolio P&L.

### Final implementation prompt

> Restore the forward-only MEXC paper simulator to a daily decision cadence. At each newly completed UTC Day1 candle, use 61 consecutive daily closes to calculate 60 simple price returns and a zero-target annualized Sortino with downside RMS over all 60 returns, annualized by sqrt(365). This Sortino must be based only on price history.
>
> At the actual decision execution time, take one fresh bulk MEXC ticker snapshot and apply a deterministic funding-direction eligibility filter. A contract is long-eligible only when its current funding rate is strictly negative and its next contract-specific settlement is more than 15 seconds after entry but no later than the next daily decision boundary. A contract is short-eligible only when its current funding rate is strictly positive and the same settlement timing condition is met. Zero, missing, invalid or stale funding data is not eligible. Do not interpret missing data as zero.
>
> Rank the long-eligible pool by ordinary price-return Sortino descending and take exactly one highest-ranked asset. Rank the short-eligible pool by ordinary price-return Sortino ascending and take exactly one lowest-ranked asset. Break ties alphabetically by symbol. Do not rank, weight or adjust Sortino by funding magnitude, and do not introduce a positive Sortino threshold. Require at least 100 signal-ready assets overall and at least one funding-eligible asset on each side. If either side is empty or data is incomplete, do not mutate the existing book or consume the daily watermark; the next scheduled five-minute poll retries.
>
> Keep the equal-exposure 1.0x NAV long + 1.0x NAV short main path and the separate inverse-30-day-price-volatility alternative, initially normalized to 2.0x gross and then scaled to match the equal path's trailing 60-day price-return volatility. Use fresh current public fair/mark prices for actual entry/exit. Continue to reconcile actual funding settlement history only for held contracts, strictly inside actual holding intervals, with the documented entry-notional proxy. Charge the established 8 bp fee plus 5 bp base slippage on each entry and exit, with the existing slippage sensitivities. Costs and realized funding affect NAV, not Sortino ranking.
>
> Preserve the prior daily multi-contract book, trade history and event ledger until the first eligible scheduled daily rebalance. Push/manual events remain snapshot-only; only a `schedule` event may consume the daily decision watermark. Keep all work within SORTINO-FUNDING. Do not change any other repository, scheduler or automation. Do not use credentials, private endpoints, real orders, wallet access, transfers or testnet. Update strategy documentation, status-generation text, reports and tests. Validate mathematical scoring, side-specific funding eligibility, next-settlement timing, missing/stale funding handling, daily cadence, migration safety, funding accounting, cost accounting and risk-matched sizing.

## Decisions and rationale

| Topic | Deterministic rule | Reason |
|---|---|---|
| Timeframe | MEXC Day1, first scheduled five-minute poll after each completed daily candle | Restores prior daily cadence |
| Sortino history | 61 completed closes → 60 price-only daily returns | Keeps score distinct from funding carry |
| Sortino annualization | Zero target, downside RMS across all 60 observations, sqrt(365) | Explicit daily-period convention |
| Long rank | Highest ordinary Sortino among current negative-funding candidates | Price strength plus a funding receipt direction |
| Short rank | Lowest ordinary Sortino among current positive-funding candidates | Price weakness plus a funding receipt direction |
| Funding amount | Sign only is a candidate filter; magnitude does not rank | Prevents a second score from obscuring the Sortino rank |
| Settlement timing | NextSettleTime > entry + 15 seconds and <= next daily boundary | Ensures an expected funding event during the intended daily holding window |
| Missing funding data | Exclude candidate with a diagnostic reason; never substitute zero | Avoids manufactured neutral readings |
| Portfolio breadth | At least 100 price-ready contracts; at least one eligible candidate per side | Maintains a broad research universe while preserving the two-leg requirement |
| Position count | One long and one short | Retains the latest requested concentrated portfolio |
| Main sizing | 1.0x NAV long, 1.0x NAV short | Equal-exposure reference |
| Alternative sizing | Inverse 30-day price volatility, 2x gross normalization, common 60-day risk-match multiplier | Sizing comparison, same names and same signal |
| Funding cash flow | Observed held-position settlements in actual holding interval; entry-notional proxy | No assumed settlement schedule or forecast P&L |
| Trading costs | 8 bp fee + 5 bp base slippage each traded side | Existing paper accounting assumption |
| Execution clock | Actual fresh mark at successful scheduled run time | No backdated execution |
| State migration | Preserve old ledger/positions until first eligible daily rebalance | No destruction or rewriting of prior paper history |

## Work sequence

1. Inspect current source, workflow and persisted paper-state schema. Identify the old daily state and the intermediate weekly versions.
2. Restore Day1 candle refresh, UTC daily watermark and schedule-only rebalance gate.
3. Restore a price-only 60-return Sortino calculation and 30-day price-volatility estimate.
4. Implement current-funding eligibility from one fresh bulk ticker snapshot, including per-symbol timestamp age, funding-rate sign, next settlement timestamp and a 15-second safety window.
5. Implement deterministic independent candidate pools, rank order and alphabetical tie breaks. Persist all candidate ranks and funding eligibility reasons in coverage and daily signal CSVs.
6. Reconcile held-position actual funding settlement history only at close/rebalance; preserve strict holding-interval boundaries and pagination fail-closed behavior.
7. Keep fee/slippage accounting separate from Sortino. Preserve equal-exposure and risk-matched inverse-volatility paths.
8. Migrate the current paper state without resetting NAV, event history, realized P&L or existing open positions. A non-schedule event may persist transition metadata but cannot trade.
9. Update README, strategy contract, plan, status generator, trade journal and equity/drawdown reports.
10. Validate with unit and integration tests. If the scheduled workflow subsequently runs, verify the daily decision, selected long/short, funding snapshot, funding settlement records, exposure and report outputs. Do not force a scheduled execution or backdate one.

## Operational guardrails

- Scope: SORTINO-FUNDING only. No changes to other repositories, schedulers, cron services or automations.
- Scheduling: retain the existing five-minute GitHub Actions cron. No new scheduler and no schedule change.
- Safety: public market data only; no private keys, live orders, wallet access or testnet.
- Reproducibility: preserve signal snapshots, candidate eligibility diagnostics, current funding snapshot values, next settlement timestamps and decision manifests.
- Failure handling: partial current-universe candle acquisition, insufficient price breadth, missing selected execution marks, or incomplete outgoing funding pagination must not advance financial state. Lack of an eligible funding side leaves the current book untouched and retries on a later scheduled poll.
- Interpretation: a negative funding rate means shorts pay longs, and a positive rate means longs pay shorts. This is a funding-direction/positioning proxy, not a direct measurement of outstanding short interest. Current rates are dynamic and may change before settlement.
- No claims of profitable funding carry, execution capacity or forward validation until supported by actual persisted observations.
