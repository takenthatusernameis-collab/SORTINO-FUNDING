# Daily price-Sortino and funding-direction strategy contract

Source: the repository's forward-paper strategy revision dated 2026-12-15. Purpose: test whether price-Sortino selection combined with a contemporaneous funding-direction eligibility filter produces a useful daily long/short shadow book. This is a prospective paper study, not a live execution strategy.

## 1. Universe and data

1. Discover the active MEXC cross-margin linear perpetual universe: `futureType == 1`, `positionOpenType in {2,3}`, `state == 0`, and `apiAllowed != false`.
2. Require `quoteCoin == USDT` and `settleCoin == USDT` for one accounting numeraire. Preserve all provider categories. Do not copy asset-type filters from unrelated research strategies.
3. At a daily decision boundary (T), use the last 61 completed MEXC `Day1` closes, with exact 24-hour timestamp spacing, to calculate 60 simple price returns:
   [
   r_{i,t}=rac{C_{i,t}}{C_{i,t-1}}-1.
   ]
4. Missing, duplicate, nonconsecutive or incomplete candle history makes that symbol signal-unready. Do not forward-fill, interpolate, or bridge gaps.
5. The cross-section must contain at least 100 signal-ready contracts. Any current-universe candle API error blocks ranking on a partial API-failed response.

## 2. Price-only Sortino ranking

For each signal-ready contract, calculate the zero-target Sortino from the 60 daily **price-only** returns:
[
S_i=sqrt{365},
rac{operatorname{mean}(r_i)}
{sqrt{operatorname{mean}(min(r_i,0)^2)}}.
]

- Downside RMS uses all 60 observations, assigning zero downside contribution to positive and zero returns.
- If downside RMS is zero, return positive infinity for a positive mean, negative infinity for a negative mean, and zero when both are zero.
- Long ranking uses ordinary-return Sortino, in descending order.
- Short ranking uses the same ordinary-return Sortino in ascending order (the lowest score is the weakest price performer).
- Exact score ties break by ascending symbol.
- There is no positive-score threshold. Funding rates, fees, slippage, volatility and category labels do not enter the Sortino return series.
- The inverse-volatility alternative uses 30-day standard deviation of daily **price** returns; it does not change candidate ranks.

## 3. Funding-direction eligibility filter

For candidates encountered in Sortino rank order, query the public per-contract MEXC funding endpoint. This endpoint provides the current `fundingRate`, `collectCycle` in hours, `nextSettleTime`, and the funding snapshot timestamp. A failure to retrieve a candidate's funding metadata blocks the decision instead of skipping an unknown higher-ranked candidate.

| Candidate pool | Strict condition | Funding direction |
|---|---:|---|
| Long-eligible | Current funding rate < 0 | Shorts pay longs; a long can receive funding |
| Short-eligible | Current funding rate > 0 | Longs pay shorts; a short can receive funding |
| Ineligible | Zero, wrong sign, missing/invalid/stale data, or insufficient projected carry | No qualifying expected funding advantage |

### Economic funding hurdle

The existing base cost assumption is 8 bp fee plus 5 bp slippage on each entry and exit. Estimated full round-trip friction per position is:
\[
C_{RT}=2(8+5)=26\text{ bp}.
\]
The strategy requires at least 1.5x that amount in projected carry:
\[
F_{min}=1.5C_{RT}=39\text{ bp per daily holding window}.
\]

For each contract, count the remaining contract-specific settlement timestamps from its `nextSettleTime` through five minutes after the next daily decision boundary, less the 15-second exit safety buffer. The five-minute grace reflects the first scheduled poll after the daily close. If the first settlement is more than 15 seconds after actual entry, the count is:
\[
N_i=1+\left\lfloor\frac{T_{next}-t_{settle,i}}{cycle_i}\right\rfloor.
\]
where \`cycle_i\` is \`collectCycle\` converted to milliseconds and \(T_{next}\) is the next daily decision boundary plus five minutes minus the 15-second exit safety buffer.

Projected funding return is:
\[
F_i=|fundingRate_i|N_i.
\]
A candidate is eligible only if it has the correct funding sign and \(F_i\ge39\text{ bp}\). Thus an 8-hour contract with three remaining settlements needs approximately 13 bp per settlement; a 4-hour contract with six settlements needs approximately 6.5 bp per settlement.

The projected carry calculation assumes the current rate remains unchanged across all remaining cycles. It is a cost-coverage screening scenario, not a forecast or guaranteed payment. Future rates can change before each settlement. Actual settlement P&L is still recorded separately from observed funding history.

### Selection order

1. Rank all signal-ready contracts by ordinary price-return Sortino: descending for the long scan, ascending for the short scan.
2. Scan long candidates from highest Sortino downward. Select the first contract with negative funding and projected daily carry at or above 39 bp.
3. Scan short candidates from lowest Sortino upward. Select the first contract with positive funding and projected daily carry at or above 39 bp.
4. Break exact Sortino ties by ascending symbol. Funding magnitude is a minimum eligibility hurdle, not a rank key.
5. The selector stops after finding one qualifying contract per side. Lower-ranked unexamined candidates are explicitly marked as not checked; reports must not present them as proven funding-ineligible.
6. If either side has no qualifying candidate, or any funding endpoint request needed to establish the rank scan fails, the attempt fails closed, leaves the existing book untouched and does not consume the daily watermark. The next scheduled five-minute poll retries the same daily decision.

Ticker marks for execution are still obtained from the bulk ticker endpoint separately from the per-contract funding metadata.

**Interpretation:** Funding sign is a market-implied payment direction and a proxy for which side is paying at the snapshot time. It is not a literal measurement of short interest, open interest or the number of short contracts.

## 4. Daily schedule and execution

- Poll every five minutes as best-effort monitoring.
- A decision is due once per newly completed UTC daily candle. The normal trigger is a GitHub Actions `schedule` event. A one-time operator-authorized push may consume the watermark only when the explicit `activation/FORCE_DAILY_REBALANCE` marker is present; successful publication removes the marker. The override uses the latest completed candle and actual execution time, and is recorded in the decision ledger.
- Push and manual validation events are snapshot-only unless the one-time operator authorization marker is present on a push; no generic manual-dispatch override exists.
- Use the latest completed daily candle only for signal formation. Open and close at fresh current MEXC fair/mark prices at the actual successful run time. Record signal boundary, actual execution time and execution delay separately; never backdate.
- Missing/stale execution marks or incomplete held-position funding pagination block the financial state update.
- When the prior strategy version is detected, preserve its full event ledger and open positions until the first eligible daily scheduled rebalance. At that rebalance, retrieve the outgoing positions' observed funding settlements, close them with fresh marks, then open the new one-long / one-short portfolio. No earlier trades or P&L are rewritten.

## 5. Portfolio paths and costs

### Equal-exposure primary path

- One long at 1.0x NAV and one short at 1.0x NAV.
- Gross target exposure 2.0x NAV; capital is not shared with the alternative path.
- If no asset on either side clears the 39 bp projected daily carry hurdle, retain the prior book and retry on the next scheduled poll; do not silently substitute a below-hurdle asset.

### Risk-matched inverse-volatility alternative

- Uses exactly the same selected long and short and the same decision timestamps.
- Calculate each selected contract's standard deviation over the most recent 30 daily price returns.
- Set base leg weights inversely to each selected contract's 30-day price volatility and normalize the combined absolute weights to 2.0x gross.
- Multiply both leg weights by one common scalar so the alternative portfolio's trailing 60-day price-return standard deviation matches the equal-exposure pair's trailing 60-day price-return standard deviation.
- If selected volatility or either basket's historical volatility is zero/undefined, the alternative is unavailable for that decision; the equal-exposure path remains the primary path.

### Trading costs and funding P&L

- Fees and slippage are execution/accounting costs, not historical Sortino inputs. The projected funding hurdle uses the same base fee/slippage assumption and requires 1.5x round-trip cost coverage.
- Charge the existing paper assumption of an 8 bp fee plus 5 bp base slippage on each entry and exit notional. Publish NAV sensitivity at 0, 2.5, 5 and 10 bp slippage, always including the 8 bp fee.
- At position close, fetch complete observed MEXC funding history for the held contract only. Include settlement timestamps strictly inside the actual holding interval ((t_{entry},t_{exit})).
- Cash-flow proxy:
  \[
  \text{Funding P\&L}=-\text{side sign}\times
  \text{entry notional}\times\sum_j \text{settlement rate}_j.
  \]
  where side sign is +1 for long and -1 for short. Positive rates debit longs and credit shorts; negative rates reverse the transfer.
- The entry-notional proxy is approximate. MEXC's funding formula is based on position value at settlement and the settlement-time fair price; the paper simulator does not claim exact settlement notional without those marks.
- Funding-history pagination for outgoing positions must complete. An API error, malformed record, inconsistent page or pagination limit blocks the close/rebalance; it is never interpreted as zero funding. Per-contract funding metadata lookups used in candidate scanning must also be complete; an API failure blocks the scan rather than skipping a possibly higher-ranked candidate.

## 6. Forward-only boundary and persistence

- Initial simulated NAV is 100 USDT per path. Fractional theoretical positions are used; quantity steps, minimum notionals, order-book depth, actual fills, margin and liquidation capacity are not validated.
- Historical daily candles warm up the 60-return Sortino and volatility series only. No pre-activation P&L, funding or trades are created.
- Public MEXC data is persisted to `market-data`; paper account state, five-minute snapshots and append-only event journal are persisted to `paper-state`; readable reports and SVG equity/drawdown curves are published to `main`.
- Daily watermarks, deterministic event IDs and GitHub Actions single-writer concurrency protect against duplicate decisions and concurrent state updates.
- No live orders, wallet access, private API calls, transfers or testnet operations are used.
