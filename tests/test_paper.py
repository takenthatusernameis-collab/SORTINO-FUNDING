from __future__ import annotations

import csv
import hashlib
import math
import statistics
import tempfile
import unittest
from pathlib import Path

from sortino_funding.paper import (
    DAY_MS,
    _latest_completed_daily_bar_open_ms,
    _daily_decision_due,
    _close_positions,
    _ensure_snapshot_file,
    _history_path,
    _load_seen_events,
    _mark_paths,
    _migrate_legacy_candle_layout,
    _save_event,
    build_signal,
    inverse_volatility_weights,
    select_portfolio,
    sortino_score,
)


class DailyScheduleTests(unittest.TestCase):
    def test_daily_decisions_only_run_on_scheduled_poll_after_close(self):
        decision_time = 1_800_000_000_000
        self.assertTrue(_daily_decision_due("schedule", 0, decision_time))
        self.assertFalse(_daily_decision_due("push", 0, decision_time))
        self.assertTrue(_daily_decision_due("push", 0, decision_time, allow_manual_daily_decision=True))
        self.assertFalse(_daily_decision_due("workflow_dispatch", 0, decision_time, allow_manual_daily_decision=True))
        self.assertFalse(_daily_decision_due("push", decision_time, decision_time, allow_manual_daily_decision=True))
        self.assertFalse(_daily_decision_due("schedule", decision_time, decision_time))

    def test_latest_completed_daily_bar_is_utc_midnight_anchored(self):
        probe = 1_800_000_000_000
        daily_open = _latest_completed_daily_bar_open_ms(probe) + DAY_MS
        after_close = daily_open + DAY_MS + 5_000
        self.assertEqual(_latest_completed_daily_bar_open_ms(after_close), daily_open)


class SortinoSignalTests(unittest.TestCase):
    def make_rows(self, returns: list[float], start: int = 1_700_000_000_000):
        closes = [100.0]
        for value in returns:
            closes.append(closes[-1] * (1.0 + value))
        return [
            {
                "timestamp_ms": start + index * DAY_MS,
                "close": close,
            }
            for index, close in enumerate(closes)
        ]

    def test_sortino_zero_downside_is_signed_infinity(self):
        self.assertEqual(sortino_score([0.01] * 60), math.inf)
        self.assertEqual(sortino_score([-0.01] * 60), -math.sqrt(365.0))
        self.assertEqual(sortino_score([0.0] * 60), 0.0)

    def test_json_score_serializes_signed_infinity_without_losing_sortino_value(self):
        from sortino_funding.paper import _json_score
        self.assertEqual(_json_score(math.inf), "Infinity")
        self.assertEqual(_json_score(-math.inf), "-Infinity")
        self.assertEqual(_json_score(1.25), 1.25)

    def test_sortino_uses_downside_rms_over_all_observations(self):
        values = [0.01] * 59 + [-0.02]
        mean = sum(values) / 60
        downside_rms = math.sqrt((0.02 ** 2) / 60)
        self.assertAlmostEqual(sortino_score(values), mean / downside_rms * math.sqrt(365.0))

    def test_signal_requires_61_consecutive_closes(self):
        rows = self.make_rows([0.001 + 0.0001 * math.sin(i / 3.0) for i in range(60)])
        self.assertIsNotNone(build_signal(rows, "ABC_USDT"))
        rows[20]["timestamp_ms"] += 1
        self.assertIsNone(build_signal(rows, "ABC_USDT"))

    def test_signal_uses_daily_price_returns_and_not_funding(self):
        returns = [0.001 + 0.0001 * math.sin(i / 3.0) for i in range(60)]
        rows = self.make_rows(returns)
        signal = build_signal(rows, "ABC_USDT")
        for actual, expected in zip(signal["returns"], returns):
            self.assertAlmostEqual(actual, expected, places=12)
        self.assertAlmostEqual(signal["long_score"], sortino_score(returns))
        self.assertAlmostEqual(signal["short_score"], sortino_score([-x for x in returns]))
        self.assertAlmostEqual(signal["volatility_30d"], statistics.pstdev(returns[-30:]))

    def test_selection_requires_cost_covered_projected_funding_and_preserves_sortino_order(self):
        from sortino_funding.paper import (
            FUNDING_COST_COVERAGE_MULTIPLE, MIN_PROJECTED_FUNDING_RETURN_RATE,
            ROUND_TRIP_COST_RATE,
        )
        now = 1_800_000_000_000
        deadline = now + DAY_MS
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": -float(i), "short_score": float(i)}
            for i in range(100)
        ]
        rates = {
            "S000": -0.0014, "S002": -0.0013,
            "S001": 0.0014, "S003": 0.0013,
        }
        def lookup(symbol):
            return {
                "symbol": symbol,
                "funding_rate": rates.get(symbol, -0.0001 if int(symbol[1:]) % 2 == 0 else 0.0001),
                "timestamp_ms": now,
                "next_funding_timestamp_ms": now + 60 * 60 * 1000,
                "collect_cycle_hours": 8,
            }
        longs, shorts, diagnostics = select_portfolio(candidates, lookup, now, deadline)
        self.assertEqual(longs[0]["symbol"], "S000")
        self.assertEqual(shorts[0]["symbol"], "S003")
        self.assertEqual(diagnostics["S000"]["expected_settlement_count"], 3)
        self.assertAlmostEqual(diagnostics["S000"]["projected_funding_return_rate"], 0.0042)
        self.assertAlmostEqual(diagnostics["S003"]["projected_funding_return_rate"], MIN_PROJECTED_FUNDING_RETURN_RATE)
        self.assertAlmostEqual(ROUND_TRIP_COST_RATE, 0.0026)
        self.assertEqual(FUNDING_COST_COVERAGE_MULTIPLE, 1.5)
        self.assertTrue(diagnostics["S000"]["long_funding_eligible"])
        self.assertTrue(diagnostics["S003"]["short_funding_eligible"])
        self.assertEqual(diagnostics["S003"]["short_funding_filter_status"], "SHORT_FUNDING_CARRY_ELIGIBLE")
        self.assertTrue(diagnostics["S003"]["short_funding_income_above_side_average"])
        self.assertGreater(
            diagnostics["S003"]["short_projected_funding_income_rate"],
            diagnostics["S003"]["short_side_average_funding_income_rate"],
        )
        self.assertEqual(diagnostics["S000"]["long_side_funding_income_sample_count"], 50)
        self.assertEqual(diagnostics["S003"]["short_side_funding_income_sample_count"], 50)

    def test_no_sortino_sign_cutoff_for_either_side(self):
        now = 1_800_000_000_000
        deadline = now + DAY_MS
        candidates = [
            {"symbol": f"P{i:03d}", "long_score": 1.0 + i / 100.0, "short_score": 0.0}
            for i in range(100)
        ]

        def lookup(symbol):
            index = int(symbol[1:4])
            rate = (
                -0.0014 if index == 99 else -0.0001 if index == 98
                else 0.0014 if index == 0 else 0.0010 if index == 1
                else 0.0002
            )
            return {
                "symbol": symbol, "funding_rate": rate, "timestamp_ms": now,
                "next_funding_timestamp_ms": now + 60 * 60 * 1000,
                "collect_cycle_hours": 8,
            }

        longs, shorts, diagnostics = select_portfolio(candidates, lookup, now, deadline)
        self.assertEqual(longs[0]["symbol"], "P099")
        self.assertEqual(shorts[0]["symbol"], "P000")
        self.assertGreater(longs[0]["long_score"], 0)
        self.assertGreater(shorts[0]["long_score"], 0)
        self.assertTrue(diagnostics["P099"]["long_funding_income_above_side_average"])
        self.assertTrue(diagnostics["P000"]["short_funding_income_above_side_average"])

    def test_scan_completion_clock_accepts_later_per_contract_system_timestamps(self):
        scan_start = 1_800_000_000_000
        scan_complete = scan_start + 240_000
        deadline = scan_complete + DAY_MS
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": 100.0 - i, "short_score": i - 100.0}
            for i in range(100)
        ]
        cached = {}
        # Simulate the full serial scan: each MEXC response has its own later
        # system timestamp, while the comparison clock is sampled after the scan.
        for index, item in enumerate(candidates):
            symbol = item["symbol"]
            rate = (
                -0.0014 if index == 0 else -0.0010 if index == 2
                else 0.0014 if index == 99 else 0.0010 if index == 97
                else 0.0
            )
            cached[symbol] = {
                "symbol": symbol,
                "funding_rate": rate,
                "timestamp_ms": scan_start + index * 2_000,
                "next_funding_timestamp_ms": scan_complete + 60 * 60 * 1000,
                "collect_cycle_hours": 8,
            }

        calls = []
        def lookup(symbol):
            calls.append(symbol)
            return cached[symbol]

        longs, shorts, diagnostics = select_portfolio(
            candidates, lookup, scan_complete, deadline,
        )
        self.assertEqual(len(calls), 100)
        self.assertEqual(longs[0]["symbol"], "S000")
        self.assertEqual(shorts[0]["symbol"], "S099")
        self.assertEqual(diagnostics["S000"]["funding_snapshot_age_ms"], 240_000)
        self.assertEqual(diagnostics["S099"]["funding_snapshot_age_ms"], 42_000)
        self.assertEqual(
            {row["funding_snapshot_status"] for row in diagnostics.values()},
            {"FUNDING_SNAPSHOT_READY"},
        )
        self.assertTrue(diagnostics["S000"]["long_funding_eligible"])
        self.assertTrue(diagnostics["S099"]["short_funding_eligible"])
        self.assertEqual(
            sum(row["long_funding_eligible"] for row in diagnostics.values()), 1,
        )
        self.assertEqual(
            sum(row["short_funding_eligible"] for row in diagnostics.values()), 1,
        )

    def test_funding_income_equal_to_side_average_is_not_eligible(self):
        now = 1_800_000_000_000
        deadline = now + DAY_MS
        candidates = [
            {"symbol": f"E{i:03d}", "long_score": -float(i), "short_score": float(i)}
            for i in range(100)
        ]

        def lookup(symbol):
            index = int(symbol[1:])
            if index in {0, 2}:
                rate = -0.0014
            elif index in {97, 99}:
                rate = 0.0014
            else:
                rate = 0.0
            return {
                "symbol": symbol, "funding_rate": rate, "timestamp_ms": now,
                "next_funding_timestamp_ms": now + 60 * 60 * 1000,
                "collect_cycle_hours": 8,
            }

        longs, shorts, diagnostics = select_portfolio(candidates, lookup, now, deadline)
        self.assertFalse(longs)
        self.assertFalse(shorts)
        self.assertEqual(
            diagnostics["E000"]["long_funding_filter_status"],
            "FUNDING_INCOME_NOT_ABOVE_SIDE_AVERAGE",
        )
        self.assertEqual(
            diagnostics["E099"]["short_funding_filter_status"],
            "FUNDING_INCOME_NOT_ABOVE_SIDE_AVERAGE",
        )
        self.assertAlmostEqual(
            diagnostics["E000"]["long_projected_funding_income_rate"],
            diagnostics["E000"]["long_side_average_funding_income_rate"],
        )
        self.assertAlmostEqual(
            diagnostics["E099"]["short_projected_funding_income_rate"],
            diagnostics["E099"]["short_side_average_funding_income_rate"],
        )

    def test_short_scan_uses_immutable_snapshot_after_long_side_failure(self):
        now = 1_800_000_000_000
        deadline = now + DAY_MS
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": float(i), "short_score": -float(i)}
            for i in range(100)
        ]
        def lookup(symbol):
            index = int(symbol[1:])
            rate = (
                -0.0014 if index == 40 else -0.0010 if index == 38
                else 0.0014 if index == 50 else 0.0010 if index == 52
                else 0.0
            )
            return {
                "symbol": symbol, "funding_rate": rate, "timestamp_ms": now,
                "next_funding_timestamp_ms": now + 60 * 60 * 1000,
                "collect_cycle_hours": 8,
            }
        longs, shorts, diagnostics = select_portfolio(candidates, lookup, now, deadline)
        self.assertEqual(longs[0]["symbol"], "S040")
        self.assertEqual(shorts[0]["symbol"], "S050")
        self.assertEqual(
            diagnostics["S050"]["long_funding_filter_status"],
            "FUNDING_SIGN_NOT_NEGATIVE_FOR_LONG",
        )
        self.assertEqual(
            diagnostics["S050"]["short_funding_filter_status"],
            "SHORT_FUNDING_CARRY_ELIGIBLE",
        )
        self.assertEqual(
            diagnostics["S050"]["funding_snapshot_status"],
            "FUNDING_SNAPSHOT_READY",
        )

    def test_nonzero_but_economically_small_funding_is_rejected(self):
        now = 1_800_000_000_000
        deadline = now + DAY_MS
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": -float(i), "short_score": float(i)}
            for i in range(100)
        ]
        def lookup(symbol):
            rate = -0.0005 if int(symbol[1:]) % 2 == 0 else 0.0005
            return {
                "symbol": symbol, "funding_rate": rate, "timestamp_ms": now,
                "next_funding_timestamp_ms": now + 60 * 60 * 1000,
                "collect_cycle_hours": 8,
            }
        longs, shorts, diagnostics = select_portfolio(candidates, lookup, now, deadline)
        self.assertFalse(longs)
        self.assertFalse(shorts)
        self.assertEqual(
            diagnostics["S000"]["long_funding_filter_status"],
            "INSUFFICIENT_PROJECTED_FUNDING_VS_ROUND_TRIP_COST",
        )

    def test_eight_hour_cycle_counts_boundary_settlement_with_schedule_grace(self):
        from sortino_funding.paper import FUNDING_REBALANCE_GRACE_MS
        now = 1_800_000_000_000
        deadline = now + DAY_MS
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": -float(i), "short_score": float(i)}
            for i in range(100)
        ]
        def lookup(symbol):
            index = int(symbol[1:])
            rate = -0.0013 if index == 0 else -0.0001 if index == 2 else 0.0013 if index == 99 else 0.0001
            return {
                "symbol": symbol, "funding_rate": rate, "timestamp_ms": now,
                "next_funding_timestamp_ms": now + 8 * 60 * 60 * 1000,
                "collect_cycle_hours": 8,
            }
        longs, shorts, diagnostics = select_portfolio(candidates, lookup, now, deadline)
        self.assertEqual(longs[0]["symbol"], "S000")
        self.assertEqual(shorts[0]["symbol"], "S099")
        self.assertEqual(diagnostics["S000"]["expected_settlement_count"], 3)
        self.assertEqual(FUNDING_REBALANCE_GRACE_MS, 5 * 60 * 1000)

    def test_cost_hurdle_scales_with_contract_specific_settlement_cycle(self):
        now = 1_800_000_000_000
        deadline = now + DAY_MS
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": -float(i), "short_score": float(i)}
            for i in range(100)
        ]
        def lookup(symbol):
            index = int(symbol[1:])
            if index == 0:
                rate, cycle, next_settle = -0.00065, 4, now + 60 * 60 * 1000
            elif index == 99:
                rate, cycle, next_settle = 0.00065, 4, now + 60 * 60 * 1000
            else:
                rate, cycle, next_settle = (0.0001 if index % 2 else -0.0001), 4, now + 60 * 60 * 1000
            return {
                "symbol": symbol, "funding_rate": rate, "timestamp_ms": now,
                "next_funding_timestamp_ms": next_settle, "collect_cycle_hours": cycle,
            }
        longs, shorts, diagnostics = select_portfolio(candidates, lookup, now, deadline)
        self.assertEqual(longs[0]["symbol"], "S000")
        self.assertEqual(shorts[0]["symbol"], "S099")
        self.assertEqual(diagnostics["S000"]["expected_settlement_count"], 6)
        self.assertAlmostEqual(diagnostics["S000"]["projected_funding_return_rate"], 0.0039)

    def test_missing_stale_or_late_funding_does_not_become_zero_or_eligible(self):
        now = 1_800_000_000_000
        deadline = now + DAY_MS
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": float(i), "short_score": -float(i)}
            for i in range(100)
        ]
        def lookup(symbol):
            index = int(symbol[1:])
            timestamp = now - 600_000 if index == 0 else now
            next_settle = deadline + 6 * 60_000 if index == 1 else now + 60 * 60 * 1000
            rate = -0.001 if index == 0 else 0.001 if index == 1 else 0.0
            return {
                "symbol": symbol, "funding_rate": rate, "timestamp_ms": timestamp,
                "next_funding_timestamp_ms": next_settle, "collect_cycle_hours": 8,
            }
        longs, shorts, diagnostics = select_portfolio(candidates, lookup, now, deadline)
        self.assertFalse(longs)
        self.assertFalse(shorts)
        self.assertEqual(diagnostics["S000"]["long_funding_filter_status"], "STALE_FUNDING_RATE_SNAPSHOT")
        self.assertEqual(diagnostics["S001"]["short_funding_filter_status"], "NO_SETTLEMENT_BEFORE_NEXT_DAILY_REBALANCE")


class FundingAndStateTests(unittest.TestCase):
    def test_history_path_uses_canonical_folder_and_migrates_legacy_location(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_root = Path(temporary) / "data"
            legacy = data_root / "data" / "candles" / "ABC_USDT.csv"
            legacy.parent.mkdir(parents=True)
            legacy.write_text("timestamp_ms,close\\n1,2\\n", encoding="utf-8")
            canonical = _history_path(data_root, "ABC_USDT", interval="Day1")
            self.assertEqual(canonical, data_root / "candles" / "ABC_USDT.csv")
            self.assertTrue(canonical.exists())
            self.assertFalse(legacy.exists())

    def test_batch_candle_layout_migration_moves_all_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_root = Path(temporary) / "data"
            legacy_dir = data_root / "data" / "candles"
            legacy_dir.mkdir(parents=True)
            (legacy_dir / "A_USDT.csv").write_text("a", encoding="utf-8")
            (legacy_dir / "B_USDT.csv").write_text("b", encoding="utf-8")
            self.assertEqual(_migrate_legacy_candle_layout(data_root), 2)
            self.assertEqual((data_root / "candles" / "A_USDT.csv").read_text(), "a")
            self.assertEqual((data_root / "candles" / "B_USDT.csv").read_text(), "b")
            self.assertFalse((legacy_dir / "A_USDT.csv").exists())

    def test_snapshot_journal_header_exists_before_first_valid_mark(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "snapshots.csv"
            _ensure_snapshot_file(path)
            self.assertTrue(path.exists())
            with path.open(newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(reader.fieldnames, [
                    "timestamp_ms", "timestamp_utc", "equal_nav", "equal_drawdown",
                    "inverse_vol_nav", "inverse_vol_drawdown", "mark_status",
                ])
                self.assertEqual(list(reader), [])

    def test_long_funding_sign_and_strict_interval_boundaries(self):
        with tempfile.TemporaryDirectory() as temporary:
            events_path = Path(temporary) / "events.jsonl"
            seen = set()
            entry, exit_ = 1_000, 2_000
            state = {
                "positions": [{
                    "symbol": "ABC_USDT", "side": "long", "quantity_base": 10.0,
                    "entry_price": 100.0, "entry_time_ms": entry, "entry_notional": 1_000.0,
                }],
                "price_pnl": 0.0, "funding_pnl": 0.0, "costs": 0.0,
                "turnover_notional": 0.0,
            }
            funding = {"ABC_USDT": [
                {"timestamp_ms": entry, "funding_rate": 0.50},
                {"timestamp_ms": 1_500, "funding_rate": 0.01},
                {"timestamp_ms": 1_700, "funding_rate": -0.005},
                {"timestamp_ms": exit_, "funding_rate": 0.50},
            ]}
            _close_positions("equal", state, {"ABC_USDT": 110.0}, funding, exit_, events_path, seen)
            self.assertAlmostEqual(state["price_pnl"], 100.0)
            self.assertAlmostEqual(state["funding_pnl"], -5.0)
            self.assertAlmostEqual(state["turnover_notional"], 1_100.0)
            self.assertAlmostEqual(state["costs"], 1_100.0 * 0.0013)
            self.assertEqual(state["positions"], [])

    def test_short_funding_receives_positive_rates(self):
        with tempfile.TemporaryDirectory() as temporary:
            events_path = Path(temporary) / "events.jsonl"
            state = {
                "positions": [{
                    "symbol": "XYZ_USDT", "side": "short", "quantity_base": 5.0,
                    "entry_price": 100.0, "entry_time_ms": 100, "entry_notional": 500.0,
                }],
                "price_pnl": 0.0, "funding_pnl": 0.0, "costs": 0.0,
                "turnover_notional": 0.0,
            }
            _close_positions("equal", state, {"XYZ_USDT": 90.0}, {
                "XYZ_USDT": [{"timestamp_ms": 200, "funding_rate": 0.01}]
            }, 300, events_path, set())
            self.assertAlmostEqual(state["funding_pnl"], 5.0)
            self.assertAlmostEqual(state["price_pnl"], 50.0)

    def test_event_append_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "events.jsonl"
            seen = set()
            event = {"event_id": "once", "event_type": "TEST", "timestamp_ms": 123}
            self.assertTrue(_save_event(path, event, seen))
            self.assertFalse(_save_event(path, event, seen))
            self.assertEqual(_load_seen_events(path), {"once"})
            self.assertEqual(len(path.read_text().splitlines()), 1)

    def test_marking_fails_closed_on_missing_or_stale_quote(self):
        state = {
            "initial_nav": 100.0,
            "paths": {
                name: {
                    "positions": [{
                        "symbol": "ABC_USDT", "side": "long", "quantity_base": 1.0,
                        "entry_price": 10.0, "entry_notional": 10.0, "entry_time_ms": 1,
                    }],
                    "price_pnl": 0.0, "funding_pnl": 0.0, "costs": 0.0,
                    "peak_nav": 100.0, "last_nav": 100.0, "max_drawdown": 0.0,
                }
                for name in ("equal", "inverse_vol")
            },
        }
        complete, reason, _ = _mark_paths(state, {}, 10_000)
        self.assertFalse(complete)
        self.assertIn("MISSING_TICKER", reason)
        ticker = {"ABC_USDT": {"timestamp_ms": 1, "mark_price": 11.0}}
        complete, reason, _ = _mark_paths(state, ticker, 600_000)
        self.assertFalse(complete)
        self.assertIn("STALE_TICKER", reason)

    def test_corrupt_event_journal_blocks_resume(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "events.jsonl"
            path.write_text('{"event_type":"BROKEN"}\\n', encoding="utf-8")
            from sortino_funding.paper import PaperCycleError
            with self.assertRaisesRegex(PaperCycleError, "integrity failure"):
                _load_seen_events(path)



class TradeHistoryReportTests(unittest.TestCase):
    def test_closed_trade_history_pairs_events_and_nets_estimated_costs(self):
        from sortino_funding.paper import _trade_records_for_path

        events = [
            {
                "event_type": "POSITION_OPENED", "path": "equal",
                "timestamp_ms": 1000, "symbol": "ABC_USDT", "side": "long",
                "entry_price": 10.0, "entry_notional_usdt": 100.0,
                "quantity_base_fractional": 10.0,
                "estimated_entry_cost_usdt": 0.1,
            },
            {
                "event_type": "POSITION_CLOSED", "path": "equal",
                "timestamp_ms": 2000, "entry_time_ms": 1000,
                "symbol": "ABC_USDT", "side": "long",
                "entry_price": 10.0, "exit_price": 10.3,
                "quantity_base": 10.0, "price_pnl_usdt": 3.0,
                "funding_pnl_usdt": 1.0, "estimated_cost_usdt": 0.2,
            },
        ]
        records = _trade_records_for_path("equal", {"positions": []}, events)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["status"], "CLOSED")
        self.assertEqual(records[0]["symbol"], "ABC_USDT")
        self.assertAlmostEqual(records[0]["net_realized_pnl_usdt"], 3.7)

    def test_unclosed_trade_is_only_reported_as_open_when_still_in_state(self):
        from sortino_funding.paper import _trade_records_for_path

        event = {
            "event_type": "POSITION_OPENED", "path": "inverse_vol",
            "timestamp_ms": 1000, "symbol": "XYZ_USDT", "side": "short",
            "entry_price": 5.0, "entry_notional_usdt": 25.0,
            "quantity_base_fractional": 5.0,
            "estimated_entry_cost_usdt": 0.05,
        }
        active = {
            "positions": [{
                "symbol": "XYZ_USDT", "side": "short", "entry_time_ms": 1000,
                "entry_price": 5.0, "entry_notional": 25.0,
                "quantity_base": 5.0, "target_weight": -0.25,
            }]
        }
        records = _trade_records_for_path("inverse_vol", active, [event])
        self.assertEqual(records[0]["status"], "OPEN")
        self.assertIsNone(records[0]["net_realized_pnl_usdt"])


class InverseVolatilityTests(unittest.TestCase):
    def test_inverse_vol_weights_are_risk_matched_to_equal_price_return_path(self):
        base = [0.001 * math.sin(i / 3.0) + 0.002 for i in range(60)]
        candidates = [
            {"symbol": "L1", "returns": [x * 0.5 for x in base], "volatility_30d": 0.01},
            {"symbol": "S1", "returns": [-x * 0.8 for x in base], "volatility_30d": 0.02},
        ]
        long_w, short_w, scale, reason = inverse_volatility_weights(candidates[:1], candidates[1:])
        self.assertIsNone(reason)
        self.assertIsNotNone(scale)
        self.assertAlmostEqual(sum(long_w.values()) + sum(short_w.values()), 2.0)
        equal_series = [a - b for a, b in zip(candidates[0]["returns"], candidates[1]["returns"])]
        inv_series = [
            long_w["L1"] * a - short_w["S1"] * b
            for a, b in zip(candidates[0]["returns"], candidates[1]["returns"])
        ]
        self.assertAlmostEqual(
            statistics.pstdev([x * scale for x in inv_series]),
            statistics.pstdev(equal_series),
            places=12,
        )

    def test_zero_price_volatility_disables_only_alternative_path(self):
        candidates = [
            {"symbol": "L1", "returns": [0.001] * 60, "volatility_30d": 0.0},
            {"symbol": "S1", "returns": [-0.001] * 60, "volatility_30d": 0.01},
        ]
        long_w, short_w, scale, reason = inverse_volatility_weights(candidates[:1], candidates[1:])
        self.assertIsNone(long_w)
        self.assertIsNone(short_w)
        self.assertIsNone(scale)
        self.assertIn("zero/undefined", reason)


class ForwardCycleIntegrationTests(unittest.TestCase):
    def test_first_scheduled_daily_cycle_opens_one_pair_and_next_poll_only_marks(self):
        import json
        from sortino_funding.paper import run_cycle

        latest_bar = _latest_completed_daily_bar_open_ms(1_800_000_000_000)
        decision_time = latest_bar + DAY_MS
        now = decision_time + 2_000
        start = latest_bar - 60 * DAY_MS
        series = {}
        instruments = []
        funding_by_symbol = {}
        for index in range(100):
            symbol = f"S{index:03d}_USDT"
            prices = [100.0]
            for day in range(60):
                if index == 0:
                    daily_return = 0.002 + 0.0001 * math.sin(day / 4.0)
                elif index == 99:
                    daily_return = -0.002 + 0.0001 * math.sin((day + 3.0) / 4.0)
                else:
                    daily_return = 0.0005 if day % 2 == 0 else -0.0004
                prices.append(prices[-1] * (1.0 + daily_return))
            rows = [
                {
                    "timestamp_ms": start + day * DAY_MS,
                    "open": close, "high": close * 1.001, "low": close * 0.999,
                    "close": close, "volume_contracts": 1.0, "turnover_quote": close,
                }
                for day, close in enumerate(prices)
            ]
            series[symbol] = rows
            instruments.append({
                "symbol": symbol, "instrument_id": index + 1,
                "create_time_ms": None, "opening_time_ms": None,
                "category": "unclassified",
            })
            funding_by_symbol[symbol] = (
                -0.0015 if index == 0 else 0.0015 if index == 99
                else -0.0002 if index % 2 == 0 else 0.0002
            )

        class FakeClient:
            def __init__(self):
                self.now = now
                self.instrument_calls = 0
                self.candle_calls = 0
                self.ticker_calls = 0
                self.candle_intervals = set()

            def server_time_ms(self):
                return self.now

            def instruments(self):
                self.instrument_calls += 1
                return instruments

            def candles(self, symbol, *, start_timestamp_ms, end_timestamp_ms, interval="Day1"):
                self.candle_calls += 1
                self.candle_intervals.add(interval)
                return [
                    row for row in series[symbol]
                    if start_timestamp_ms <= row["timestamp_ms"] < end_timestamp_ms
                ]

            def funding_history(self, symbol, *, start_timestamp_ms, end_timestamp_ms):
                return []

            def funding_rate(self, symbol):
                return {
                    "symbol": symbol,
                    "funding_rate": funding_by_symbol[symbol],
                    "timestamp_ms": self.now,
                    "next_funding_timestamp_ms": self.now + 60 * 60 * 1000,
                    "collect_cycle_hours": 8,
                }

            def tickers(self):
                self.ticker_calls += 1
                return {
                    symbol: {
                        "symbol": symbol, "timestamp_ms": self.now,
                        "mark_price": rows[-1]["close"] * 1.01,
                        "last_price": rows[-1]["close"] * 1.01,
                        "funding_rate": funding_by_symbol[symbol],
                        "next_funding_timestamp_ms": self.now + 60 * 60 * 1000,
                    }
                    for symbol, rows in series.items()
                }

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            market = root / "market-data"
            state_dir = root / "paper-state"
            reports = root / "reports"
            client = FakeClient()
            first = run_cycle(
                market_data_dir=market, paper_state_dir=state_dir,
                report_dir=reports, client=client, event_name="push",
                allow_manual_daily_decision=True,
            )
            state = json.loads((state_dir / "paper_state.json").read_text())
            self.assertEqual(first["status"], "DAILY_DECISION_COMPLETE")
            self.assertTrue(first["daily_decision_due"])
            self.assertTrue(first["manual_daily_decision_override"])
            self.assertEqual(state["last_decision"]["trigger_event_name"], "push")
            self.assertEqual(state["last_decision"]["decision_trigger"], "one_time_operator_authorized_push")
            self.assertEqual(state["last_processed_bar_ms"], decision_time)
            self.assertEqual(len(state["paths"]["equal"]["positions"]), 2)
            self.assertEqual(len(state["paths"]["inverse_vol"]["positions"]), 2)
            self.assertEqual(state["paths"]["equal"]["positions"][0]["entry_time_ms"], now)
            self.assertEqual(state["paths"]["inverse_vol"]["positions"][0]["entry_time_ms"], now)
            self.assertEqual(state["activation_time_ms"], now)
            self.assertEqual(state["activation_timestamp_source"], "first paper execution")
            self.assertEqual(state["latest_breadth"]["long_symbols"], ["S000_USDT"])
            self.assertEqual(state["latest_breadth"]["short_symbols"], ["S099_USDT"])
            self.assertEqual(state["latest_breadth"]["long_funding_eligible"], 1)
            self.assertEqual(state["latest_breadth"]["short_funding_eligible"], 1)
            self.assertEqual(state["latest_breadth"]["long_side_funding_income_sample_count"], 50)
            self.assertEqual(state["latest_breadth"]["short_side_funding_income_sample_count"], 50)
            self.assertGreater(
                state["latest_breadth"]["selected_long_projected_funding_income_rate"],
                state["latest_breadth"]["long_side_average_funding_income_rate"],
            )
            self.assertGreater(
                state["latest_breadth"]["selected_short_projected_funding_income_rate"],
                state["latest_breadth"]["short_side_average_funding_income_rate"],
            )
            self.assertEqual(state["latest_breadth"]["long_funding_candidates_examined"], 100)
            self.assertEqual(state["latest_breadth"]["short_funding_candidates_examined"], 100)
            self.assertEqual(state["latest_breadth"]["selected_long_expected_settlement_count"], 3)
            self.assertEqual(state["latest_breadth"]["selected_short_expected_settlement_count"], 3)
            self.assertGreaterEqual(
                state["latest_breadth"]["selected_long_funding_cost_coverage_multiple"], 1.5
            )
            self.assertGreaterEqual(
                state["latest_breadth"]["selected_short_funding_cost_coverage_multiple"], 1.5
            )
            self.assertEqual(client.candle_intervals, {"Day1"})
            self.assertEqual(client.instrument_calls, 1)
            self.assertAlmostEqual(
                state["paths"]["inverse_vol"]["risk_diagnostics"]["risk_match_error_pct"], 0.0, places=10
            )
            self.assertAlmostEqual(
                state["paths"]["inverse_vol"]["risk_match_multiplier"],
                state["last_decision"]["risk_match_multiplier"], places=12,
            )
            event_count = len((state_dir / "events.jsonl").read_text().splitlines())
            self.assertEqual(event_count, 5)
            self.assertTrue((market / "data" / "candles" / "S000_USDT.csv").exists())
            self.assertTrue((market / "data" / "signals" / f"daily-signal-{decision_time}.csv").exists())
            manifest = json.loads((market / "data" / "universe" / "latest_manifest.json").read_text())
            self.assertEqual(manifest["funding_snapshots_checked"], 100)
            self.assertEqual(manifest["funding_snapshots_timestamp_fresh"], 100)
            self.assertEqual(manifest["funding_snapshots_stale"], 0)
            self.assertEqual(manifest["execution_time_utc"], state["last_decision"]["execution_time_utc"])
            self.assertEqual(manifest["signal_interval"], "Day1")
            self.assertEqual(manifest["selected_longs"], ["S000_USDT"])
            self.assertEqual(manifest["selected_shorts"], ["S099_USDT"])
            self.assertEqual(manifest["long_side_funding_income_sample_count"], 50)
            self.assertGreater(
                manifest["selected_long_projected_funding_income_rate"],
                manifest["long_side_average_funding_income_rate"],
            )
            coverage_file = market / "data" / "coverage" / f"daily-coverage-{decision_time}.csv"
            self.assertTrue(coverage_file.exists())
            self.assertEqual(
                manifest["coverage_csv_sha256"],
                hashlib.sha256(coverage_file.read_bytes()).hexdigest(),
            )
            with coverage_file.open(newline="", encoding="utf-8") as handle:
                coverage_rows = list(csv.DictReader(handle))
            self.assertEqual(len(coverage_rows), 100)
            self.assertIn("long_side_average_funding_income_rate", coverage_rows[0])
            self.assertIn("short_side_average_funding_income_rate", coverage_rows[0])
            self.assertIn("long_funding_income_above_side_average", coverage_rows[0])
            self.assertIn("short_funding_income_above_side_average", coverage_rows[0])
            with (state_dir / "snapshots.csv").open(newline="", encoding="utf-8") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 1)
            self.assertIn("39.0 bp", (reports / "PAPER_STATUS.md").read_text())

            # Simulate a v5 -> v6 filter-only code revision. A push is snapshot-only:
            # existing positions, event history and the already-consumed daily
            # watermark must be preserved rather than forcing a premature rebalance.
            state["strategy_id"] = "sortino60d-price-sortino-funding-cost-coverage-1_5x-single-perpetual-v5"
            prior_last_decision = json.loads(json.dumps(state["last_decision"]))
            prior_positions = {
                name: json.loads(json.dumps(path_state["positions"]))
                for name, path_state in state["paths"].items()
            }
            prior_events = (state_dir / "events.jsonl").read_bytes()
            state["paths"]["inverse_vol"]["risk_match_multiplier"] = 0.0
            (state_dir / "paper_state.json").write_text(json.dumps(state), encoding="utf-8")
            client.now += 300_000
            second = run_cycle(
                market_data_dir=market, paper_state_dir=state_dir,
                report_dir=reports, client=client, event_name="push",
            )
            state_after = json.loads((state_dir / "paper_state.json").read_text())
            self.assertEqual(second["status"], "SNAPSHOT_ONLY")
            self.assertFalse(second["daily_decision_due"])
            self.assertEqual(client.instrument_calls, 1)
            self.assertEqual(state_after["strategy_id"], "sortino60d-price-sortino-side-average-funding-cost-coverage-1_5x-single-perpetual-v6")
            self.assertEqual(state_after["last_processed_bar_ms"], decision_time)
            self.assertEqual(state_after["last_decision"], prior_last_decision)
            for path_name in ("equal", "inverse_vol"):
                self.assertEqual(state_after["paths"][path_name]["positions"], prior_positions[path_name])
            self.assertEqual((state_dir / "events.jsonl").read_bytes(), prior_events)
            self.assertIn("above-average projected funding income", state_after["strategy_revision_note"])
            self.assertAlmostEqual(
                state_after["paths"]["inverse_vol"]["risk_match_multiplier"],
                state_after["last_decision"]["risk_match_multiplier"], places=12,
            )
            self.assertEqual(len(state_after["paths"]["equal"]["positions"]), 2)
            self.assertEqual(len(state_after["paths"]["inverse_vol"]["positions"]), 2)
            self.assertEqual(len((state_dir / "events.jsonl").read_text().splitlines()), event_count)
            self.assertEqual(state_after["snapshot_count"], 2)
            self.assertTrue((reports / "PAPER_STATUS.md").exists())
            self.assertTrue((reports / "equal_exposure_equity_curve.svg").exists())
            self.assertTrue((reports / "inverse_volatility_equity_curve.svg").exists())
            status_text = (reports / "PAPER_STATUS.md").read_text()
            self.assertIn("Signal-ready contracts", status_text)
            self.assertIn("Daily signal-to-execution delay", status_text)
            self.assertIn("| Open positions (long / short) | 1 / 1 |", status_text)
            self.assertIn("| Gross entry exposure / initial NAV | 2.0000x |", status_text)
            self.assertIn("#### Trade history", status_text)
            self.assertIn("Ledger totals for this path: **2 open**, **0 closed**, **0 unreconciled**.", status_text)
            self.assertIn("append-only event ledger", status_text)
            self.assertIn("Net realized P&L (USDT)", status_text)
            self.assertIn("![Equal-exposure equity and drawdown](equal_exposure_equity_curve.svg)", status_text)
            self.assertIn("![Risk-matched inverse-volatility equity and drawdown](inverse_volatility_equity_curve.svg)", status_text)
            self.assertIn("Drawdown", (reports / "equal_exposure_equity_curve.svg").read_text())
            self.assertIn("Drawdown", (reports / "inverse_volatility_equity_curve.svg").read_text())

            # The diagnostic run must refresh the whole universe without touching
            # paper positions, events, or the persisted paper account.
            state_before_audit = (state_dir / "paper_state.json").read_bytes()
            events_before_audit = (state_dir / "events.jsonl").read_bytes()
            audit = run_cycle(
                market_data_dir=market, paper_state_dir=state_dir,
                report_dir=reports, client=client, event_name="push",
                funding_coverage_audit_only=True,
            )
            self.assertEqual(audit["status"], "FUNDING_COVERAGE_AUDIT_ONLY_COMPLETE")
            self.assertTrue(audit["funding_coverage_audit_only"])
            self.assertFalse(audit["portfolio_state_modified"])
            self.assertEqual((state_dir / "paper_state.json").read_bytes(), state_before_audit)
            self.assertEqual((state_dir / "events.jsonl").read_bytes(), events_before_audit)
            audit_manifest = json.loads(
                (market / "data" / "universe" / "latest_manifest.json").read_text()
            )
            self.assertEqual(audit_manifest["data_status"], "FUNDING_COVERAGE_AUDIT_ONLY_COMPLETE")
            self.assertEqual(audit_manifest["active_usdt_settled_perpetuals"], 100)
            self.assertEqual(audit_manifest["signal_ready"], 100)
            self.assertEqual(audit_manifest["funding_snapshots_checked"], 100)
            self.assertEqual(audit_manifest["funding_snapshots_timestamp_fresh"], 100)
            self.assertEqual(audit_manifest["funding_snapshots_stale"], 0)
            self.assertEqual(audit_manifest["long_side_funding_income_sample_count"], 50)
            self.assertEqual(audit_manifest["short_side_funding_income_sample_count"], 50)
            self.assertGreater(
                audit_manifest["selected_long_projected_funding_income_rate"],
                audit_manifest["long_side_average_funding_income_rate"],
            )
            self.assertGreater(
                audit_manifest["selected_short_projected_funding_income_rate"],
                audit_manifest["short_side_average_funding_income_rate"],
            )
            self.assertFalse(audit_manifest["portfolio_state_modified"])


if __name__ == "__main__":
    unittest.main()
