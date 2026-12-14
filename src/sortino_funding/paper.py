"""Forward-only Sortino/funding paper book, persistence, and reporting."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .mexc import DAY_MS, MEXCPublicClient

INITIAL_NAV = 100.0
LOOKBACK_RETURNS = 60
MIN_CANDIDATES = 100
DAILY_ANNUALIZATION = 365
FUNDING_SETTLEMENT_SAFETY_MS = 15_000
LEGACY_STRATEGY_ID = "sortino60-long-top30-short-inverted-top30-v1"
WEEKLY_INTERMEDIATE_STRATEGY_IDS = {
    "sortino60w-top-bull-bottom-bear-single-perpetual-risk-matched-v2",
    "sortino60w-funding-adjusted-side-sortino-single-perpetual-risk-matched-v3",
}
FEE_RATE = 0.0008
BASE_SLIPPAGE_RATE = 0.0005
MARK_MAX_AGE_MS = 300_000
COST_SENSITIVITY_BPS = (0.0, 2.5, 5.0, 10.0)
SNAPSHOT_FIELDS = (
    "timestamp_ms", "timestamp_utc", "equal_nav", "equal_drawdown",
    "inverse_vol_nav", "inverse_vol_drawdown", "mark_status",
)
ACCOUNT_ID = "sortino-funding-mexc-usdt-forward-100-v1"
STRATEGY_ID = "sortino60d-price-sortino-funding-sign-filter-single-perpetual-v4"


class PaperCycleError(RuntimeError):
    """A cycle could not be completed safely; persistent paper state is not advanced."""


def utc_string(timestamp_ms: int) -> str:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sortino_score(returns: list[float], periods_per_year: int = DAILY_ANNUALIZATION) -> float:
    """Zero-target annualized Sortino for the 60-observation price-return signal."""
    if len(returns) != LOOKBACK_RETURNS or any(not math.isfinite(float(x)) for x in returns):
        raise ValueError("Sortino requires exactly 60 finite daily returns")
    mean = statistics.fmean(returns)
    downside_rms = math.sqrt(statistics.fmean(min(float(x), 0.0) ** 2 for x in returns))
    if downside_rms == 0:
        value = math.inf if mean > 0 else -math.inf if mean < 0 else 0.0
    else:
        value = mean / downside_rms
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    return value * math.sqrt(float(periods_per_year))


def _daily_floor_ms(timestamp_ms: int) -> int:
    """Floor a UTC timestamp to the MEXC Day1 00:00 UTC boundary."""
    return (timestamp_ms // DAY_MS) * DAY_MS


def _latest_completed_daily_bar_open_ms(server_ms: int) -> int:
    """Return the open timestamp of the most recently completed UTC Day1 candle."""
    return _daily_floor_ms(server_ms) - DAY_MS


def _daily_decision_due(event_name: str, last_processed_bar_ms: int, decision_time_ms: int) -> bool:
    """Only scheduled GitHub Actions polls may consume a new completed daily close."""
    return event_name == "schedule" and last_processed_bar_ms < decision_time_ms


def build_signal(
    candles: list[dict[str, Any]], symbol: str, bar_ms: int = DAY_MS,
) -> dict[str, Any] | None:
    """Build price-only Sortino scores from 61 consecutive completed daily closes."""
    ordered = sorted(candles, key=lambda row: int(row["timestamp_ms"]))
    if len(ordered) < LOOKBACK_RETURNS + 1:
        return None
    window = ordered[-(LOOKBACK_RETURNS + 1):]
    stamps = [int(row["timestamp_ms"]) for row in window]
    if any(b - a != bar_ms for a, b in zip(stamps, stamps[1:])):
        return None
    closes = [float(row["close"]) for row in window]
    if any(not math.isfinite(x) or x <= 0 for x in closes):
        return None
    returns = [b / a - 1.0 for a, b in zip(closes, closes[1:])]
    if any(not math.isfinite(x) for x in returns):
        return None
    return {
        "symbol": symbol,
        "timestamp_ms": stamps[-1],
        "close": closes[-1],
        "returns": returns,
        "long_score": sortino_score(returns),
        "short_score": sortino_score([-x for x in returns]),
        "volatility_30d": statistics.pstdev(returns[-30:]),
    }


def select_portfolio(
    candidates: list[dict[str, Any]],
    ticker_map: dict[str, dict[str, Any]],
    execution_time_ms: int,
    next_decision_time_ms: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Rank price-only Sortino within side-specific funding-eligible candidate sets.

    Longs require negative current funding (shorts pay longs); shorts require
    positive current funding (longs pay shorts). A qualifying next settlement must
    occur after the execution safety window and before the next daily rebalance.
    Funding rate sign is an eligibility filter, never a Sortino input or rank tie-break.
    """
    if len(candidates) < MIN_CANDIDATES:
        raise PaperCycleError("Signal-ready cross-section below minimum breadth: " + str(len(candidates)))
    long_eligible = []
    short_eligible = []
    diagnostics: dict[str, dict[str, Any]] = {}
    for item in candidates:
        symbol = item["symbol"]
        ticker = ticker_map.get(symbol)
        reason = "FUNDING_TICKER_MISSING"
        rate = None
        next_settle = None
        ticker_age_ms = None
        if ticker is not None:
            ticker_age_ms = execution_time_ms - int(ticker.get("timestamp_ms", 0))
            rate = ticker.get("funding_rate")
            next_settle = ticker.get("next_funding_timestamp_ms")
            if ticker_age_ms < -30_000 or ticker_age_ms > MARK_MAX_AGE_MS:
                reason = "FUNDING_TICKER_STALE"
            elif rate is None or not math.isfinite(float(rate)):
                reason = "FUNDING_RATE_MISSING_OR_INVALID"
            elif next_settle is None:
                reason = "NEXT_FUNDING_SETTLEMENT_MISSING"
            elif int(next_settle) <= execution_time_ms + FUNDING_SETTLEMENT_SAFETY_MS:
                reason = "NO_SETTLEMENT_AFTER_ENTRY_SAFETY_WINDOW"
            elif int(next_settle) > next_decision_time_ms:
                reason = "NEXT_SETTLEMENT_AFTER_NEXT_DAILY_REBALANCE"
            elif float(rate) < 0:
                reason = "LONG_FUNDING_RECEIVER_ELIGIBLE"
                long_eligible.append(item)
            elif float(rate) > 0:
                reason = "SHORT_FUNDING_RECEIVER_ELIGIBLE"
                short_eligible.append(item)
            else:
                reason = "ZERO_FUNDING_RATE"
        diagnostics[symbol] = {
            "funding_filter_status": reason,
            "funding_rate_snapshot": rate,
            "funding_snapshot_timestamp_ms": int(ticker["timestamp_ms"]) if ticker else None,
            "funding_snapshot_age_ms": ticker_age_ms,
            "next_funding_timestamp_ms": int(next_settle) if next_settle is not None else None,
            "long_funding_eligible": item in long_eligible,
            "short_funding_eligible": item in short_eligible,
        }
    if not long_eligible:
        raise PaperCycleError("No price-ready contract has negative funding and an upcoming settlement before the next daily rebalance")
    if not short_eligible:
        raise PaperCycleError("No price-ready contract has positive funding and an upcoming settlement before the next daily rebalance")
    bullish = sorted(long_eligible, key=lambda x: (-x["long_score"], x["symbol"]))
    bearish = sorted(short_eligible, key=lambda x: (x["long_score"], x["symbol"]))
    longs = [bullish[0]]
    shorts = [bearish[0]]
    if longs[0]["symbol"] == shorts[0]["symbol"]:
        raise PaperCycleError("Funding-filtered top long and bottom short ranks overlap; no substitutions are permitted")
    return longs, shorts, diagnostics


def _read_candles(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    output = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            try:
                output.append({
                    "timestamp_ms": int(row["timestamp_ms"]),
                    "open": float(row["open"]), "high": float(row["high"]),
                    "low": float(row["low"]), "close": float(row["close"]),
                    "volume_contracts": float(row.get("volume_contracts") or 0),
                    "turnover_quote": float(row.get("turnover_quote") or 0),
                })
            except (KeyError, TypeError, ValueError):
                continue
    return sorted({int(x["timestamp_ms"]): x for x in output}.values(), key=lambda x: x["timestamp_ms"])


def _write_candles(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "timestamp_ms", "open", "high", "low", "close", "volume_contracts", "turnover_quote"
        ])
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda x: int(x["timestamp_ms"]))[-100:])
    temporary.replace(path)


def _append_rows(path: Path, rows: list[dict[str, Any]], key_field: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = set()
    if path.exists():
        with path.open(newline="", encoding="utf-8") as handle:
            existing = {str(row.get(key_field, "")) for row in csv.DictReader(handle)}
    new_rows = [row for row in rows if str(row.get(key_field, "")) not in existing]
    if not new_rows:
        return 0
    has_header = path.exists() and path.stat().st_size > 0
    fields = list(new_rows[0])
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        if not has_header:
            writer.writeheader()
        writer.writerows(new_rows)
    return len(new_rows)


def _atomic_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "schema_version": 1,
            "account_id": ACCOUNT_ID,
            "strategy_id": STRATEGY_ID,
            "created_at_utc": utc_string(int(datetime.now(timezone.utc).timestamp() * 1000)),
            "initial_nav": INITIAL_NAV,
            "last_processed_bar_ms": 0,  # retained as a legacy daily watermark
            "last_processed_week_ms": 0,
            "last_cycle_at_ms": 0,
            "last_snapshot_at_ms": 0,
            "paths": {
                name: {
                    "positions": [], "price_pnl": 0.0, "funding_pnl": 0.0,
                    "costs": 0.0, "turnover_notional": 0.0, "peak_nav": INITIAL_NAV,
                    "last_nav": INITIAL_NAV, "max_drawdown": 0.0,
                    "gross_exposure_multiple": 0.0, "risk_match_multiplier": 1.0,
                }
                for name in ("equal", "inverse_vol")
            },
            "snapshot_count": 0,
            "last_decision": None,
        }
    state = json.loads(path.read_text(encoding="utf-8"))
    if (
        state.get("schema_version") != 1
        or state.get("account_id") != ACCOUNT_ID
        or state.get("strategy_id") not in {STRATEGY_ID, INTERMEDIATE_STRATEGY_ID, LEGACY_STRATEGY_ID}
    ):
        raise PaperCycleError("Paper-state schema/account/strategy mismatch; refusing to overwrite state")
    if set(state.get("paths", {})) != {"equal", "inverse_vol"}:
        raise PaperCycleError("Paper-state portfolio paths are incomplete")
    try:
        if (
            float(state.get("initial_nav")) != INITIAL_NAV
            or int(state.get("last_processed_bar_ms", -1)) < 0
            or int(state.get("last_processed_week_ms", 0)) < 0
        ):
            raise ValueError("invalid capital or weekly/legacy watermark")
        for path_state in state["paths"].values():
            for field in ("price_pnl", "funding_pnl", "costs", "turnover_notional", "peak_nav", "last_nav", "max_drawdown"):
                if not math.isfinite(float(path_state[field])):
                    raise ValueError("non-finite path field " + field)
            if not isinstance(path_state.get("positions"), list):
                raise ValueError("positions must be a list")
            for position in path_state["positions"]:
                if position.get("side") not in {"long", "short"} or not position.get("symbol"):
                    raise ValueError("malformed position")
                for field in ("quantity_base", "entry_price", "entry_notional", "target_weight"):
                    if not math.isfinite(float(position[field])):
                        raise ValueError("non-finite position field " + field)
    except (TypeError, ValueError, KeyError) as exc:
        raise PaperCycleError("Paper-state contents failed validation; refusing to advance") from exc
    return state


def _save_event(path: Path, event: dict[str, Any], seen: set[str]) -> bool:
    event_id = str(event["event_id"])
    if event_id in seen:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n")
    seen.add(event_id)
    return True


def _load_seen_events(path: Path) -> set[str]:
    seen = set()
    if not path.exists():
        return seen
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                event = json.loads(line)
                event_id = str(event["event_id"])
                if not event_id or event_id in seen:
                    raise ValueError("missing or duplicate event_id")
                seen.add(event_id)
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                raise PaperCycleError("Paper event journal integrity failure at line " + str(line_number)) from exc
    return seen


def _migrate_legacy_candle_layout(data_root: Path) -> int:
    """Move first-activation candles from data/data/candles to canonical data/candles."""
    legacy_dir = data_root / "data" / "candles"
    if not legacy_dir.exists():
        return 0
    canonical_dir = data_root / "candles"
    canonical_dir.mkdir(parents=True, exist_ok=True)
    moved = 0
    for legacy_path in sorted(legacy_dir.glob("*.csv")):
        target = canonical_dir / legacy_path.name
        if target.exists():
            if target.read_bytes() != legacy_path.read_bytes():
                raise PaperCycleError("Conflicting legacy and canonical candle history: " + legacy_path.name)
            legacy_path.unlink()
            continue
        legacy_path.replace(target)
        moved += 1
    return moved


def _history_path(data_root: Path, symbol: str, interval: str = "Week1") -> Path:
    """Return an interval-specific history path, preserving legacy daily observations."""
    filename = symbol.replace("/", "_") + ".csv"
    if interval == "Week1":
        return data_root / "weekly_candles" / filename
    if interval == "Day1":
        path = data_root / "candles" / filename
        legacy_path = data_root / "data" / "candles" / filename
        if not path.exists() and legacy_path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            legacy_path.replace(path)
        return path
    raise ValueError("Unsupported paper candle interval: " + interval)


def _refresh_candles(
    client: MEXCPublicClient, data_root: Path, symbol: str,
    latest_bar_open_ms: int, listing_time_ms: int | None = None,
    interval: str = "Week1", bar_ms: int = WEEK_MS, anchor_ms: int = WEEK_ANCHOR_MS,
) -> tuple[list[dict[str, Any]], str | None]:
    path = _history_path(data_root, symbol, interval)
    rows = _read_candles(path)
    first_required = latest_bar_open_ms - LOOKBACK_RETURNS * bar_ms
    if listing_time_ms:
        listing = int(listing_time_ms)
        if listing < 100_000_000_000:
            listing *= 1_000
        first_required = max(first_required, anchor_ms + ((listing - anchor_ms) // bar_ms) * bar_ms)
    last_required = latest_bar_open_ms
    by_stamp = {int(row["timestamp_ms"]): row for row in rows}
    missing = [
        stamp for stamp in range(first_required, last_required + 1, bar_ms)
        if stamp not in by_stamp
    ]
    error = None
    # Request contiguous missing blocks, not one candle call per bar.
    blocks: list[list[int]] = []
    for stamp in missing:
        if not blocks or stamp != blocks[-1][-1] + bar_ms:
            blocks.append([stamp])
        else:
            blocks[-1].append(stamp)
    for block in blocks:
        try:
            fetched = client.candles(
                symbol,
                start_timestamp_ms=block[0],
                end_timestamp_ms=block[-1] + bar_ms,
                interval=interval,
            )
            for row in fetched:
                by_stamp[int(row["timestamp_ms"])] = row
        except Exception as exc:
            error = type(exc).__name__ + ": " + str(exc)[:180]
            break
    merged = sorted(by_stamp.values(), key=lambda row: int(row["timestamp_ms"]))
    # Persist only a rolling research window; retain enough buffer to repair small gaps.
    _write_candles(path, merged)
    return merged, error


def _portfolio_return_series(
    longs: list[dict[str, Any]], shorts: list[dict[str, Any]],
    long_weights: dict[str, float], short_weights: dict[str, float],
) -> list[float]:
    """Combine the long- and short-side funding-adjusted return streams."""
    series = []
    for index in range(LOOKBACK_RETURNS):
        long_return = sum(long_weights[x["symbol"]] * x["long_returns"][index] for x in longs)
        short_return = sum(short_weights[x["symbol"]] * x["short_returns"][index] for x in shorts)
        series.append(long_return + short_return)
    return series


def inverse_volatility_weights(
    longs: list[dict[str, Any]], shorts: list[dict[str, Any]]
) -> tuple[dict[str, float] | None, dict[str, float] | None, float | None, str | None]:
    """Size the two selected legs inversely to 30-week volatility, then match equal-path risk.

    Initial absolute weights sum to 2.0x gross exposure across the long/short pair.
    A common scalar then matches the 60-week historical portfolio-return standard
    deviation of the inverse-volatility pair to the equal-notional pair.
    """
    selected = longs + shorts
    if len(longs) != 1 or len(shorts) != 1:
        return None, None, None, "Inverse-volatility sizing requires exactly one long and one short"
    for item in longs:
        if not math.isfinite(item["long_volatility_30w"]) or item["long_volatility_30w"] <= 0:
            return None, None, None, "Selected long has zero/undefined 30-week funding-adjusted volatility"
    for item in shorts:
        if not math.isfinite(item["short_volatility_30w"]) or item["short_volatility_30w"] <= 0:
            return None, None, None, "Selected short has zero/undefined 30-week funding-adjusted volatility"
    raw = {
        **{x["symbol"]: 1.0 / x["long_volatility_30w"] for x in longs},
        **{x["symbol"]: 1.0 / x["short_volatility_30w"] for x in shorts},
    }
    raw_total = sum(raw.values())
    if not math.isfinite(raw_total) or raw_total <= 0:
        return None, None, None, "Inverse-volatility weights are non-finite"
    normalization = 2.0 / raw_total
    long_w = {x["symbol"]: raw[x["symbol"]] * normalization for x in longs}
    short_w = {x["symbol"]: raw[x["symbol"]] * normalization for x in shorts}
    equal_series = _portfolio_return_series(
        longs, shorts,
        {x["symbol"]: 1.0 for x in longs},
        {x["symbol"]: 1.0 for x in shorts},
    )
    inv_series = _portfolio_return_series(longs, shorts, long_w, short_w)
    inv_risk = statistics.pstdev(inv_series)
    equal_risk = statistics.pstdev(equal_series)
    if not math.isfinite(inv_risk) or not math.isfinite(equal_risk) or inv_risk <= 0 or equal_risk <= 0:
        return None, None, None, "Trailing 60-week basket volatility is zero or undefined"
    scale = equal_risk / inv_risk
    if not math.isfinite(scale) or scale <= 0:
        return None, None, None, "Equal-risk leverage multiplier is non-finite or non-positive"
    return long_w, short_w, scale, None


def _current_nav(path_state: dict[str, Any], initial_nav: float) -> float:
    return (
        initial_nav + float(path_state["price_pnl"]) + float(path_state["funding_pnl"])
        - float(path_state["costs"])
    )


def _close_positions(
    path_name: str, path_state: dict[str, Any], execution_prices: dict[str, float],
    funding_by_symbol: dict[str, list[dict[str, Any]]], exit_time_ms: int,
    events_path: Path, seen: set[str],
) -> None:
    for position in list(path_state["positions"]):
        symbol = position["symbol"]
        if symbol not in execution_prices:
            raise PaperCycleError("Cannot close held position without a fresh execution mark: " + symbol)
        entry_ms = int(position["entry_time_ms"])
        exit_price = float(execution_prices[symbol])
        sign = 1.0 if position["side"] == "long" else -1.0
        quantity = float(position["quantity_base"])
        price_pnl = sign * quantity * (exit_price - float(position["entry_price"]))
        eligible_funding = [
            row for row in funding_by_symbol.get(symbol, [])
            if entry_ms < int(row["timestamp_ms"]) < exit_time_ms
        ]
        funding_rate_sum = sum(float(row["funding_rate"]) for row in eligible_funding)
        funding_cash = -sign * float(position["entry_notional"]) * funding_rate_sum
        close_notional = abs(quantity * exit_price)
        path_state["price_pnl"] += price_pnl
        path_state["funding_pnl"] += funding_cash
        path_state["costs"] += close_notional * (FEE_RATE + BASE_SLIPPAGE_RATE)
        path_state["turnover_notional"] += close_notional
        _save_event(events_path, {
            "event_id": "close:" + path_name + ":" + symbol + ":" + str(exit_time_ms),
            "event_type": "POSITION_CLOSED",
            "timestamp_ms": exit_time_ms,
            "timestamp_utc": utc_string(exit_time_ms),
            "path": path_name,
            "symbol": symbol,
            "side": position["side"],
            "entry_time_ms": entry_ms,
            "entry_price": position["entry_price"],
            "exit_price": exit_price,
            "quantity_base": quantity,
            "price_pnl_usdt": price_pnl,
            "funding_rate_sum": funding_rate_sum,
            "funding_pnl_usdt": funding_cash,
            "funding_event_count": len(eligible_funding),
            "funding_notional_method": "entry-notional proxy",
            "close_turnover_usdt": close_notional,
            "estimated_cost_usdt": close_notional * (FEE_RATE + BASE_SLIPPAGE_RATE),
        }, seen)
        for row in eligible_funding:
            _save_event(events_path, {
                "event_id": "funding:" + path_name + ":" + symbol + ":" + str(row["timestamp_ms"]),
                "event_type": "FUNDING_SETTLEMENT",
                "timestamp_ms": int(row["timestamp_ms"]),
                "timestamp_utc": utc_string(int(row["timestamp_ms"])),
                "path": path_name,
                "symbol": symbol,
                "side": position["side"],
                "funding_rate": float(row["funding_rate"]),
                "entry_notional_usdt": float(position["entry_notional"]),
                "cash_flow_usdt": -sign * float(position["entry_notional"]) * float(row["funding_rate"]),
                "settlement_timestamp_semantics": "MEXC settleTime event timestamp",
            }, seen)
    path_state["positions"] = []
    path_state["gross_exposure_multiple"] = 0.0
    path_state["risk_match_multiplier"] = 0.0


def _open_positions(
    path_name: str, path_state: dict[str, Any], weights: dict[str, float],
    prices: dict[str, float], entry_time_ms: int, initial_nav: float,
    events_path: Path, seen: set[str],
) -> None:
    nav = _current_nav(path_state, initial_nav)
    if not math.isfinite(nav):
        raise PaperCycleError("Paper NAV is non-finite; refusing new exposure")
    if nav <= 0:
        path_state["positions"] = []
        path_state["gross_exposure_multiple"] = 0.0
        path_state["bankrupt"] = True
        _save_event(events_path, {
            "event_id": "bankrupt:" + path_name + ":" + str(entry_time_ms),
            "event_type": "PAPER_PATH_BANKRUPT",
            "timestamp_ms": entry_time_ms,
            "timestamp_utc": utc_string(entry_time_ms),
            "path": path_name,
            "nav_usdt": nav,
            "message": "Non-positive NAV; future exposure disabled for this shadow path.",
        }, seen)
        return
    if path_state.get("bankrupt"):
        return
    positions = []
    for symbol in sorted(weights):
        weight = float(weights[symbol])
        if weight == 0:
            continue
        price = float(prices[symbol])
        if not math.isfinite(price) or price <= 0:
            raise PaperCycleError("Invalid entry execution mark for " + symbol)
        notional = nav * abs(weight)
        quantity = notional / price
        side = "long" if weight > 0 else "short"
        cost = notional * (FEE_RATE + BASE_SLIPPAGE_RATE)
        path_state["costs"] += cost
        path_state["turnover_notional"] += notional
        position = {
            "symbol": symbol, "side": side, "quantity_base": quantity,
            "entry_price": price, "entry_time_ms": entry_time_ms,
            "entry_notional": notional, "target_weight": weight,
        }
        positions.append(position)
        _save_event(events_path, {
            "event_id": "open:" + path_name + ":" + symbol + ":" + str(entry_time_ms),
            "event_type": "POSITION_OPENED",
            "timestamp_ms": entry_time_ms,
            "timestamp_utc": utc_string(entry_time_ms),
            "path": path_name,
            "symbol": symbol,
            "side": side,
            "entry_price": price,
            "entry_notional_usdt": notional,
            "quantity_base_fractional": quantity,
            "target_weight_of_nav": weight,
            "estimated_entry_cost_usdt": cost,
            "execution_model": "fractional theoretical shadow fill; not exchange-lot executable",
        }, seen)
    path_state["positions"] = positions
    path_state["gross_exposure_multiple"] = sum(abs(float(x["target_weight"])) for x in positions)
    if path_name == "equal":
        path_state["risk_match_multiplier"] = 1.0


def _mark_paths(
    state: dict[str, Any], ticker_map: dict[str, dict[str, Any]], server_ms: int
) -> tuple[bool, str, dict[str, Any]]:
    required = {
        position["symbol"]
        for path_state in state["paths"].values()
        for position in path_state["positions"]
    }
    missing = []
    marks = {}
    for symbol in sorted(required):
        ticker = ticker_map.get(symbol)
        if ticker is None:
            missing.append(symbol + ":MISSING_TICKER")
            continue
        age = server_ms - int(ticker["timestamp_ms"])
        if age < -30_000 or age > MARK_MAX_AGE_MS:
            missing.append(symbol + ":STALE_TICKER:" + str(age))
            continue
        marks[symbol] = float(ticker["mark_price"])
    if missing:
        result = {}
        for name, path_state in state["paths"].items():
            unrealized = float(path_state.get("last_unrealized_pnl", 0.0))
            nav = _current_nav(path_state, float(state["initial_nav"])) + unrealized
            peak = max(float(path_state["peak_nav"]), nav)
            drawdown = nav / peak - 1.0 if peak > 0 else -1.0
            path_state["last_nav"] = nav
            path_state["peak_nav"] = peak
            path_state["max_drawdown"] = min(float(path_state["max_drawdown"]), drawdown)
            result[name] = {"nav": nav, "unrealized_pnl": unrealized, "drawdown": drawdown, "position_count": len(path_state["positions"])}
        return False, "; ".join(missing[:12]), result
    result = {}
    for name, path_state in state["paths"].items():
        unrealized = 0.0
        for position in path_state["positions"]:
            sign = 1.0 if position["side"] == "long" else -1.0
            mark = marks.get(position["symbol"], float(position["entry_price"]))
            unrealized += sign * float(position["quantity_base"]) * (
                mark - float(position["entry_price"])
            )
        nav = _current_nav(path_state, float(state["initial_nav"])) + unrealized
        if not math.isfinite(nav):
            raise PaperCycleError("Non-finite marked NAV for " + name)
        peak = max(float(path_state["peak_nav"]), nav)
        drawdown = nav / peak - 1.0 if peak > 0 else -1.0
        path_state["peak_nav"] = peak
        path_state["last_nav"] = nav
        path_state["max_drawdown"] = min(float(path_state["max_drawdown"]), drawdown)
        result[name] = {
            "nav": nav, "unrealized_pnl": unrealized, "drawdown": drawdown,
            "position_count": len(path_state["positions"]),
        }
    return True, "COMPLETE", result


def _ensure_snapshot_file(path: Path) -> None:
    """Create the durable snapshot journal header before any mark attempt."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.DictWriter(handle, fieldnames=SNAPSHOT_FIELDS).writeheader()


def _append_snapshot(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(SNAPSHOT_FIELDS)
    if path.exists():
        with path.open(newline="", encoding="utf-8") as handle:
            for existing in csv.DictReader(handle):
                if str(existing.get("timestamp_ms")) == str(row["timestamp_ms"]):
                    return
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        if path.stat().st_size == 0:
            writer.writeheader()
        writer.writerow(row)


def _svg_curve(snapshot_path: Path, output_path: Path, nav_key: str, dd_key: str, title: str) -> None:
    """Render NAV and drawdown as separate, time-aligned panels."""
    rows = []
    if snapshot_path.exists():
        with snapshot_path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))[-2_000:]
    points = []
    for row in rows:
        try:
            nav = float(row[nav_key])
            drawdown = float(row[dd_key])
            if math.isfinite(nav) and math.isfinite(drawdown):
                points.append((nav, drawdown))
        except (KeyError, TypeError, ValueError):
            continue
    width, height, margin = 960, 440, 42
    if not points:
        points = [(INITIAL_NAV, 0.0)]
    nav_lo = min(point[0] for point in points)
    nav_hi = max(point[0] for point in points)
    if nav_hi <= nav_lo:
        nav_lo -= 1.0
        nav_hi += 1.0
    dd_lo = min(point[1] for point in points)
    dd_hi = max(point[1] for point in points)
    if dd_hi <= dd_lo:
        dd_lo -= 0.01
        dd_hi += 0.01

    nav_coords = []
    dd_coords = []
    for index, (nav, drawdown) in enumerate(points):
        x = margin + (width - 2 * margin) * index / max(1, len(points) - 1)
        nav_y = 232 - (180 * (nav - nav_lo) / (nav_hi - nav_lo))
        dd_y = 392 - (104 * (drawdown - dd_lo) / (dd_hi - dd_lo))
        nav_coords.append(str(round(x, 2)) + "," + str(round(nav_y, 2)))
        dd_coords.append(str(round(x, 2)) + "," + str(round(dd_y, 2)))

    latest_nav = points[-1][0]
    latest_dd = points[-1][1]
    zero_y = 392 - (104 * (0.0 - dd_lo) / (dd_hi - dd_lo))
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="440" viewBox="0 0 960 440">'
        '<rect width="100%" height="100%" fill="white"/>'
        '<text x="42" y="25" font-family="Arial" font-size="17" font-weight="bold">' + title + '</text>'
        '<text x="42" y="45" font-family="Arial" font-size="12">Equity (USDT)</text>'
        '<line x1="42" y1="232" x2="918" y2="232" stroke="#999"/>'
        '<line x1="42" y1="52" x2="42" y2="232" stroke="#999"/>'
        '<polyline fill="none" stroke="#1769aa" stroke-width="2.2" points="' + " ".join(nav_coords) + '"/>'
        '<text x="42" y="270" font-family="Arial" font-size="12">Drawdown</text>'
        '<line x1="42" y1="' + format(zero_y, ".2f") + '" x2="918" y2="' + format(zero_y, ".2f") + '" stroke="#999" stroke-dasharray="4 3"/>'
        '<line x1="42" y1="286" x2="42" y2="398" stroke="#999"/>'
        '<polyline fill="none" stroke="#b45309" stroke-width="2" points="' + " ".join(dd_coords) + '"/>'
        '<text x="42" y="423" font-family="Arial" font-size="11">First snapshot</text>'
        '<text x="918" y="423" text-anchor="end" font-family="Arial" font-size="11">Latest snapshot</text>'
        '<text x="918" y="25" text-anchor="end" font-family="Arial" font-size="13">NAV '
        + format(latest_nav, ".2f") + ' USDT | current DD ' + format(latest_dd * 100, ".2f") + '%</text>'
        '</svg>'
    )
    output_path.write_text(svg + "\n", encoding="utf-8")


def _read_trade_events(events_path: Path) -> list[dict[str, Any]]:
    """Read the append-only trade ledger without silently dropping malformed records."""
    if not events_path.exists():
        return []
    events = []
    with events_path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise PaperCycleError(
                    "Trade event ledger contains invalid JSON at line " + str(line_number)
                ) from exc
            if not isinstance(event, dict):
                raise PaperCycleError(
                    "Trade event ledger contains a non-object record at line " + str(line_number)
                )
            events.append(event)
    return events


def _trade_records_for_path(
    path_name: str, path_state: dict[str, Any], events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Pair open and close events into path-specific shadow trades."""
    opened: dict[tuple[str, int], dict[str, Any]] = {}
    closed: dict[tuple[str, int], dict[str, Any]] = {}
    for event in events:
        if event.get("path") != path_name:
            continue
        event_type = event.get("event_type")
        if event_type == "POSITION_OPENED":
            try:
                key = (str(event["symbol"]), int(event["timestamp_ms"]))
            except (KeyError, TypeError, ValueError):
                continue
            opened[key] = event
        elif event_type == "POSITION_CLOSED":
            try:
                key = (str(event["symbol"]), int(event["entry_time_ms"]))
            except (KeyError, TypeError, ValueError):
                continue
            closed[key] = event

    current_positions: dict[tuple[str, int], dict[str, Any]] = {}
    for position in path_state.get("positions", []):
        key = (str(position["symbol"]), int(position["entry_time_ms"]))
        current_positions[key] = position
        if key not in opened:
            opened[key] = {
                "symbol": str(position["symbol"]),
                "timestamp_ms": int(position["entry_time_ms"]),
                "side": position["side"],
                "entry_price": position["entry_price"],
                "entry_notional_usdt": position["entry_notional"],
                "quantity_base_fractional": position["quantity_base"],
                "estimated_entry_cost_usdt": 0.0,
            }

    records = []
    for key, entry in opened.items():
        close = closed.get(key)
        current = key in current_positions
        status = "CLOSED" if close else ("OPEN" if current else "UNRECONCILED")
        entry_notional = float(entry.get("entry_notional_usdt", 0.0))
        entry_cost = float(entry.get("estimated_entry_cost_usdt", 0.0))
        exit_cost = float(close.get("estimated_cost_usdt", 0.0)) if close else 0.0
        realized_net = None
        exit_time_ms = None
        exit_price = None
        if close:
            exit_time_ms = int(close["timestamp_ms"])
            exit_price = float(close["exit_price"])
            realized_net = (
                float(close.get("price_pnl_usdt", 0.0))
                + float(close.get("funding_pnl_usdt", 0.0))
                - entry_cost - exit_cost
            )
        entry_time_ms = int(entry.get("timestamp_ms", key[1]))
        records.append({
            "entry_time_ms": entry_time_ms,
            "sort_time_ms": exit_time_ms if exit_time_ms is not None else entry_time_ms,
            "entry_utc": utc_string(entry_time_ms),
            "exit_utc": utc_string(exit_time_ms) if exit_time_ms is not None else None,
            "symbol": str(entry.get("symbol", key[0])),
            "side": str(entry.get("side", "")),
            "status": status,
            "entry_price": float(entry.get("entry_price", 0.0)),
            "quantity": float(entry.get("quantity_base_fractional", current_positions.get(key, {}).get("quantity_base", 0.0))),
            "entry_notional": entry_notional,
            "exit_price": exit_price,
            "net_realized_pnl_usdt": realized_net,
        })

    # A close without its corresponding open event is retained and made visible.
    for key, close in closed.items():
        if key in opened:
            continue
        entry_time_ms = int(close.get("entry_time_ms", 0))
        quantity = float(close.get("quantity_base", 0.0))
        entry_price = float(close.get("entry_price", 0.0))
        records.append({
            "entry_time_ms": entry_time_ms,
            "sort_time_ms": int(close.get("timestamp_ms", entry_time_ms)),
            "entry_utc": utc_string(entry_time_ms),
            "exit_utc": utc_string(int(close["timestamp_ms"])),
            "symbol": str(close.get("symbol", key[0])),
            "side": str(close.get("side", "")),
            "status": "CLOSED (entry event missing)",
            "entry_price": entry_price,
            "quantity": quantity,
            "entry_notional": entry_price * quantity,
            "exit_price": float(close.get("exit_price", 0.0)),
            "net_realized_pnl_usdt": (
                float(close.get("price_pnl_usdt", 0.0))
                + float(close.get("funding_pnl_usdt", 0.0))
                - float(close.get("estimated_cost_usdt", 0.0))
            ),
        })
    records.sort(
        key=lambda item: (int(item["sort_time_ms"]), float(item["entry_notional"])),
        reverse=True,
    )
    return records


def _portfolio_detail_lines(
    path_name: str, path_state: dict[str, Any], events: list[dict[str, Any]],
) -> list[str]:
    """Build readable exposure and recent-trade sections for one paper path."""
    positions = path_state.get("positions", [])
    long_positions = [x for x in positions if x.get("side") == "long"]
    short_positions = [x for x in positions if x.get("side") == "short"]
    long_notional = sum(float(x.get("entry_notional", 0.0)) for x in long_positions)
    short_notional = sum(float(x.get("entry_notional", 0.0)) for x in short_positions)
    net_notional = long_notional - short_notional
    gross_notional = long_notional + short_notional
    net_weight = sum(float(x.get("target_weight", 0.0)) for x in positions)
    gross_weight = sum(abs(float(x.get("target_weight", 0.0))) for x in positions)
    largest = max(positions, key=lambda x: float(x.get("entry_notional", 0.0)), default=None)
    largest_notional = float(largest.get("entry_notional", 0.0)) if largest else 0.0
    largest_weight_pct = abs(float(largest.get("target_weight", 0.0))) * 100 if largest else 0.0

    records = _trade_records_for_path(path_name, path_state, events)
    open_count = sum(1 for x in records if x["status"] == "OPEN")
    closed_count = sum(1 for x in records if x["status"].startswith("CLOSED"))
    unresolved_count = sum(1 for x in records if x["status"] == "UNRECONCILED")
    result = [
        "",
        "#### Exposure (entry-notional basis)",
        "",
        "| Measure | Value |",
        "|---|---:|",
        "| Open positions (long / short) | " + str(len(long_positions)) + " / " + str(len(short_positions)) + " |",
        "| Long entry notional (USDT) | " + format(long_notional, ".4f") + " |",
        "| Short entry notional (USDT) | " + format(short_notional, ".4f") + " |",
        "| Net entry exposure (USDT) | " + format(net_notional, ".4f") + " |",
        "| Gross entry exposure (USDT) | " + format(gross_notional, ".4f") + " |",
        "| Gross entry exposure / initial NAV | " + format(gross_weight, ".4f") + "x |",
        "| Net target weight / initial NAV | " + format(net_weight, ".4f") + "x |",
        "| Largest position (USDT / % NAV) | " + format(largest_notional, ".4f") + " / " + format(largest_weight_pct, ".4f") + "% |",
        "| Average position entry notional (USDT) | " + (format(gross_notional / len(positions), ".4f") if positions else "—") + " |",
        "",
        "#### Trade history",
        "",
        "Ledger totals for this path: **" + str(open_count) + " open**, **" + str(closed_count) + " closed**, **" + str(unresolved_count) + " unreconciled**. The table shows the 15 most recent entries/exits (ties ordered by entry notional).",
        "",
        "| Entry UTC | Exit UTC | Symbol | Side | Status | Entry price | Entry notional (USDT) | Exit price | Net realized P&L (USDT) |",
        "|---|---|---|---|---|---:|---:|---:|---:|",
    ]
    if records:
        for item in records[:15]:
            result.append(
                "| " + item["entry_utc"]
                + " | " + (item["exit_utc"] or "—")
                + " | " + item["symbol"]
                + " | " + item["side"]
                + " | " + item["status"]
                + " | " + format(float(item["entry_price"]), ".8g")
                + " | " + format(float(item["entry_notional"]), ".4f")
                + " | " + (format(float(item["exit_price"]), ".8g") if item["exit_price"] is not None else "—")
                + " | " + (format(float(item["net_realized_pnl_usdt"]), ".4f") if item["net_realized_pnl_usdt"] is not None else "—")
                + " |"
            )
    else:
        result.append("| — | — | — | — | No trades recorded | — | — | — | — |")
    result += [
        "",
        "Open-trade P&L is not shown per symbol because the persisted position ledger stores entry marks; aggregate marked NAV includes current unrealized P&L.",
        "",
        "Complete records: [append-only event ledger](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/events.jsonl) · [current paper positions](https://github.com/takenthatusernameis-collab/SORTINO-FUNDING/blob/paper-state/paper_state.json).",
    ]
    return result


def _build_reports(
    state: dict[str, Any], snapshot_path: Path, report_dir: Path,
    server_ms: int, cycle_status: str, mark_status: str, breadth: dict[str, Any] | None,
) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    events_path = snapshot_path.parent / "events.jsonl"
    trade_events = _read_trade_events(events_path)
    lines = [
        "# Sortino Funding — Forward Paper Status", "",
        "**Status:** " + cycle_status,
        "",
        "**Last public-data cycle:** " + utc_string(server_ms),
        "**Forward activation / first execution:** " + str(state.get("activation_time_utc") or "not started"),
        "**Last weekly signal boundary:** " + str((state.get("last_decision") or {}).get("decision_time_utc") or "not yet processed"),
        "**Last completed weekly candle open:** " + str((state.get("last_decision") or {}).get("signal_bar_open_utc") or "not yet processed"),
        "**Last paper execution:** " + str((state.get("last_decision") or {}).get("execution_time_utc") or "not yet executed"),
        "**Weekly signal-to-execution delay:** " + (
            format(float((state.get("last_decision") or {}).get("execution_delay_ms")) / 3_600_000, ".2f") + " hours"
            if (state.get("last_decision") or {}).get("execution_delay_ms") is not None else "not available"
        ),
        "**Last processed weekly close:** " + (
            utc_string(int(state["last_processed_week_ms"])) if state.get("last_processed_week_ms") else "not yet processed"
        ),
        "**Portfolio decision trigger:** first scheduled five-minute workflow after a completed MEXC Week1 close",
        "**Marking:** " + mark_status,
        "",
        "## Strategy",
        "",
        "Use 60 weekly price-return observations and the complete observed funding settlements mapped to those same weeks. Long total return = price return minus funding; short total return = negative price return plus funding. Calculate separate zero-target annualized Sortino scores for each side, then select the highest-scoring long and highest-scoring short; exactly one USDT perpetual per side. Funding is part of selection and is also accounted for as realized cash flow on held positions. The weekly decision is taken only by the first scheduled five-minute workflow after a completed MEXC Week1 candle. The inverse-volatility pair uses side-specific funding-adjusted 30-week volatility and is scaled to match the equal path's trailing 60-week total-return volatility.",
        "",
        "## Portfolio paths",
        "",
        "| Metric | Equal exposure | Risk-matched inverse volatility |",
        "|---|---:|---:|",
    ]
    metric_rows = {}
    for name, label in (("equal", "Equal exposure"), ("inverse_vol", "Risk-matched inverse volatility")):
        path_state = state["paths"][name]
        unrealized = float(path_state.get("last_unrealized_pnl", 0.0))
        nav = float(path_state["last_nav"])
        metric_rows[name] = {
            "nav": nav, "return_pct": (nav / float(state["initial_nav"]) - 1) * 100,
            "price_pnl": float(path_state["price_pnl"]),
            "funding_pnl": float(path_state["funding_pnl"]),
            "costs": float(path_state["costs"]),
            "turnover": float(path_state["turnover_notional"]),
            "max_drawdown": float(path_state["max_drawdown"]),
            "positions": len(path_state["positions"]),
            "gross_exposure": float(path_state.get("gross_exposure_multiple", 0.0)),
            "risk_match": float(path_state.get("risk_match_multiplier", 1.0)),
        }
    for key, label, fmt in (
        ("nav", "Current marked NAV (USDT)", ".2f"),
        ("return_pct", "Return since activation", ".2f"),
        ("price_pnl", "Realized price P&L (USDT)", ".2f"),
        ("funding_pnl", "Realized funding cash flow (USDT)", ".2f"),
        ("costs", "Estimated costs (USDT)", ".2f"),
        ("turnover", "Cumulative traded notional (USDT)", ".2f"),
        ("max_drawdown", "Maximum marked drawdown", ".2%"),
        ("positions", "Open shadow positions", ".0f"),
        ("gross_exposure", "Gross exposure multiple (x)", ".2f"),
        ("risk_match", "Risk-match multiplier", ".4f"),
    ):
        lines.append("| " + label + " | " + format(metric_rows["equal"][key], fmt) + " | " + format(metric_rows["inverse_vol"][key], fmt) + " |")
    lines += ["", "## Cost sensitivity", "", "| Slippage per traded side | Equal-exposure NAV | Inverse-vol NAV |", "|---:|---:|---:|"]
    for slip_bps in COST_SENSITIVITY_BPS:
        rate = FEE_RATE + slip_bps / 10_000
        navs = []
        for name in ("equal", "inverse_vol"):
            p = state["paths"][name]
            gross = float(state["initial_nav"]) + float(p["price_pnl"]) + float(p["funding_pnl"])
            unrealized = float(p.get("last_unrealized_pnl", 0.0))
            navs.append(gross + unrealized - float(p["turnover_notional"]) * rate)
        lines.append("| " + format(slip_bps, ".1f") + " bp (+ 8 bp fee) | " + format(navs[0], ".2f") + " | " + format(navs[1], ".2f") + " |")
    if state.get("previous_strategy_id") and not state.get("last_decision"):
        lines += [
            "",
            "**Strategy transition:** the prior book remains open until the first scheduled workflow after a completed weekly close. Push/manual validation cycles are snapshot-only; previous positions are then closed with fresh marks and observed funding before the funding-adjusted two-contract book is opened.",
        ]
    if breadth:
        lines += [
            "", "## Latest signal diagnostics", "",
            "- Signal-ready contracts: " + str(breadth.get("signal_ready", 0)),
            "- Long / short selections: " + str(breadth.get("long_count", 0)) + " / " + str(breadth.get("short_count", 0)),
            "- Excluded for candle readiness/errors: " + str(breadth.get("not_ready", 0)),
            "- Weekly ranking: " + str(breadth.get("selection_method", "not available")),
            "- Selected bullish / bearish contracts: " + str(breadth.get("long_symbols", [])) + " / " + str(breadth.get("short_symbols", [])),
            "- Inverse-volatility common leverage multiplier: " + (
                format(float(breadth["risk_match_multiplier"]), ".6f") + "x"
                if breadth.get("risk_match_multiplier") is not None else str(breadth.get("inverse_vol_reason", "not available"))
            ),
        ]
    risk_details = state["paths"]["inverse_vol"].get("risk_diagnostics", {})
    if risk_details:
        lines += [
            "- Equal-path 60-week portfolio return stdev target: " + (
                format(float(risk_details["target_equal_60w_return_stdev"]), ".8f")
                if risk_details.get("target_equal_60w_return_stdev") is not None else "not available"
            ),
            "- Inverse-volatility 60-week stdev before common leverage: " + (
                format(float(risk_details["unscaled_inverse_vol_60w_return_stdev"]), ".8f")
                if risk_details.get("unscaled_inverse_vol_60w_return_stdev") is not None else "not available"
            ),
            "- Inverse-volatility 60-week stdev after common leverage: " + (
                format(float(risk_details["scaled_inverse_vol_60w_return_stdev"]), ".8f")
                if risk_details.get("scaled_inverse_vol_60w_return_stdev") is not None else "not available"
            ),
            "- Absolute risk-match error: " + (
                format(float(risk_details["risk_match_error_pct"]), ".6f") + "%"
                if risk_details.get("risk_match_error_pct") is not None else "not available"
            ),
        ]
    lines += [
        "", "## Equity curves", "",
        "### Equal exposure", "",
        "![Equal-exposure equity and drawdown](equal_exposure_equity_curve.svg)",
    ]
    lines += _portfolio_detail_lines("equal", state["paths"]["equal"], trade_events)
    lines += [
        "",
        "### Risk-matched inverse volatility", "",
        "![Risk-matched inverse-volatility equity and drawdown](inverse_volatility_equity_curve.svg)",
    ]
    lines += _portfolio_detail_lines("inverse_vol", state["paths"]["inverse_vol"], trade_events)
    lines += [
        "",
        "## Interpretation boundary", "",
        "This is a forward paper shadow book, not real exchange execution. Positions use fractional theoretical units and are not lot-size, depth, fill, margin, liquidation or capacity validated. Weekly holdings change only on the first scheduled five-minute workflow after each completed MEXC Week1 candle; other workflow events mark the open book but do not trade. Historical selection uses complete observed funding settlements across the 60 weekly close-to-close return intervals. Funding is converted to a return contribution using the cumulative settlement rates as a constant-notional proxy: positive rates reduce long returns and increase short returns, while negative rates reverse the effect. Forward funding cash flow on held positions is reconciled separately using the entry-notional proxy. Fees/slippage are assumptions (8 bp fee plus the selected slippage sensitivity per traded side). Five-minute Actions polling is best-effort. No live orders or account access are used.",
        "",
        "See [README.md](README.md), [docs/PLAN.md](docs/PLAN.md) and [docs/STRATEGY.md](docs/STRATEGY.md).",
    ]
    (report_dir / "PAPER_STATUS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    _svg_curve(snapshot_path, report_dir / "equal_exposure_equity_curve.svg", "equal_nav", "equal_drawdown", "Sortino Funding — Equal Exposure")
    _svg_curve(snapshot_path, report_dir / "inverse_volatility_equity_curve.svg", "inverse_vol_nav", "inverse_vol_drawdown", "Sortino Funding — Risk-Matched Inverse Volatility")
    journal = ["# Sortino Funding — Paper Trade Journal", "", "Append-only event ledger. The most recent 100 records are shown below.", ""]
    for event in trade_events[-100:]:
        journal.append(
            "- " + str(event.get("timestamp_utc", "")) + " — **" + str(event.get("event_type", "")) +
            "** — " + str(event.get("path", "")) + " — " + str(event.get("symbol", "portfolio")) +
            " — " + json.dumps({k: v for k, v in event.items() if k not in {"event_id", "event_type", "timestamp_utc", "timestamp_ms", "path", "symbol"}}, sort_keys=True)
        )
    (report_dir / "PAPER_TRADE_JOURNAL.md").write_text("\n".join(journal) + "\n", encoding="utf-8")


def run_cycle(
    *,
    market_data_dir: str | Path,
    paper_state_dir: str | Path,
    report_dir: str | Path,
    client: MEXCPublicClient | None = None,
    event_name: str = "manual",
) -> dict[str, Any]:
    """Run one five-minute mark cycle; only scheduled polls may consume a new weekly close."""
    market_root = Path(market_data_dir)
    state_root = Path(paper_state_dir)
    report_root = Path(report_dir)
    market_data = market_root / "data"
    state_path = state_root / "paper_state.json"
    events_path = state_root / "events.jsonl"
    snapshots_path = state_root / "snapshots.csv"
    market_data.mkdir(parents=True, exist_ok=True)
    _migrate_legacy_candle_layout(market_data)
    state_root.mkdir(parents=True, exist_ok=True)
    _ensure_snapshot_file(snapshots_path)
    client = client or MEXCPublicClient()
    state = _load_state(state_path)
    seen = _load_seen_events(events_path)

    server_ms = client.server_time_ms()
    if server_ms <= 0:
        raise PaperCycleError("Invalid MEXC server clock")

    # Preserve the old book and full P&L ledger until the first scheduled weekly
    # execution. Both the original daily strategy and the intermediate price-only
    # weekly strategy migrate to the funding-aware v3 selection contract.
    if state.get("strategy_id") in {LEGACY_STRATEGY_ID, INTERMEDIATE_STRATEGY_ID}:
        state["previous_strategy_id"] = state.get("strategy_id")
        state["strategy_id"] = STRATEGY_ID
        state["strategy_migration_time_utc"] = utc_string(server_ms)
        state["last_previous_strategy_decision"] = state.get("last_decision")
        state["previous_strategy_breadth"] = state.get("latest_breadth")
        state["last_decision"] = None
        state["latest_breadth"] = None
        # Force the funding-aware strategy to evaluate the latest completed week.
        # This is safe on push/manual events because only event_name="schedule"
        # is allowed to perform a weekly rebalance.
        state["last_processed_week_ms"] = 0
    state.setdefault("last_processed_week_ms", 0)
    if state.get("last_decision") and not state.get("activation_timestamp_source"):
        first_execution_ms = int(state["last_decision"]["execution_time_ms"])
        state["activation_time_ms"] = first_execution_ms
        state["activation_time_utc"] = utc_string(first_execution_ms)
        state["activation_timestamp_source"] = "first paper execution"

    state.setdefault("activation_time_ms", server_ms)
    state.setdefault("activation_time_utc", utc_string(server_ms))
    latest_complete_week_open_ms = _latest_completed_week_open_ms(server_ms)
    decision_time_ms = latest_complete_week_open_ms + WEEK_MS
    if decision_time_ms <= 0:
        raise PaperCycleError("Unable to identify latest completed UTC weekly candle")

    cycle_status = "SNAPSHOT_ONLY"
    breadth = state.get("latest_breadth")
    weekly_due = _weekly_decision_due(
        event_name, int(state.get("last_processed_week_ms", 0)), decision_time_ms,
    )
    if weekly_due:
        cycle_status = _run_weekly_decision(
            client, state, market_data, events_path, seen,
            decision_time_ms, latest_complete_week_open_ms,
        )
        breadth = state.get("latest_breadth")

    # Five-minute polling continues to mark the open shadow book between weekly decisions.
    ticker_map = client.tickers()
    server_ms = client.server_time_ms()
    marks_complete, mark_status, marked = _mark_paths(state, ticker_map, server_ms)
    if marks_complete:
        for name in ("equal", "inverse_vol"):
            state["paths"][name]["last_unrealized_pnl"] = marked[name]["unrealized_pnl"]
        equal = marked["equal"]
        inverse = marked["inverse_vol"]
        _append_snapshot(snapshots_path, {
            "timestamp_ms": server_ms,
            "timestamp_utc": utc_string(server_ms),
            "equal_nav": format(equal["nav"], ".12f"),
            "equal_drawdown": format(equal["drawdown"], ".12f"),
            "inverse_vol_nav": format(inverse["nav"], ".12f"),
            "inverse_vol_drawdown": format(inverse["drawdown"], ".12f"),
            "mark_status": "COMPLETE",
        })
        state["snapshot_count"] = int(state.get("snapshot_count", 0)) + 1
        state["last_snapshot_at_ms"] = server_ms
    state["last_cycle_at_ms"] = server_ms
    state["last_cycle_status"] = cycle_status
    state["last_mark_status"] = mark_status
    _atomic_json(state_path, state)
    _build_reports(state, snapshots_path, report_root, server_ms, cycle_status, mark_status, breadth)
    return {
        "status": cycle_status,
        "event_name": event_name,
        "server_time_utc": utc_string(server_ms),
        "latest_completed_week_open_utc": utc_string(latest_complete_week_open_ms),
        "weekly_decision_time_utc": utc_string(decision_time_ms),
        "weekly_decision_due": weekly_due,
        "mark_status": mark_status,
        "snapshot_count": int(state["snapshot_count"]),
        "last_processed_week_ms": int(state.get("last_processed_week_ms", 0)),
        "equal_nav": float(state["paths"]["equal"]["last_nav"]),
        "inverse_vol_nav": float(state["paths"]["inverse_vol"]["last_nav"]),
        "breadth": breadth,
    }


def _run_weekly_decision(
    client: MEXCPublicClient, state: dict[str, Any], market_data: Path,
    events_path: Path, seen: set[str], decision_time_ms: int, latest_bar_open_ms: int,
) -> str:
    """Rebalance once on the first scheduled poll after a completed MEXC Week1 candle."""
    instruments = client.instruments()
    if len(instruments) < MIN_CANDIDATES:
        raise PaperCycleError("Active USDT-settled universe below minimum breadth; no state advanced")
    universe_dir = market_data / "universe"
    universe_dir.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "captured_at_utc": utc_string(client.server_time_ms()),
        "eligible_contract_count": len(instruments),
        "eligibility": "active cross-margin perpetual; USDT quote and settlement; all categories",
        "signal_interval": "Week1",
        "signal_bar_open_utc": utc_string(latest_bar_open_ms),
        "instruments": instruments,
    }
    _atomic_json(universe_dir / "current.json", snapshot)
    _atomic_json(universe_dir / ("snapshot-" + str(decision_time_ms) + ".json"), snapshot)

    held_symbols = {
        position["symbol"]
        for path_state in state["paths"].values()
        for position in path_state["positions"]
    }
    candidates = []
    candidate_candles: dict[str, list[dict[str, Any]]] = {}
    coverage_rows = []
    coverage_by_symbol: dict[str, dict[str, Any]] = {}
    errors = 0
    funding_errors = 0
    coverage_dir = market_data / "coverage"
    coverage_dir.mkdir(parents=True, exist_ok=True)
    latest_coverage_path = coverage_dir / "latest.csv"
    coverage_snapshot_path = coverage_dir / ("weekly-coverage-" + str(decision_time_ms) + ".csv")
    coverage_fields = [
        "symbol", "status", "candle_rows_retained", "latest_weekly_candle_open_ms",
        "candle_sha256", "weekly_price_sortino", "inverted_weekly_price_sortino",
        "long_funding_adjusted_sortino", "short_funding_adjusted_sortino",
        "long_funding_return_contribution_60w", "short_funding_return_contribution_60w",
        "funding_rate_sum_60w", "funding_event_count_60w",
        "long_volatility_30w", "short_volatility_30w",
        "bullish_rank", "bearish_rank", "selected_side",
    ]

    def write_coverage_snapshot() -> str:
        with latest_coverage_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=coverage_fields)
            writer.writeheader()
            writer.writerows(coverage_rows)
        coverage_bytes = latest_coverage_path.read_bytes()
        coverage_snapshot_path.write_bytes(coverage_bytes)
        return hashlib.sha256(coverage_bytes).hexdigest()

    universe_sha256 = hashlib.sha256(
        (universe_dir / ("snapshot-" + str(decision_time_ms) + ".json")).read_bytes()
    ).hexdigest()

    for instrument in instruments:
        symbol = instrument["symbol"]
        try:
            rows, error = _refresh_candles(
                client, market_data, symbol, latest_bar_open_ms,
                instrument.get("create_time_ms") or instrument.get("opening_time_ms"),
                interval="Week1", bar_ms=WEEK_MS, anchor_ms=WEEK_ANCHOR_MS,
            )
            # This first pass validates price history only. No ranking occurs until
            # complete historical funding has also been retrieved for every ready name.
            signal = build_signal(rows, symbol, [], bar_ms=WEEK_MS)
            if signal is not None and int(signal["timestamp_ms"]) != latest_bar_open_ms:
                signal = None
                reason = "LATEST_COMPLETED_WEEKLY_CANDLE_MISSING"
            else:
                reason = "READY" if signal else "INSUFFICIENT_OR_NONCONSECUTIVE_61_WEEKLY_CLOSES"
            if signal:
                candidates.append(signal)
                candidate_candles[symbol] = rows
            if error:
                reason = "CANDLE_API_ERROR: " + error
                errors += 1
            candle_path = _history_path(market_data, symbol, "Week1")
            candle_hash = hashlib.sha256(candle_path.read_bytes()).hexdigest()
            row = {
                "symbol": symbol,
                "status": reason,
                "candle_rows_retained": len(rows),
                "latest_weekly_candle_open_ms": max((int(x["timestamp_ms"]) for x in rows), default=0),
                "candle_sha256": candle_hash,
                "weekly_price_sortino": signal["price_score"] if signal else "",
                "inverted_weekly_price_sortino": signal["inverted_price_score"] if signal else "",
                "long_funding_adjusted_sortino": "",
                "short_funding_adjusted_sortino": "",
                "long_funding_return_contribution_60w": "",
                "short_funding_return_contribution_60w": "",
                "funding_rate_sum_60w": "",
                "funding_event_count_60w": "",
                "long_volatility_30w": "",
                "short_volatility_30w": "",
                "bullish_rank": "",
                "bearish_rank": "",
                "selected_side": "",
            }
            coverage_rows.append(row)
            coverage_by_symbol[symbol] = row
        except Exception as exc:
            errors += 1
            row = {
                "symbol": symbol,
                "status": "CANDLE_ERROR: " + type(exc).__name__ + ": " + str(exc)[:160],
                "candle_rows_retained": 0,
                "latest_weekly_candle_open_ms": 0,
                "candle_sha256": "",
                "weekly_price_sortino": "",
                "inverted_weekly_price_sortino": "",
                "long_funding_adjusted_sortino": "",
                "short_funding_adjusted_sortino": "",
                "long_funding_return_contribution_60w": "",
                "short_funding_return_contribution_60w": "",
                "funding_rate_sum_60w": "",
                "funding_event_count_60w": "",
                "long_volatility_30w": "",
                "short_volatility_30w": "",
                "bullish_rank": "",
                "bearish_rank": "",
                "selected_side": "",
            }
            coverage_rows.append(row)
            coverage_by_symbol[symbol] = row

    if errors:
        coverage_sha256 = write_coverage_snapshot()
        _atomic_json(universe_dir / "latest_manifest.json", {
            "captured_at_utc": utc_string(client.server_time_ms()),
            "signal_interval": "Week1",
            "signal_bar_open_utc": utc_string(latest_bar_open_ms),
            "signal_boundary_utc": utc_string(decision_time_ms),
            "data_status": "WEEKLY_CANDLE_API_INCOMPLETE",
            "active_usdt_settled_perpetuals": len(instruments),
            "signal_ready_before_funding": len(candidates),
            "candle_api_errors": errors,
            "funding_used_for_selection": True,
            "all_asset_categories_preserved": True,
            "universe_snapshot_sha256": universe_sha256,
            "coverage_csv_sha256": coverage_sha256,
            "coverage_snapshot": str(coverage_snapshot_path.relative_to(market_data)),
            "per_symbol_candle_sha256_in_coverage_csv": True,
        })
        raise PaperCycleError(
            "Incomplete current-universe weekly candle acquisition: " + str(errors) +
            " instrument request(s) failed; partial cross-section is not ranked"
        )
    if len(candidates) < MIN_CANDIDATES:
        coverage_sha256 = write_coverage_snapshot()
        _atomic_json(universe_dir / "latest_manifest.json", {
            "captured_at_utc": utc_string(client.server_time_ms()),
            "signal_interval": "Week1",
            "signal_bar_open_utc": utc_string(latest_bar_open_ms),
            "signal_boundary_utc": utc_string(decision_time_ms),
            "data_status": "WEEKLY_SIGNAL_BREADTH_INSUFFICIENT",
            "active_usdt_settled_perpetuals": len(instruments),
            "signal_ready_before_funding": len(candidates),
            "candle_api_errors": 0,
            "funding_used_for_selection": True,
            "all_asset_categories_preserved": True,
            "universe_snapshot_sha256": universe_sha256,
            "coverage_csv_sha256": coverage_sha256,
            "coverage_snapshot": str(coverage_snapshot_path.relative_to(market_data)),
            "per_symbol_candle_sha256_in_coverage_csv": True,
        })
        raise PaperCycleError(
            "Weekly signal-ready universe below " + str(MIN_CANDIDATES) + " (" +
            str(len(candidates)) + " ready of " + str(len(instruments)) +
            "); the weekly watermark remains unconsumed for the next scheduled retry"
        )

    # Align funding settlements to the 60 close-to-close return periods. With MEXC
    # weekly candle opens t[0]..t[60], those periods start at t[1]..t[60] and
    # end one week later, with the final end equal to the completed-week boundary.
    funding_start_ms = latest_bar_open_ms - (LOOKBACK_RETURNS - 1) * WEEK_MS
    ranking_funding_by_symbol: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        symbol = candidate["symbol"]
        try:
            funding_rows = client.funding_history(
                symbol, start_timestamp_ms=funding_start_ms, end_timestamp_ms=decision_time_ms,
            )
            ranking_funding_by_symbol[symbol] = funding_rows
            _append_rows(
                market_data / "funding" / (symbol + ".csv"),
                funding_rows,
                "timestamp_ms",
            )
            enriched = build_signal(candidate_candles[symbol], symbol, funding_rows, bar_ms=WEEK_MS)
            candidate.update(enriched)
            row = coverage_by_symbol[symbol]
            row.update({
                "weekly_price_sortino": enriched["price_score"],
                "inverted_weekly_price_sortino": enriched["inverted_price_score"],
                "long_funding_adjusted_sortino": enriched["long_score"],
                "short_funding_adjusted_sortino": enriched["short_score"],
                "long_funding_return_contribution_60w": -enriched["funding_rate_sum_60w"],
                "short_funding_return_contribution_60w": enriched["funding_rate_sum_60w"],
                "funding_rate_sum_60w": enriched["funding_rate_sum_60w"],
                "funding_event_count_60w": enriched["funding_event_count_60w"],
                "long_volatility_30w": enriched["long_volatility_30w"],
                "short_volatility_30w": enriched["short_volatility_30w"],
            })
        except Exception as exc:
            funding_errors += 1
            coverage_by_symbol[symbol]["status"] = (
                "FUNDING_API_ERROR: " + type(exc).__name__ + ": " + str(exc)[:160]
            )

    if funding_errors:
        coverage_sha256 = write_coverage_snapshot()
        _atomic_json(universe_dir / "latest_manifest.json", {
            "captured_at_utc": utc_string(client.server_time_ms()),
            "signal_interval": "Week1",
            "signal_bar_open_utc": utc_string(latest_bar_open_ms),
            "signal_boundary_utc": utc_string(decision_time_ms),
            "data_status": "WEEKLY_FUNDING_API_INCOMPLETE",
            "active_usdt_settled_perpetuals": len(instruments),
            "signal_ready_before_funding": len(candidates),
            "funding_ready": len(ranking_funding_by_symbol),
            "funding_api_errors": funding_errors,
            "funding_used_for_selection": True,
            "all_asset_categories_preserved": True,
            "universe_snapshot_sha256": universe_sha256,
            "coverage_csv_sha256": coverage_sha256,
            "coverage_snapshot": str(coverage_snapshot_path.relative_to(market_data)),
        })
        raise PaperCycleError(
            "Incomplete 60-week funding acquisition for " + str(funding_errors) +
            " signal-ready contract(s); no partial funding-adjusted ranking is permitted"
        )

    coverage_sha256 = write_coverage_snapshot()
    construction_error = None
    try:
        longs, shorts = select_portfolio(candidates)
    except PaperCycleError as exc:
        construction_error = str(exc)
        longs, shorts = [], []

    signal_dir = market_data / "signals"
    signal_dir.mkdir(parents=True, exist_ok=True)
    bullish_ranked = sorted(candidates, key=lambda x: (-x["long_score"], x["symbol"]))
    bearish_ranked = sorted(candidates, key=lambda x: (-x["short_score"], x["symbol"]))
    bullish_ranks = {item["symbol"]: rank for rank, item in enumerate(bullish_ranked, start=1)}
    bearish_ranks = {item["symbol"]: rank for rank, item in enumerate(bearish_ranked, start=1)}
    long_selected = {item["symbol"] for item in longs}
    short_selected = {item["symbol"] for item in shorts}
    for item in candidates:
        coverage_by_symbol[item["symbol"]].update({
            "bullish_rank": bullish_ranks[item["symbol"]],
            "bearish_rank": bearish_ranks[item["symbol"]],
            "selected_side": (
                "long+short_overlap"
                if item["symbol"] in long_selected and item["symbol"] in short_selected
                else "long" if item["symbol"] in long_selected
                else "short" if item["symbol"] in short_selected
                else ""
            ),
        })
    coverage_sha256 = write_coverage_snapshot()
    signal_path = signal_dir / ("weekly-signal-" + str(decision_time_ms) + ".csv")
    with signal_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "symbol", "weekly_bar_open_ms", "weekly_price_sortino_diagnostic",
            "inverted_weekly_price_sortino_diagnostic",
            "long_funding_adjusted_sortino", "bullish_rank",
            "short_funding_adjusted_sortino", "bearish_rank",
            "funding_rate_sum_60w", "funding_event_count_60w",
            "long_funding_return_contribution_60w", "short_funding_return_contribution_60w",
            "long_volatility_30w", "short_volatility_30w", "selected_side",
        ])
        writer.writeheader()
        for item in sorted(candidates, key=lambda x: x["symbol"]):
            side = (
                "long+short_overlap"
                if item["symbol"] in long_selected and item["symbol"] in short_selected
                else "long" if item["symbol"] in long_selected
                else "short" if item["symbol"] in short_selected
                else ""
            )
            writer.writerow({
                "symbol": item["symbol"],
                "weekly_bar_open_ms": item["timestamp_ms"],
                "weekly_price_sortino_diagnostic": item["price_score"],
                "inverted_weekly_price_sortino_diagnostic": item["inverted_price_score"],
                "long_funding_adjusted_sortino": item["long_score"],
                "bullish_rank": bullish_ranks[item["symbol"]],
                "short_funding_adjusted_sortino": item["short_score"],
                "bearish_rank": bearish_ranks[item["symbol"]],
                "funding_rate_sum_60w": item["funding_rate_sum_60w"],
                "funding_event_count_60w": item["funding_event_count_60w"],
                "long_funding_return_contribution_60w": -item["funding_rate_sum_60w"],
                "short_funding_return_contribution_60w": item["funding_rate_sum_60w"],
                "long_volatility_30w": item["long_volatility_30w"],
                "short_volatility_30w": item["short_volatility_30w"],
                "selected_side": side,
            })

    coverage_sha256 = hashlib.sha256(latest_coverage_path.read_bytes()).hexdigest()
    universe_sha256 = hashlib.sha256(
        (universe_dir / ("snapshot-" + str(decision_time_ms) + ".json")).read_bytes()
    ).hexdigest()
    _atomic_json(universe_dir / "latest_manifest.json", {
        "captured_at_utc": utc_string(client.server_time_ms()),
        "signal_interval": "Week1",
        "signal_bar_open_utc": utc_string(latest_bar_open_ms),
        "signal_boundary_utc": utc_string(decision_time_ms),
        "data_status": "WEEKLY_SIGNAL_READY_EXECUTION_PENDING",
        "active_usdt_settled_perpetuals": len(instruments),
        "signal_ready": len(candidates),
        "candle_api_errors": errors,
        "all_asset_categories_preserved": True,
        "selection_method": "highest funding-adjusted long-side weekly Sortino long; highest funding-adjusted short-side weekly Sortino short",
        "selected_longs": [x["symbol"] for x in longs],
        "selected_shorts": [x["symbol"] for x in shorts],
        "construction_error": construction_error,
        "universe_snapshot_sha256": universe_sha256,
        "coverage_csv_sha256": coverage_sha256,
        "coverage_snapshot": str(coverage_snapshot_path.relative_to(market_data)),
        "signal_snapshot": str(signal_path.relative_to(market_data)),
        "signal_snapshot_sha256": hashlib.sha256(signal_path.read_bytes()).hexdigest(),
        "per_symbol_candle_sha256_in_coverage_csv": True,
    })

    selected_symbols = {x["symbol"] for x in (longs + shorts)} if not construction_error else set()
    execution_symbols = held_symbols | selected_symbols
    execution_tickers = client.tickers()
    execution_time_ms = client.server_time_ms()
    if execution_time_ms <= 0:
        raise PaperCycleError("Invalid MEXC server clock at weekly execution")
    if state.get("activation_timestamp_source") is None and state.get("last_decision") is None:
        state["activation_time_ms"] = execution_time_ms
        state["activation_time_utc"] = utc_string(execution_time_ms)
        state["activation_timestamp_source"] = "first paper execution"
    execution_prices: dict[str, float] = {}
    for symbol in sorted(execution_symbols):
        ticker = execution_tickers.get(symbol)
        if ticker is None:
            raise PaperCycleError("Missing fresh public ticker for weekly execution symbol " + symbol)
        age_ms = execution_time_ms - int(ticker["timestamp_ms"])
        if age_ms < -30_000 or age_ms > MARK_MAX_AGE_MS:
            raise PaperCycleError(
                "Stale public ticker for weekly execution symbol " + symbol + ": age_ms=" + str(age_ms)
            )
        price = float(ticker["mark_price"])
        if not math.isfinite(price) or price <= 0:
            raise PaperCycleError("Invalid public mark price for weekly execution symbol " + symbol)
        execution_prices[symbol] = price

    funding_by_symbol = {}
    for symbol in sorted(held_symbols):
        positions = [
            p for path_state in state["paths"].values()
            for p in path_state["positions"] if p["symbol"] == symbol
        ]
        start_ms = min(int(p["entry_time_ms"]) for p in positions)
        funding_by_symbol[symbol] = client.funding_history(
            symbol, start_timestamp_ms=start_ms, end_timestamp_ms=execution_time_ms
        )
        _append_rows(
            market_data / "funding" / (symbol + ".csv"),
            funding_by_symbol[symbol],
            "timestamp_ms",
        )

    # All public-data, fresh execution-price and funding retrievals must succeed before
    # either path's old portfolio is mutated.
    for name in ("equal", "inverse_vol"):
        _close_positions(
            name, state["paths"][name], execution_prices, funding_by_symbol,
            execution_time_ms, events_path, seen,
        )
        state["paths"][name]["last_unrealized_pnl"] = 0.0
        state["paths"][name].pop("risk_diagnostics", None)

    risk_multiplier = None
    inverse_reason = construction_error
    equal_risk = None
    inverse_unscaled_risk = None
    inverse_scaled_risk = None
    if not construction_error:
        long_item, short_item = longs[0], shorts[0]
        prices = {symbol: execution_prices[symbol] for symbol in selected_symbols}
        equal_weights = {
            long_item["symbol"]: 1.0,
            short_item["symbol"]: -1.0,
        }
        _open_positions(
            "equal", state["paths"]["equal"], equal_weights, prices,
            execution_time_ms, float(state["initial_nav"]), events_path, seen,
        )
        equal_series = _portfolio_return_series(
            longs, shorts,
            {long_item["symbol"]: 1.0},
            {short_item["symbol"]: 1.0},
        )
        equal_risk = statistics.pstdev(equal_series)
        long_vol, short_vol, risk_multiplier, inverse_reason = inverse_volatility_weights(longs, shorts)
        state["paths"]["inverse_vol"]["risk_match_multiplier"] = float(risk_multiplier or 0.0)
        if long_vol is not None and short_vol is not None and risk_multiplier is not None:
            inverse_base_series = _portfolio_return_series(longs, shorts, long_vol, short_vol)
            inverse_unscaled_risk = statistics.pstdev(inverse_base_series)
            inverse_scaled_risk = inverse_unscaled_risk * risk_multiplier
            inverse_weights = {
                **{symbol: weight * risk_multiplier for symbol, weight in long_vol.items()},
                **{symbol: -weight * risk_multiplier for symbol, weight in short_vol.items()},
            }
            _open_positions(
                "inverse_vol", state["paths"]["inverse_vol"], inverse_weights, prices,
                execution_time_ms, float(state["initial_nav"]), events_path, seen,
            )
            state["paths"]["inverse_vol"]["risk_diagnostics"] = {
                "target_equal_60w_return_stdev": equal_risk,
                "unscaled_inverse_vol_60w_return_stdev": inverse_unscaled_risk,
                "scaled_inverse_vol_60w_return_stdev": inverse_scaled_risk,
                "risk_match_error_abs": abs(equal_risk - inverse_scaled_risk),
                "risk_match_error_pct": (
                    abs(equal_risk - inverse_scaled_risk) / equal_risk * 100.0
                    if equal_risk > 0 else None
                ),
                "pre_match_gross_multiple": sum(abs(x) for x in long_vol.values()) + sum(abs(x) for x in short_vol.values()),
                "post_match_gross_multiple": sum(abs(x["target_weight"]) for x in state["paths"]["inverse_vol"]["positions"]),
            }
        else:
            state["paths"]["inverse_vol"]["risk_match_multiplier"] = 0.0
            state["paths"]["inverse_vol"]["gross_exposure_multiple"] = 0.0
            state["paths"]["inverse_vol"]["risk_diagnostics"] = {
                "target_equal_60w_return_stdev": equal_risk,
                "unscaled_inverse_vol_60w_return_stdev": None,
                "scaled_inverse_vol_60w_return_stdev": None,
                "risk_match_error_abs": None,
                "risk_match_error_pct": None,
                "reason": inverse_reason,
            }
    else:
        inverse_reason = construction_error

    breadth = {
        "signal_ready": len(candidates),
        "universe_size": len(instruments),
        "not_ready": len(instruments) - len(candidates),
        "candle_errors": errors,
        "long_count": len(longs),
        "short_count": len(shorts),
        "risk_match_multiplier": risk_multiplier,
        "inverse_vol_reason": inverse_reason,
        "construction_error": construction_error,
        "long_symbols": [x["symbol"] for x in longs],
        "short_symbols": [x["symbol"] for x in shorts],
        "selection_method": "highest funding-adjusted long-side weekly Sortino long; highest funding-adjusted short-side weekly Sortino short",
        "signal_interval": "Week1",
    }
    state["latest_breadth"] = breadth
    state["last_processed_week_ms"] = decision_time_ms
    state["last_decision"] = {
        "decision_time_ms": decision_time_ms,
        "decision_time_utc": utc_string(decision_time_ms),
        "execution_time_ms": execution_time_ms,
        "execution_time_utc": utc_string(execution_time_ms),
        "execution_delay_ms": execution_time_ms - decision_time_ms,
        "signal_bar_open_ms": latest_bar_open_ms,
        "signal_bar_open_utc": utc_string(latest_bar_open_ms),
        "signal_interval": "Week1",
        "signal_ready_count": len(candidates),
        "long_symbols": breadth["long_symbols"],
        "short_symbols": breadth["short_symbols"],
        "construction_error": construction_error,
        "risk_match_multiplier": risk_multiplier,
        "status": "FLAT_CONSTRUCTION_FAILURE" if construction_error else "PORTFOLIO_OPENED",
    }
    _save_event(events_path, {
        "event_id": "weekly-decision:" + STRATEGY_ID + ":" + str(decision_time_ms),
        "event_type": "WEEKLY_DECISION",
        "timestamp_ms": execution_time_ms,
        "timestamp_utc": utc_string(execution_time_ms),
        "signal_interval": "Week1",
        "signal_boundary_ms": decision_time_ms,
        "signal_boundary_utc": utc_string(decision_time_ms),
        "execution_delay_ms": execution_time_ms - decision_time_ms,
        "signal_ready_count": len(candidates),
        "universe_count": len(instruments),
        "long_count": len(longs),
        "short_count": len(shorts),
        "long_symbols": breadth["long_symbols"],
        "short_symbols": breadth["short_symbols"],
        "selection_method": breadth["selection_method"],
        "funding_used_for_selection": True,
        "funding_signal_lookback_weeks": LOOKBACK_RETURNS,
        "funding_api_errors": 0,
        "construction_error": construction_error,
        "inverse_volatility_risk_match_multiplier": risk_multiplier,
        "equal_60w_return_stdev": equal_risk,
        "inverse_vol_unscaled_60w_return_stdev": inverse_unscaled_risk,
        "inverse_vol_scaled_60w_return_stdev": inverse_scaled_risk,
        "funding_used_as_signal": True,
        "funding_signal_definition": "weekly price return minus funding for long; inverse price return plus funding for short",
        "funding_signal_lookback_weeks": LOOKBACK_RETURNS,
        "trigger_event": "schedule",
    }, seen)
    _atomic_json(universe_dir / "latest_manifest.json", {
        "captured_at_utc": utc_string(client.server_time_ms()),
        "signal_interval": "Week1",
        "signal_bar_open_utc": utc_string(latest_bar_open_ms),
        "signal_boundary_utc": utc_string(decision_time_ms),
        "execution_time_utc": utc_string(execution_time_ms),
        "execution_delay_ms": execution_time_ms - decision_time_ms,
        "data_status": "WEEKLY_DECISION_COMPLETE" if not construction_error else "WEEKLY_DECISION_FLAT_CONSTRUCTION_FAILURE",
        "selected_longs": [x["symbol"] for x in longs],
        "selected_shorts": [x["symbol"] for x in shorts],
        "selection_method": breadth["selection_method"],
        "funding_used_for_selection": True,
        "funding_signal_lookback_weeks": LOOKBACK_RETURNS,
        "funding_api_errors": 0,
        "construction_error": construction_error,
        "active_usdt_settled_perpetuals": len(instruments),
        "signal_ready": len(candidates),
        "candle_api_errors": errors,
        "all_asset_categories_preserved": True,
        "data_source": "https://api.mexc.com/api/v1/contract",
        "candle_endpoint": "/api/v1/contract/kline/{symbol}?interval=Week1",
        "universe_snapshot_sha256": universe_sha256,
        "coverage_csv_sha256": coverage_sha256,
        "coverage_snapshot": str(coverage_snapshot_path.relative_to(market_data)),
        "signal_snapshot": str(signal_path.relative_to(market_data)),
        "signal_snapshot_sha256": hashlib.sha256(signal_path.read_bytes()).hexdigest(),
        "per_symbol_candle_sha256_in_coverage_csv": True,
    })
    return (
        "WEEKLY_DECISION_COMPLETE"
        if not construction_error
        else "WEEKLY_DECISION_FLAT_CONSTRUCTION_FAILURE"
    )

