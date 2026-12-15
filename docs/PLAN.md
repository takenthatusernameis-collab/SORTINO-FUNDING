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
> At the actual daily decision, rank the signal-ready universe by price-only Sortino: highest first for the long scan, lowest ordinary-return score first for the short scan. Query the public per-contract MEXC funding endpoint for candidates in that order; it supplies the current funding rate, collectCycle in hours, nextSettleTime and snapshot timestamp. A long must have a strictly negative rate; a short must have a strictly positive rate.
>
> Use the remaining contract-specific settlements between actual entry plus 15 seconds and five minutes after the next daily decision boundary minus 15 seconds to project carry. The five-minute grace represents the first scheduled poll after the daily close. Assume the current rate persists unchanged across those settlements. The current rate is a scenario input, not a guarantee of future settlement rates. Require projected carry to be at least 1.5x estimated round-trip friction. With the existing 8 bp fee plus 5 bp slippage per entry/exit action, round-trip friction is 26 bp and the minimum projected daily carry is 39 bp. This translates to approximately 13 bp per event for an 8-hour contract with three remaining settlements, or 6.5 bp per event for a 4-hour contract with six remaining settlements.
>
> Scan the long ranking from best to worst and take the first candidate that clears the negative-funding and 39 bp projected-carry conditions. Scan the short ranking from worst to best and take the first candidate that clears the positive-funding and same carry conditions. Break exact Sortino ties alphabetically by symbol. Funding magnitude is a minimum eligibility hurdle, not a rank key or Sortino adjustment. Stop after identifying one contract per side and mark unexamined lower-ranked contracts as not checked. An API error during a necessary funding lookup blocks the selection instead of silently skipping a candidate. Require at least 100 price-signal-ready assets overall and one qualified asset on each side. If either side has no qualified candidate, leave the prior book untouched and do not consume the daily watermark; the next scheduled five-minute poll retries.
>
> Keep the equal-exposure 1.0x NAV long + 1.0x NAV short main path and the separate inverse-30-day-price-volatility alternative, initially normalized to 2.0x gross and then scaled to match the equal path's trailing 60-day price-return volatility. Use fresh current public fair/mark prices for actual entry/exit. Continue to reconcile actual funding settlement history only for held contracts, strictly inside actual holding intervals, with the documented entry-notional proxy. Charge the established 8 bp fee plus 5 bp base slippage on each entry and exit, with the existing slippage sensitivities. Costs and realized funding affect NAV, not Sortino ranking.
>
> Preserve the prior daily multi-contract book, trade history and event ledger until the first eligible daily rebalance. Scheduled polls may consume the daily watermark. A single operator-authorized push may do so only when `activation/FORCE_DAILY_REBALANCE` is explicitly committed; the marker is removed after successful publication. The override uses the latest genuinely completed Day1 candle and actual execution marks, and records its trigger; it never edits candle history or backdates execution. Keep all work within SORTINO-FUNDING. Do not change any other repository, scheduler or automation. Do not use credentials, private endpoints, real orders, wallet access, transfers or testnet. Update strategy documentation, status-generation text, reports and tests. Validate mathematical scoring, side-specific funding eligibility, next-settlement timing, missing/stale funding handling, daily cadence, migration safety, funding accounting, cost accounting and risk-matched sizing.

## Decisions and rationale

| Topic | Deterministic rule | Reason |
|---|---|---|
| Timeframe | MEXC Day1, first scheduled five-minute poll after each completed daily candle | Restores prior daily cadence |
| Sortino history | 61 completed closes → 60 price-only daily returns | Keeps score distinct from funding carry |
| Sortino annualization | Zero target, downside RMS across all 60 observations, sqrt(365) | Explicit daily-period convention |
| Long rank | Highest price Sortino among negative-funding assets that clear the projected carry hurdle | Price strength plus economically meaningful long-side carry |
| Short rank | Lowest ordinary price Sortino among positive-funding assets that clear the hurdle | Price weakness plus economically meaningful short-side carry |
| Funding hurdle | Projected carry >= 1.5x round-trip friction: 39 bp per daily holding interval | Avoids signals whose expected funding is too small relative to transaction costs |
| Settlement count | Count remaining events from each contract's nextSettleTime and collectCycle | Handles contract-specific settlement cycles |
| Funding projection | Current rate multiplied by remaining settlements, assuming rate persistence | Transparent daily carry scenario; actual settlement records remain authoritative |
| Selection scan | Scan in Sortino order, stop at first qualifying asset on each side | Keeps exact Sortino priority while avoiding a full-universe per-symbol funding lookup |
| Missing funding data | API errors block the scan; malformed/stale data is ineligible; never substitute zero | Avoids manufactured neutral readings |
| Portfolio breadth | At least 100 price-ready contracts; at least one carry-qualified candidate per side | Maintains broad price-history coverage and the two-leg requirement |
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
4. Add the public per-contract funding-rate endpoint, parsing fundingRate, collectCycle, nextSettleTime and timestamp. Confirm stale/missing/malformed metadata fails closed.
5. Implement the 26 bp round-trip cost calculation and 39 bp minimum projected daily funding hurdle (1.5x coverage). Calculate contract-specific settlement counts with 15-second entry/exit safety windows and expose projected carry and cost-coverage diagnostics.
6. Scan contracts in descending/ascending price-Sortino order for the long/short legs; stop after one qualified contract per side. Persist Sortino ranks, examined candidates, current rates, settlement cycles, projected carry and coverage in daily coverage and signal snapshots.
7. Reconcile held-position actual funding settlement history only at close/rebalance; preserve strict holding-interval boundaries and pagination fail-closed behavior.
8. Keep fee/slippage accounting separate from Sortino. Preserve equal-exposure and risk-matched inverse-volatility paths.
9. Migrate the current paper state without resetting NAV, event history, realized P&L or existing open positions. A non-schedule event may persist transition metadata but cannot trade.
10. Update README, strategy contract, plan, status generator, trade journal and equity/drawdown reports.
11. Validate mathematical scoring, 8-hour/4-hour settlement counts, exact 39 bp hurdle boundaries, stale/missing funding data, API errors, daily cadence, migration safety, funding accounting, cost accounting and risk-matched sizing. Do not force a scheduled execution or backdate one.

## Operational guardrails

- Scope: SORTINO-FUNDING only. No changes to other repositories, schedulers, cron services or automations.
- Scheduling: retain five-minute GitHub Actions polling, phase-offset to minute 1 (`1-59/5 * * * *`) after repeated absence of scheduled runs. Keep the five-minute cadence; do not introduce an external scheduler.
- Safety: public market data only; no private keys, live orders, wallet access or testnet.
- Reproducibility: preserve signal snapshots, candidate eligibility diagnostics, current funding snapshot values, next settlement timestamps and decision manifests.
- Failure handling: partial current-universe candle acquisition, insufficient price breadth, funding lookup errors, no candidate clearing the 39 bp projected carry hurdle, missing selected execution marks, or incomplete outgoing funding pagination must not advance financial state. Lack of a qualified side leaves the current book untouched; the one-time authorization marker remains available for a later scheduled retry.
- Interpretation: a negative funding rate means shorts pay longs, and a positive rate means longs pay shorts. This is a funding-direction/positioning proxy, not a direct measurement of outstanding short interest. The projected carry calculation assumes the current rate persists across the remaining settlements; actual rates may change before each settlement.
- No claims of profitable funding carry, execution capacity or forward validation until supported by actual persisted observations.
