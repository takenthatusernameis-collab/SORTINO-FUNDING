"""Read-only public MEXC Futures API client for the Sortino Funding paper study."""
from __future__ import annotations

import json
import math
import re
import threading
import time
import urllib.error
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Mapping
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://api.mexc.com"
DAY_MS = 86_400_000
MAX_KLINE_ROWS = 2_000
MAX_FUNDING_PAGE_SIZE = 1_000


class MEXCAPIError(RuntimeError):
    """Raised when public market data is malformed, unavailable, or incomplete."""


def _positive_number(value: Any, field: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise MEXCAPIError("Invalid numeric field: " + field) from exc
    if not math.isfinite(result) or result <= 0:
        raise MEXCAPIError("Non-positive or non-finite numeric field: " + field)
    return result


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool):
        raise MEXCAPIError("Invalid integer field: " + field)
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise MEXCAPIError("Invalid integer field: " + field) from exc
    if result < minimum:
        raise MEXCAPIError("Out-of-range integer field: " + field)
    return result


def _rows(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        raise MEXCAPIError("MEXC response is not a JSON object")
    value = payload.get("data")
    if isinstance(value, list):
        if any(not isinstance(row, dict) for row in value):
            raise MEXCAPIError("MEXC response contains a malformed record; refusing partial data")
        return value
    if isinstance(value, dict):
        return [value]
    return []


def _retry_after(value: Any) -> float | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        seconds = float(raw)
    except ValueError:
        try:
            target = parsedate_to_datetime(raw)
            if target.tzinfo is None:
                target = target.replace(tzinfo=timezone.utc)
            seconds = (target - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return None
    return max(0.0, seconds) if math.isfinite(seconds) else None


class MEXCPublicClient:
    """Rate-limited public-only client. It has no authenticated or order methods."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 15.0,
        minimum_interval_seconds: float = 0.25,
        retries: int = 3,
        transport: Any = None,
        sleeper: Any = time.sleep,
        clock: Any = time.monotonic,
    ) -> None:
        if timeout_seconds <= 0 or minimum_interval_seconds < 0 or retries < 0:
            raise ValueError("Invalid HTTP client settings")
        self.timeout_seconds = timeout_seconds
        self.minimum_interval_seconds = minimum_interval_seconds
        self.retries = retries
        self.transport = transport
        self.sleeper = sleeper
        self.clock = clock
        self._lock = threading.Lock()
        self._last_request = 0.0

    def _throttle(self) -> None:
        with self._lock:
            elapsed = self.clock() - self._last_request
            delay = self.minimum_interval_seconds - elapsed
            if delay > 0:
                self.sleeper(delay)
            self._last_request = self.clock()

    def _request(self, path: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        if not path.startswith("/api/v1/contract/") or path.startswith("//"):
            raise MEXCAPIError("Only public MEXC Futures contract endpoints are allowed")
        query = {key: value for key, value in (params or {}).items() if value is not None}
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            self._throttle()
            retry_delay = 0.0
            try:
                if self.transport is not None:
                    status, payload, headers = self.transport(path, query)
                else:
                    url = BASE_URL + path
                    if query:
                        url += "?" + urlencode(query)
                    request = Request(
                        url,
                        headers={"Accept": "application/json", "User-Agent": "sortino-funding-paper/1.0"},
                        method="GET",
                    )
                    with urlopen(request, timeout=self.timeout_seconds) as response:
                        status = int(response.status)
                        headers = response.headers
                        payload = json.loads(response.read(12_000_000).decode("utf-8"))
                if status == 200:
                    if not isinstance(payload, dict):
                        raise MEXCAPIError("MEXC returned a non-object JSON payload")
                    if payload.get("success") is False or str(payload.get("code", "0")) not in {"0", "None"}:
                        code = str(payload.get("code"))
                        message = str(payload.get("message") or payload.get("msg") or "")[:180]
                        if code in {"510", "429"}:
                            last_error = MEXCAPIError("MEXC rate limit: " + code + " " + message)
                            retry_delay = max(60.0 * (2 ** attempt), 0.0)
                        else:
                            raise MEXCAPIError("MEXC API rejected request: " + code + " " + message)
                    else:
                        return payload
                elif status == 429 or status >= 500:
                    last_error = MEXCAPIError("Retryable MEXC HTTP status " + str(status) + " for " + path)
                    retry_delay = max(60.0 if status == 429 else 3.0, _retry_after(headers.get("Retry-After")) or 0.0) * (2 ** attempt)
                else:
                    raise MEXCAPIError("MEXC HTTP status " + str(status) + " for " + path)
            except urllib.error.HTTPError as exc:
                if exc.code != 429 and exc.code < 500:
                    detail = exc.read(400).decode("utf-8", errors="replace")
                    raise MEXCAPIError("MEXC HTTP status " + str(exc.code) + " for " + path + ": " + detail[:180]) from exc
                last_error = exc
                retry_delay = max(60.0 if exc.code == 429 else 3.0, _retry_after(exc.headers.get("Retry-After")) or 0.0) * (2 ** attempt)
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                last_error = exc
                retry_delay = 3.0 * (2 ** attempt)
            if attempt < self.retries:
                self.sleeper(retry_delay)
        raise MEXCAPIError("MEXC request failed after retries: " + str(last_error)) from last_error

    def server_time_ms(self) -> int:
        payload = self._request("/api/v1/contract/ping")
        return _integer(payload.get("data"), "server_time_ms", 1)

    def instruments(self) -> list[dict[str, Any]]:
        """Return the full active cross-margin USDT-settled perpetual set, all categories."""
        raw = _rows(self._request("/api/v1/contract/detail"))
        if not raw:
            raise MEXCAPIError("MEXC contract catalogue is empty")
        output = []
        for row in raw:
            # Malformed eligibility metadata means we cannot prove universe completeness.
            try:
                future_type = _integer(row.get("futureType"), "futureType")
            except MEXCAPIError as exc:
                raise MEXCAPIError("Malformed future type in contract catalogue") from exc
            if future_type != 1:
                continue
            try:
                open_type = _integer(row.get("positionOpenType"), "positionOpenType")
            except MEXCAPIError as exc:
                raise MEXCAPIError("Malformed position-open type for linear future") from exc
            if open_type not in {2, 3}:
                continue
            try:
                state = _integer(row.get("state"), "state")
            except MEXCAPIError as exc:
                raise MEXCAPIError("Malformed state for cross-margin linear future") from exc
            if state != 0 or row.get("apiAllowed") is False:
                continue
            quote = str(row.get("quoteCoin") or "").upper()
            settlement = str(row.get("settleCoin") or "").upper()
            if not quote or not settlement:
                raise MEXCAPIError("Missing quote or settlement currency for active cross-margin future")
            if quote != "USDT" or settlement != "USDT":
                continue
            symbol = str(row.get("symbol") or "").strip()
            if not symbol or re.fullmatch(r"[A-Za-z0-9_-]{1,80}", symbol) is None:
                raise MEXCAPIError("Eligible USDT perpetual has an invalid symbol; refusing partial universe")
            try:
                fee_value = row.get("takerFeeRate")
                fee_value = 0.0008 if fee_value in (None, "") else float(fee_value)
                if not math.isfinite(fee_value) or fee_value < 0:
                    raise MEXCAPIError("Invalid taker fee metadata for " + symbol)
                instrument = {
                    "instrument_id": _integer(row.get("id", row.get("contractId")), "instrument_id", 1),
                    "symbol": symbol,
                    "base_asset": str(row.get("baseCoin") or ""),
                    "quote_asset": quote,
                    "settlement_asset": settlement,
                    "category": str(row.get("underlyingType") or row.get("category") or "unclassified"),
                    "category_labels": row.get("conceptPlate") or [],
                    "display_name": row.get("displayNameEn"),
                    "contract_size": str(_positive_number(row.get("contractSize"), "contractSize")),
                    "taker_fee_rate": str(fee_value),
                    "create_time_ms": row.get("createTime"),
                    "opening_time_ms": row.get("openingTime"),
                }
            except (TypeError, ValueError, MEXCAPIError) as exc:
                raise MEXCAPIError("Malformed metadata for eligible USDT perpetual " + symbol) from exc
            output.append(instrument)
        symbols = [item["symbol"] for item in output]
        if len(set(symbols)) != len(symbols):
            raise MEXCAPIError("MEXC catalogue contains duplicate eligible symbols")
        if not output:
            raise MEXCAPIError("No active cross-margin USDT-settled perpetuals were discovered")
        return sorted(output, key=lambda item: item["symbol"])

    def funding_rate(self, symbol: str) -> dict[str, Any]:
        """Fetch one contract's current funding rate and its settlement cycle metadata."""
        if not symbol or re.fullmatch(r"[A-Za-z0-9_-]{1,80}", symbol) is None:
            raise ValueError("Invalid MEXC funding-rate symbol")
        rows = _rows(self._request("/api/v1/contract/funding_rate/" + symbol))
        if len(rows) != 1:
            raise MEXCAPIError("Missing or ambiguous current funding-rate response for " + symbol)
        row = rows[0]
        if str(row.get("symbol") or "").upper() != symbol.upper():
            raise MEXCAPIError("Funding-rate response symbol mismatch for " + symbol)
        try:
            rate = float(row.get("fundingRate"))
        except (TypeError, ValueError) as exc:
            raise MEXCAPIError("Missing or invalid current funding rate for " + symbol) from exc
        if not math.isfinite(rate):
            raise MEXCAPIError("Non-finite current funding rate for " + symbol)
        cycle_hours = _integer(row.get("collectCycle"), symbol + ".collectCycle", 1)
        if cycle_hours > 24:
            raise MEXCAPIError("Unsupported funding collection cycle for " + symbol)
        return {
            "symbol": symbol,
            "funding_rate": rate,
            "collect_cycle_hours": cycle_hours,
            "next_funding_timestamp_ms": _integer(
                row.get("nextSettleTime"), symbol + ".nextSettleTime", 1
            ),
            "timestamp_ms": _integer(row.get("timestamp"), symbol + ".timestamp", 1),
            "max_funding_rate": (
                None if row.get("maxFundingRate") in (None, "")
                else float(row.get("maxFundingRate"))
            ),
            "min_funding_rate": (
                None if row.get("minFundingRate") in (None, "")
                else float(row.get("minFundingRate"))
            ),
        }

    def tickers(self) -> dict[str, dict[str, Any]]:
        """Fetch all tickers in one bulk public REST call; no per-symbol polling."""
        rows = _rows(self._request("/api/v1/contract/ticker"))
        if not rows:
            raise MEXCAPIError("MEXC bulk ticker response is empty")
        result = {}
        for row in rows:
            symbol = str(row.get("symbol") or "").strip()
            if not symbol:
                continue
            stamp = _integer(row.get("timestamp"), symbol + ".timestamp", 1)
            fair = row.get("fairPrice")
            last = row.get("lastPrice")
            mark = fair if fair not in (None, "", "0", 0) else last
            try:
                result[symbol] = {
                    "symbol": symbol,
                    "timestamp_ms": stamp,
                    "mark_price": _positive_number(mark, symbol + ".mark_price"),
                    "last_price": _positive_number(last if last not in (None, "", "0", 0) else mark, symbol + ".last_price"),
                    "bid_price": float(row.get("bid1") or 0),
                    "ask_price": float(row.get("ask1") or 0),
                    "funding_rate": (
                        None if row.get("fundingRate") in (None, "")
                        else float(row.get("fundingRate"))
                    ),
                    "next_funding_timestamp_ms": (
                        None if row.get("nextSettleTime") in (None, "", 0, "0")
                        else _integer(row.get("nextSettleTime"), symbol + ".nextSettleTime", 1)
                    ),
                }
            except (TypeError, ValueError, MEXCAPIError):
                continue
        if not result:
            raise MEXCAPIError("MEXC bulk ticker payload had no valid ticker rows")
        return result

    def candles(
        self, symbol: str, *, start_timestamp_ms: int, end_timestamp_ms: int, interval: str = "Day1"
    ) -> list[dict[str, Any]]:
        """Fetch daily or weekly OHLCV bars in bounded segments; API kline times are Unix seconds."""
        if not symbol or start_timestamp_ms <= 0 or end_timestamp_ms <= start_timestamp_ms:
            raise ValueError("Invalid candle request window")
        seconds_per_bar = {"Day1": 86_400, "Week1": 604_800}.get(interval)
        if seconds_per_bar is None:
            raise ValueError("Only Day1 and Week1 contract candles are supported")
        cursor = start_timestamp_ms // 1_000
        end_seconds = end_timestamp_ms // 1_000
        output: dict[int, dict[str, Any]] = {}
        while cursor < end_seconds:
            segment_end = min(end_seconds, cursor + seconds_per_bar * MAX_KLINE_ROWS)
            payload = self._request(
                "/api/v1/contract/kline/" + symbol,
                {"interval": interval, "start": cursor, "end": segment_end},
            )
            data = payload.get("data")
            if not isinstance(data, dict):
                raise MEXCAPIError("Malformed kline response for " + symbol)
            names = ("time", "open", "high", "low", "close", "vol", "amount")
            arrays = {name: data.get(name) for name in names}
            if any(not isinstance(value, list) for value in arrays.values()):
                raise MEXCAPIError("Incomplete kline arrays for " + symbol)
            count = len(arrays["time"])
            if any(len(value) != count for value in arrays.values()):
                raise MEXCAPIError("Unequal kline array lengths for " + symbol)
            for index in range(count):
                stamp = _integer(arrays["time"][index], "kline.time", 1) * 1_000
                if not start_timestamp_ms <= stamp < end_timestamp_ms:
                    continue
                volume = float(arrays["vol"][index])
                turnover = float(arrays["amount"][index])
                if not math.isfinite(volume) or volume < 0 or not math.isfinite(turnover) or turnover < 0:
                    raise MEXCAPIError("Invalid kline volume or turnover for " + symbol)
                output[stamp] = {
                    "timestamp_ms": stamp,
                    "open": _positive_number(arrays["open"][index], "kline.open"),
                    "high": _positive_number(arrays["high"][index], "kline.high"),
                    "low": _positive_number(arrays["low"][index], "kline.low"),
                    "close": _positive_number(arrays["close"][index], "kline.close"),
                    "volume_contracts": volume,
                    "turnover_quote": turnover,
                }
            next_cursor = segment_end
            if count >= MAX_KLINE_ROWS:
                latest = max(_integer(value, "kline.time", 1) for value in arrays["time"])
                next_cursor = max(cursor + seconds_per_bar, latest + seconds_per_bar)
            if next_cursor <= cursor:
                raise MEXCAPIError("Kline pagination stalled for " + symbol)
            cursor = next_cursor
        return [output[key] for key in sorted(output)]

    def funding_history(
        self, symbol: str, *, start_timestamp_ms: int, end_timestamp_ms: int,
        page_size: int = MAX_FUNDING_PAGE_SIZE, max_pages: int = 100
    ) -> list[dict[str, Any]]:
        """Return complete observed settlements in (start, end], failing on partial pages."""
        if not symbol or start_timestamp_ms < 0 or end_timestamp_ms <= start_timestamp_ms:
            raise ValueError("Invalid funding history window")
        if not 1 <= page_size <= MAX_FUNDING_PAGE_SIZE or max_pages < 1:
            raise ValueError("Invalid funding pagination settings")
        output: dict[int, dict[str, Any]] = {}
        pagination_complete = False
        previous_page_oldest: int | None = None
        for page_num in range(1, max_pages + 1):
            payload = self._request(
                "/api/v1/contract/funding_rate/history",
                {"symbol": symbol, "page_num": page_num, "page_size": page_size},
            )
            data = payload.get("data")
            if not isinstance(data, dict) or not isinstance(data.get("resultList"), list):
                raise MEXCAPIError("Malformed funding history response for " + symbol)
            raw_records = data["resultList"]
            if any(not isinstance(row, dict) for row in raw_records):
                raise MEXCAPIError("Funding history contains a malformed record for " + symbol)
            records = raw_records
            total_pages = None
            if data.get("totalPage") not in (None, ""):
                total_pages = _integer(data["totalPage"], "funding.totalPage")
            if data.get("currentPage") not in (None, ""):
                current_page = _integer(data["currentPage"], "funding.currentPage", 1)
                if current_page != page_num:
                    raise MEXCAPIError("Funding history page index mismatch for " + symbol)
            if total_pages is not None and page_num > total_pages:
                raise MEXCAPIError("Funding history returned a page beyond totalPage for " + symbol)
            if not records:
                if total_pages is not None and page_num < total_pages:
                    raise MEXCAPIError("Funding history page unexpectedly empty before totalPage for " + symbol)
                pagination_complete = True
                break
            stamps = []
            for row in records:
                stamp = _integer(row.get("settleTime"), "funding.settleTime", 1)
                try:
                    rate = float(row.get("fundingRate"))
                except (TypeError, ValueError) as exc:
                    raise MEXCAPIError("Invalid funding rate for " + symbol) from exc
                if not math.isfinite(rate):
                    raise MEXCAPIError("Non-finite funding rate for " + symbol)
                stamps.append(stamp)
                if start_timestamp_ms < stamp <= end_timestamp_ms:
                    output[stamp] = {
                        "symbol": symbol,
                        "timestamp_ms": stamp,
                        "funding_rate": rate,
                        "collect_cycle": row.get("collectCycle"),
                    }
            if stamps != sorted(stamps, reverse=True) or len(set(stamps)) != len(stamps):
                raise MEXCAPIError("Funding page is not strictly newest-first for " + symbol)
            oldest = min(stamps)
            if previous_page_oldest is not None and max(stamps) >= previous_page_oldest:
                raise MEXCAPIError("Funding pagination contains overlapping or out-of-order pages for " + symbol)
            if oldest <= start_timestamp_ms:
                pagination_complete = True
                break
            if total_pages is not None:
                if page_num >= total_pages:
                    pagination_complete = True
                    break
                if len(records) < page_size:
                    raise MEXCAPIError("Funding page is shorter than page_size before totalPage for " + symbol)
            elif len(records) < page_size:
                pagination_complete = True
                break
            previous_page_oldest = oldest
            if page_num == max_pages:
                raise MEXCAPIError("Funding pagination limit reached for " + symbol)
        if not pagination_complete:
            raise MEXCAPIError("Funding history pagination did not complete for " + symbol)
        return [output[key] for key in sorted(output)]
