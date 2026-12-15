# Implementation plan — Sortino-first ranking with side-average funding eligibility

## Objective

Test a daily cross-sectional strategy where ordinary price-only Sortino establishes immutable long and short candidate queues. Funding is checked only after queue order is established: the first candidate on each side must receive funding, have projected side income strictly above the mean among same-side favourable funding opportunities, and independently clear the existing 1.5x transaction-cost coverage floor. Funding is not added to Sortino and never changes candidate ranks.

The portfolio holds at most one USDT perpetual long and one USDT perpetual short. It uses the MEXC cross-margin USDT-settled universe without arbitrary asset-category exclusions.

## Iteratively refined execution prompt

### Draft 1 — initial intent

> Return the decision cadence to daily candles. Rank perpetuals using Sortino, but also require funding conditions that allow the position to earn funding. Include actual funding payments and trading fees/slippage in the simulation.

### Draft 2 — separate ranking from eligibility

> Calculate each asset's Sortino from historical daily close-to-close price returns only. Do not mix funding, fees or slippage into that score. First identify candidates with funding conditions favourable to the intended side; then choose the best Sortino-ranked long and the weakest Sortino-ranked short from their respective eligible candidate sets. Record actual funding settlements and execution costs separately in portfolio P&L.

### Final implementation prompt

> Keep the forward-only MEXC paper simulator on its existing daily decision cadence and broad MEXC USDT-settled universe. Calculate zero-target annualized Sortino from 60 consecutive completed daily price-only returns (61 closes), downside RMS across all 60 returns, and annualization by sqrt(365). Funding, fees, slippage and volatility must never enter the Sortino calculation.
>
> Establish ordinary-return Sortino queues first: long candidates highest Sortino first; short candidates lowest ordinary-return Sortino first. Do not impose a positive/negative Sortino sign cutoff. The lowest-ranked short candidate may still have a positive Sortino if the whole cross-section is positive. Break exact Sortino ties alphabetically by symbol.
>
> Fetch current per-contract funding records for the complete signal-ready cross-section. Project side-specific funding income across each asset's contract-specific remaining settlements to the next daily rebalance, using the current rate as an explicit constant-rate scenario. Long income is -fundingRate multiplied by remaining settlements; short income is +fundingRate multiplied by remaining settlements.
>
> Calculate two independent arithmetic means before walking either queue: the long mean from all fresh, in-window contracts whose projected long funding income is positive; the short mean from all fresh, in-window contracts whose projected short funding income is positive. Include opportunities even when they later fail the absolute cost floor; exclude adverse/zero funding, stale/invalid snapshots and contracts with no settlement before rebalance. A candidate's income must be strictly greater than its intended side's mean. If a side has only one favourable observation, it cannot be above its own mean and that side remains unfilled.
>
> Retain the existing independent economic safety hurdle: projected carry must also be at least 1.5x estimated round-trip friction (26 bp base cost, 39 bp projected carry floor). This is not a ranking weight. For each side, walk its precomputed Sortino queue from best priority to worst and take the first candidate satisfying funding direction, strictly above-average side income, and the 1.5x cost floor. Funding magnitude must not rank, reorder or rescore candidates. If a side has no qualifying candidate, or a required funding lookup fails, leave the prior book untouched and do not consume the daily watermark.
>
> Preserve the one-long / one-short paper book, the equal-exposure primary path, the risk-matched inverse-volatility alternative using the same pair, observed funding accounting, entry/exit cost accounting, public-data-only operation, and existing five-minute polling / daily-close decision cadence. Do not force a rebalance, backdate trades, use private endpoints or place real orders. For the v5-to-v6 eligibility-rule revision, preserve current positions, event history and the consumed daily watermark; the new filter applies at the next normal daily decision. Publish each asset's side income, side-average threshold, sample count, above-average flag, Sortino rank, funding direction, projected carry and cost coverage in the coverage/signal artifacts and manifest. Validate queue ordering, both side means, strict mean boundaries, independent cost-floor boundaries, no Sortino sign cutoff, full-universe coverage, missing/stale funding, one-candidate-side failure, state migration and audit-only no-mutation behaviour.

## Decisions and rationale

| Topic | Deterministic rule | Reason |
|---|---|---|
| Timeframe | MEXC Day1, first scheduled five-minute poll after each completed daily candle | Restores prior daily cadence |
| Sortino history | 61 completed closes → 60 price-only daily returns | Keeps score distinct from funding carry |
| Sortino annualization | Zero target, downside RMS across all 60 observations, sqrt(365) | Explicit daily-period convention |
| Long rank | Highest ordinary price Sortino first; funding is a later eligibility filter | Sortino alone establishes priority |
| Short rank | Lowest ordinary price Sortino first; no sign cutoff; funding is a later eligibility filter | The weakest asset may still have a positive Sortino if the whole universe is positive |
| Side-average funding | Projected side income strictly above the mean among fresh/in-window favourable opportunities for that side | Adapts the funding hurdle to the cross-section without allowing funding to reorder candidates |
| Cost safeguard | Projected carry independently >= 1.5x round-trip friction: 39 bp per daily holding interval | Preserves the existing transaction-cost buffer |
| Settlement count | Count remaining events from each contract's nextSettleTime and collectCycle | Handles contract-specific settlement cycles |
| Funding projection | Current rate multiplied by remaining settlements, assuming rate persistence | Transparent daily carry scenario; actual settlement records remain authoritative |
| Selection scan | Build full-cross-section side averages, then scan each immutable Sortino queue and take the first candidate above its side average and cost floor | Funding is an eligibility filter, never a rank key |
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
6. Fetch all funding records, calculate side-specific average positive projected funding income over fresh/in-window opportunities, then walk the immutable Sortino queues in order. Select the first candidate per side that is directionally favourable, strictly above its side average and independently clears the 1.5x cost floor. Persist ranks, side incomes, averages, sample counts, above-average flags, rates, settlement cycles, projected carry and coverage.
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
- Failure handling: partial current-universe candle acquisition, insufficient price breadth, funding lookup errors, no candidate meeting side-average income plus the independent 39 bp projected carry floor, missing selected execution marks, or incomplete outgoing funding pagination must not advance financial state. Lack of a qualified side leaves the current book untouched; the one-time authorization marker remains available for a later scheduled retry.
- Interpretation: a negative funding rate means shorts pay longs, and a positive rate means longs pay shorts. This is a funding-direction/positioning proxy, not a direct measurement of outstanding short interest. The projected carry calculation assumes the current rate persists across the remaining settlements; actual rates may change before each settlement.
- No claims of profitable funding carry, execution capacity or forward validation until supported by actual persisted observations.
