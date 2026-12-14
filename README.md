# Sortino Funding — Forward Paper Simulation

A forward-only, paper-only MEXC USDT-perpetual study of the Sortino-ranked long/short portfolio and its realized funding carry. This repository starts from the frozen historical specification and records genuinely new observations after activation.

## Research design

- At each completed UTC daily close, require 61 consecutive daily closes (60 completed simple returns) for each signal-ready contract.
- Long the top 30% of the cross-section by zero-target Sortino of ordinary returns; short the top 30% by Sortino of inverted returns. There is no positive-score gate. Downside deviation is the RMS of all negative daily returns over the 60-observation window; annualization is sqrt(365). Ties break by symbol.
- Use active cross-margin perpetuals settled in USDT. Preserve all categories; do not impose crypto-only, sector, beta, funding-rate or arbitrary liquidity exclusions. Exclude only contracts that fail the documented contract, settlement, data-continuity, or portfolio-construction requirements.
- Equal-notional main portfolio: 1.0x NAV long and 1.0x NAV short (2.0x gross), rebalanced once per newly completed UTC daily bar.
- Funding is an observed cash flow only, never a signal. Apply signed funding events strictly inside each holding interval; positive rates debit longs and credit shorts. Use the preregistered entry-notional proxy and label it as approximate.
- Keep a separate inverse-volatility shadow path, scaled to match the equal-weight portfolio's trailing realized volatility using the same selections and decision timestamps.

## Simulation and safety boundary

- Public MEXC market-data endpoints only. No API keys, private endpoints, wallet access, real orders, transfers, testnet, or leverage changes.
- $100 USDT initial paper NAV. The wide cross-section cannot necessarily be traded at this capital after venue minimums; the simulator deliberately uses fractional theoretical exposure. It is not an exchange-lot executable simulation.
- 8 bp fee plus 5 bp slippage per traded notional side is the primary cost assumption. Report sensitivity to 0, 2.5, 5 and 10 bp slippage. These are assumptions, not observed fills.
- Five-minute GitHub Actions polling is best-effort monitoring. It does not promise a five-minute service level. A daily portfolio decision occurs once per completed UTC daily candle.
- Missing/stale data, insufficient breadth, long/short overlap, or unreconciled funding blocks the daily rebalance. Never forward-fill, silently replace selected names, or treat failed funding retrieval as zero.
- Paper observations are forward-only from activation. Historical files may warm up the 60-return signal window but may not be used to seed simulated returns or backdated trades.

## Persistence and outputs

- `market-data` branch: current universe snapshots, per-contract rolling daily candles, acquisition manifests and readiness diagnostics.
- `paper-state` branch: account state, portfolio-level five-minute marks, append-only trade/funding/decision event journal.
- `main` branch: `PAPER_STATUS.md`, `PAPER_TRADE_JOURNAL.md`, equal-exposure and risk-matched inverse-volatility equity curves.
- GitHub Actions concurrency serializes writes; daily watermarks and event identifiers make retries idempotent.

## Initial status

The strategy source and operating plan are being installed. The forward paper clock starts only after the scheduled workflow is enabled by this repository's first deployment; no live trade or historical paper result is represented here.

See [docs/PLAN.md](docs/PLAN.md) for the full execution plan and [docs/STRATEGY.md](docs/STRATEGY.md) for the frozen strategy/accounting contract.
