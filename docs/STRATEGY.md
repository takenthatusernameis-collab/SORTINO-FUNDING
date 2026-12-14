# Frozen strategy and accounting contract

Source: QFR preregistration and historical Sortino/funding carry study dated 2026-12-14. Purpose: prospective paper replication, not strategy optimization or deployment.

## Universe and signal

1. Discover MEXC active cross-margin linear perpetuals: futureType == 1, positionOpenType in {2,3}, state == 0, and apiAllowed != false.
2. The paper portfolio requires quoteCoin == USDT and settleCoin == USDT so that prices, notionals, P&L and funding share one numeraire. Retain all provider categories. Do not copy BAB's stablecoin, ETF, FX, commodity, equity or other category exclusions.
3. At a decision boundary T, require the last 61 completed UTC daily closes, with exact one-day timestamp spacing. They produce 60 simple close-to-close returns. Do not forward-fill, interpolate, or bridge gaps.
4. Sortino target is zero. Downside deviation is sqrt(mean(min(r, 0)^2)) across all 60 returns, then annualize by sqrt(365). If downside RMS is zero, return signed infinity according to the mean; return zero when mean is zero.
5. The long score is Sortino of ordinary returns. The short score is Sortino of inverted returns (-r). Select the top floor(30% * N) on each side, minimum one, with ascending-symbol tie breaks.
6. There is no positive Sortino threshold. No beta, funding-rate, liquidity, category, volatility or post-ranking eligibility filter may alter the equal-weight main selection. If long/short symbols overlap, close the previous book and remain flat for that date; do not substitute names.
7. A cross-section below 100 signal-ready contracts blocks the decision and leaves the daily watermark unconsumed so a later polling cycle can retry after data recovery.

## Portfolio paths

- Primary: 1.0x NAV long and 1.0x NAV short, equal notional within each leg, 2.0x gross, one rebalance per newly completed daily signal. Execution occurs at fresh current public marks at the actual run time; execution time and delay from the signal boundary are recorded.
- Alternative shadow path: inverse 30-day realized-volatility weights normalized separately per leg, then multiply both legs by a common scalar so the trailing 60-day basket volatility matches the equal-weight basket volatility. The alternative uses exactly the same long/short selection and decision timestamps. It is an analysis path, not separate exchange orders.
- If any selected asset has zero/undefined 30-day volatility or either basket has zero realized volatility, the inverse-volatility alternative is unavailable for that decision; the equal-weight strategy still runs.
- Initial simulated NAV is 100 USDT per path. Capital is not shared between paths.

## Returns, funding and costs

- After signal formation, the forward book closes and opens at fresh current MEXC fair/mark prices, never at the earlier daily candle close. The actual execution timestamp is taken from the MEXC server clock after the execution ticker refresh. The signal boundary, actual execution time and execution delay are logged separately to avoid backdating when GitHub Actions starts late.
- Price P&L is side_sign * base_quantity * (exit_mark - entry_mark), where long sign is +1 and short sign is -1.
- Funding history is retrieved only for symbols actually held. Include only observed MEXC settlement timestamps strictly inside (actual_entry_time, actual_exit_time). Events at either boundary are excluded.
- Funding cash flow uses -side_sign * entry_notional * funding_rate. Positive rates debit longs and credit shorts, while negative rates reverse the payment. Funding is never used in ranking or predicted.
- Funding history pagination must complete. An API error or malformed/incomplete response blocks a close/rebalance; it is never interpreted as zero funding. Settled cash flows are reconciled at the next daily rebalance, so five-minute marks can temporarily omit a funding event until reconciliation.
- The notional used in funding is the entry-notional proxy from the historical preregistration. The actual MEXC funding formula uses position value at settlement; without synchronized settlement-time mark/fair prices, the forward simulator must not claim exact funding P&L.
- Estimated trading cost is charged on each entry and exit notional: 8 bp fee plus a base 5 bp slippage per traded side. Report net NAV sensitivities at 0, 2.5, 5 and 10 bp slippage, always adding the 8 bp fee.
- No historical fees, spreads, fills, market impact, depth, funding-notional-at-settlement or lot-size feasibility are fabricated.

## Forward-only and fractional-notional boundary

The paper clock starts when the first scheduled workflow cycle completes successfully. Historical daily bars are signal warm-up only; no pre-activation P&L, funding or trades are created. The portfolio is a fractional theoretical shadow book: it deliberately ignores MEXC contract quantity steps and minimums so that the broad cross-section can be evaluated at 100 USDT. It is not proof that all names could be traded in the market with that account size.

## Failure behavior

- Data refresh is resumable and instrument-specific. Missing or nonconsecutive history makes only that instrument signal-unready, with a reason recorded. Any candle API request error blocks ranking on a partial current-universe response; diagnostics are still persisted.
- If fewer than 100 names are ready, the run fails without advancing the daily watermark. The next five-minute poll retries.
- If an existing or newly selected position lacks a fresh public ticker at the actual execution point, the entire daily rebalance is blocked; no stale candle close or synthetic price is used. A late scheduled run uses the actual fresh mark and records latency, not a backdated entry.
- Funding pagination failure blocks the financial state update; the state branch is only committed after a successful complete cycle.
- A successfully processed overlap date closes old positions and opens no replacements. No candidate substitutions.
- Daily watermarks prevent duplicate decisions. Event IDs prevent duplicate journal append. GitHub Actions concurrency prevents concurrent writers.
