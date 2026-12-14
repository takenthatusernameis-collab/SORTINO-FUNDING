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

At the actual daily execution attempt, obtain one fresh bulk MEXC contract-ticker snapshot. The current funding rate is used only to decide which side a contract may enter:

| Candidate pool | Strict condition | Funding direction |
|---|---:|---|
| Long-eligible | Current funding rate < 0 | Shorts pay longs; a long can receive funding |
| Short-eligible | Current funding rate > 0 | Longs pay shorts; a short can receive funding |
| Ineligible | Rate = 0, missing, invalid or stale | No funding direction advantage can be established |

The contract's next settlement timestamp must satisfy both conditions:

1. It is later than the actual execution timestamp plus a 15-second safety window, reflecting MEXC's documented settlement-processing delay.
2. It is no later than the next daily decision boundary, so the selected position is expected to encounter a funding settlement within its planned daily holding interval.

Ticker timestamp age must be between -30 seconds and 5 minutes. A missing or stale ticker, missing rate, or missing next-settlement time does not become a zero rate; it makes the contract ineligible and is recorded with a reason.

### Selection order

1. Form the long-eligible set from signal-ready contracts with negative current funding and a qualifying next settlement.
2. Select exactly one long: the highest ordinary price-return Sortino within that set; symbol ascending breaks exact ties.
3. Form the short-eligible set from signal-ready contracts with positive current funding and a qualifying next settlement.
4. Select exactly one short: the lowest ordinary price-return Sortino within that set; symbol ascending breaks exact ties.
5. Funding magnitude is not a rank key, score adjustment or separate signal. The only funding-based candidate discrimination is the sign and next-settlement eligibility rule.
6. Both sides must have at least one candidate. If either side is empty, the current daily attempt fails closed, leaves the existing book untouched and does not consume the daily watermark; the next scheduled five-minute poll retries the same daily decision.

**Interpretation:** Funding sign is a market-implied payment direction and a proxy for which side is paying at the snapshot time. It is not a literal measurement of short interest, open interest or the number of short contracts. A current funding rate is dynamic and may change before settlement; eligibility does not guarantee that the selected position will receive funding at the settlement.

## 4. Daily schedule and execution

- Poll every five minutes as best-effort monitoring.
- A decision is due once per newly completed UTC daily candle. Only a GitHub Actions `schedule` event may consume the daily watermark and rebalance.
- Push and manual validation events are snapshot-only; they cannot place, close or reopen the paper positions.
- Use the latest completed daily candle only for signal formation. Open and close at fresh current MEXC fair/mark prices at the actual successful run time. Record signal boundary, actual execution time and execution delay separately; never backdate.
- Missing/stale execution marks or incomplete held-position funding pagination block the financial state update.
- When the prior strategy version is detected, preserve its full event ledger and open positions until the first eligible daily scheduled rebalance. At that rebalance, retrieve the outgoing positions' observed funding settlements, close them with fresh marks, then open the new one-long / one-short portfolio. No earlier trades or P&L are rewritten.

## 5. Portfolio paths and costs

### Equal-exposure primary path

- One long at 1.0x NAV and one short at 1.0x NAV.
- Gross target exposure 2.0x NAV; capital is not shared with the alternative path.
- If no funding-eligible asset exists on either side, retain the prior book and retry on the next scheduled poll; do not silently substitute an ineligible asset.

### Risk-matched inverse-volatility alternative

- Uses exactly the same selected long and short and the same decision timestamps.
- Calculate each selected contract's standard deviation over the most recent 30 daily price returns.
- Set base leg weights inversely to each selected contract's 30-day price volatility and normalize the combined absolute weights to 2.0x gross.
- Multiply both leg weights by one common scalar so the alternative portfolio's trailing 60-day price-return standard deviation matches the equal-exposure pair's trailing 60-day price-return standard deviation.
- If selected volatility or either basket's historical volatility is zero/undefined, the alternative is unavailable for that decision; the equal-exposure path remains the primary path.

### Trading costs and funding P&L

- Fees and slippage are execution/accounting costs, not historical Sortino inputs.
- Charge the existing paper assumption of an 8 bp fee plus 5 bp base slippage on each entry and exit notional. Publish NAV sensitivity at 0, 2.5, 5 and 10 bp slippage, always including the 8 bp fee.
- At position close, fetch complete observed MEXC funding history for the held contract only. Include settlement timestamps strictly inside the actual holding interval ((t_{entry},t_{exit})).
- Cash-flow proxy:
  [
  	ext{Funding P&L}=-	ext{side sign}	imes
  	ext{entry notional}	imessum_j 	ext{settlement rate}_j,
  ]
  where side sign is +1 for long and -1 for short. Positive rates debit longs and credit shorts; negative rates reverse the transfer.
- The entry-notional proxy is approximate. MEXC's funding formula is based on position value at settlement and the settlement-time fair price; the paper simulator does not claim exact settlement notional without those marks.
- Pagination must complete. An API error, malformed record, inconsistent page or pagination limit blocks the close/rebalance; it is never interpreted as zero funding.

## 6. Forward-only boundary and persistence

- Initial simulated NAV is 100 USDT per path. Fractional theoretical positions are used; quantity steps, minimum notionals, order-book depth, actual fills, margin and liquidation capacity are not validated.
- Historical daily candles warm up the 60-return Sortino and volatility series only. No pre-activation P&L, funding or trades are created.
- Public MEXC data is persisted to `market-data`; paper account state, five-minute snapshots and append-only event journal are persisted to `paper-state`; readable reports and SVG equity/drawdown curves are published to `main`.
- Daily watermarks, deterministic event IDs and GitHub Actions single-writer concurrency protect against duplicate decisions and concurrent state updates.
- No live orders, wallet access, private API calls, transfers or testnet operations are used.
