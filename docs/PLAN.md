# Implementation plan and refined execution prompt

## Objective

Create an independent forward-only MEXC paper simulation in SORTINO-FUNDING to test whether the frozen daily Sortino-ranked long/short portfolio continues to receive positive realized funding carry in genuinely new observations. Reuse BAB's proven large-universe public-data acquisition principles and the existing paper-simulation repositories' state, cadence, event-ledger and reporting architecture, but do not inherit BAB's signal, instrument exclusions, engine dependency or account-specific filters.

## Refined prompt used for implementation

> Build a standalone, forward-only, paper-only MEXC USDT-settled perpetual simulation in this repository. Preserve the frozen historical signal exactly: 60 consecutive completed daily close-to-close returns; zero-target annualized Sortino with downside RMS over all 60 returns; long the top 30% by ordinary-return Sortino and short the top 30% by inverted-return Sortino; deterministic symbol tie-break; no positive-score gate; equal 1.0x NAV long and equal 1.0x NAV short; one signal decision per newly completed UTC daily candle; entries/exits are executed at fresh current public marks at the actual run time and actual latency is recorded, never backdated. Funding must be an observed cash flow only, strictly inside each actual holding interval, with positive rates debiting longs and crediting shorts, using the disclosed entry-notional proxy. Do not tune the signal or use funding as a ranking input.
>
> Port and simplify only the proven BAB collection principles: active full-universe contract discovery, bulk ticker retrieval, rate-limited/retrying public API access, rolling per-symbol daily candle history, resume/incremental refresh, per-symbol status/reason codes, missing-data preservation, per-day cross-sectional score/rank snapshots and source manifests. Fail closed on any current-universe candle API error rather than rank a partial API-failed cross-section. Retain every MEXC category; filter settlement denomination to USDT only for a common accounting numeraire. Never copy BAB's beta signal, proxy exclusions, sibling execution engine dependency or order eligibility gates.
>
> Implement a serialized five-minute best-effort monitor with exactly one signal decision per newly completed UTC daily candle. Since Actions can start late, use the completed candle only for signal formation, then execute opens/closes at fresh current ticker marks and record actual execution time and signal-to-execution delay. Never backdate a forward paper trade. Use public MEXC endpoints only. Do not use credentials, private endpoints, wallets, live orders, transfers or testnet. Start with 100 USDT paper NAV and a forward-only P&L clock: history is used only to warm up the signal, never to backdate trades.
>
> Persist public market data on a market-data branch and paper state plus an append-only idempotent event journal on a separate paper-state branch. Persist current universe, per-symbol history and coverage/signal manifests with SHA-256 checksums. Publish readable PAPER_STATUS.md, PAPER_TRADE_JOURNAL.md, separate equal-exposure and risk-matched inverse-volatility equity curves, coverage diagnostics and workflow artifacts. Add deterministic tests for mathematical definitions, event-boundary signs, data gaps, idempotency, and failure handling. A partial data or funding response must not be interpreted as zero or silently substituted. Validate the code locally, and do not claim a forward observation until a scheduled cycle actually completes.

## Architecture decisions

| Concern | Decision | Reason |
|---|---|---|
| Data universe | Active MEXC cross-margin USDT-settled perpetuals, every category | Common USDT accounting without repeating BAB's strategy-specific exclusions |
| Data collection | Bulk catalogue + bulk all-market ticker; per-symbol rolling daily candle requests, with any endpoint failure stopping ranking | Reuses acquisition scalability while keeping the signal's required horizon small |
| Refresh | 61-bar rolling window, 100-bar local retention; repair missing timestamp blocks | Resume after runner loss, preserve a clear readiness contract |
| Daily schedule | */5 * * * * poll; server-clock daily watermark | One daily decision, intraday marks only, retries after incomplete data |
| Main book | Equal-notional 1x long + 1x short | Exact historical portfolio |
| Alternative | Inverse 30-day volatility, risk-matched on the trailing 60-day basket | Same selections; isolates sizing rather than changing signal |
| P&L start | First successfully committed forward execution; initial activation uses one exact-path push marker, later cycles use the five-minute schedule | No look-ahead/backdated paper P&L from historical sample |
| Funding | Query actual settlement history for held names at close; strict open interval | No forecast and no assumed fixed settlement interval |
| Funding notional | Entry-notional proxy | Matches frozen historical accounting, while documenting the absence of exact settlement-time marks |
| Execution | Fractional theoretical fills and explicit fee/slippage assumptions | Prevents a 100 USDT paper portfolio from pretending to satisfy every contract's lot minimum |
| Durable state | market-data and paper-state branches | Separate public observations from financial paper state |
| Concurrency/retries | Actions concurrency lock, one daily watermark, deterministic event IDs | Idempotent recovery and no concurrent writers |
| Output | Status, journal, two SVG curves, per-day score/rank CSV, coverage CSV with symbol history hashes, source manifests, run artifact | Inspectable operational and performance evidence |

## Work sequence

1. Inspect target repository and benchmark repositories; confirm target is empty.
2. Freeze the historical strategy/measurement contract and write a more precise execution prompt.
3. Bootstrap main, plus independent market-data and paper-state branches.
4. Implement a standalone read-only public MEXC adapter with clock, catalogue, bulk tickers, daily klines, funding pagination, throttling and bounded retry.
5. Implement resumable per-symbol 61-bar history and coverage diagnostics. Never forward-fill.
6. Implement daily signal ranking, overlap and breadth rules, equal-notional path, funding cash-flow ledger, estimated costs and risk-matched inverse-volatility shadow path.
7. Add five-minute marking, daily watermark, persistent state, append-only events, run reports, separate equity charts and trade journal.
8. Add automated tests and a serialized GitHub Actions workflow. Persist market data and paper state separately, and publish status only after a successful cycle. Activate once through a push restricted to `activation/ACTIVATE_FORWARD_PAPER`; subsequent cycles use the unchanged five-minute schedule.
9. Verify commit contents, branch topology, workflow syntax and tests where execution is available. The first successful actual paper execution—not the code commit or historical signal boundary—starts forward evidence collection.

## Guardrails and explicit non-goals

- No changes to any other repository, scheduler, automation or account.
- No manual dispatch from this implementation session and no artificial waiting period.
- No live or testnet execution, credentials, wallet balances or private API calls.
- No post-hoc strategy changes, signal optimization, category pruning, positive Sortino filter or candidate substitutions.
- No claims of profitability, executable capacity, exact funding P&L or pristine out-of-sample evidence until supported by actual forward records.
- GitHub Actions cadence is best effort, not a five-minute service guarantee. A retry or platform delay can cause the next decision to occur later; reports must show actual timestamps.
