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
    WEEK_MS,
    _latest_completed_week_open_ms,
    _weekly_decision_due,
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


class WeeklyScheduleTests(unittest.TestCase):
    def test_weekly_decisions_only_run_on_scheduled_poll_after_close(self):
        decision_time = 1_800_000_000_000
        self.assertTrue(_weekly_decision_due("schedule", 0, decision_time))
        self.assertFalse(_weekly_decision_due("push", 0, decision_time))
        self.assertFalse(_weekly_decision_due("workflow_dispatch", 0, decision_time))
        self.assertFalse(_weekly_decision_due("schedule", decision_time, decision_time))

    def test_latest_completed_week_is_monday_anchored(self):
        probe = 1_800_000_000_000
        monday_open = _latest_completed_week_open_ms(probe) + WEEK_MS
        week_after_close = monday_open + WEEK_MS + 5_000
        self.assertEqual(_latest_completed_week_open_ms(week_after_close), monday_open)


class SortinoSignalTests(unittest.TestCase):
    def make_rows(self, returns: list[float], start: int = 1_700_000_000_000):
        closes = [100.0]
        for value in returns:
            closes.append(closes[-1] * (1.0 + value))
        return [
            {
                "timestamp_ms": start + index * WEEK_MS,
                "close": close,
            }
            for index, close in enumerate(closes)
        ]

    def test_sortino_zero_downside_is_signed_infinity(self):
        self.assertEqual(sortino_score([0.01] * 60), math.inf)
        self.assertEqual(sortino_score([-0.01] * 60), -math.sqrt(52.0))
        self.assertEqual(sortino_score([0.0] * 60), 0.0)

    def test_sortino_uses_downside_rms_over_all_observations(self):
        values = [0.01] * 59 + [-0.02]
        mean = sum(values) / 60
        downside_rms = math.sqrt((0.02 ** 2) / 60)
        self.assertAlmostEqual(sortino_score(values), mean / downside_rms * math.sqrt(52.0))

    def test_signal_requires_61_consecutive_closes(self):
        rows = self.make_rows([0.001 + 0.0001 * math.sin(i / 3.0) for i in range(60)])
        self.assertIsNotNone(build_signal(rows, "ABC_USDT", []))
        rows[20]["timestamp_ms"] += 1
        self.assertIsNone(build_signal(rows, "ABC_USDT", []))

    def test_funding_is_applied_to_both_side_returns_and_bucket_boundaries(self):
        rows = self.make_rows([0.001] * 60)
        first_period_start = rows[1]["timestamp_ms"]
        first_period_end = first_period_start + WEEK_MS
        signal = build_signal(rows, "ABC_USDT", [
            {"timestamp_ms": first_period_start, "funding_rate": 0.50},
            {"timestamp_ms": first_period_start + 1, "funding_rate": 0.002},
            {"timestamp_ms": first_period_end, "funding_rate": 0.003},
            {"timestamp_ms": first_period_end + 1, "funding_rate": 0.004},
        ])
        self.assertAlmostEqual(signal["returns"][0], 0.001)
        self.assertAlmostEqual(signal["funding_rate_sums"][0], 0.005)
        self.assertAlmostEqual(signal["long_returns"][0], -0.004)
        self.assertAlmostEqual(signal["short_returns"][0], 0.004)
        self.assertEqual(signal["funding_event_counts"][0], 2)
        self.assertAlmostEqual(signal["funding_rate_sums"][1], 0.004)

    def test_positive_funding_improves_short_and_hurts_long_selection_scores(self):
        rows = self.make_rows([0.0] * 60)
        first_period_start = rows[1]["timestamp_ms"]
        signal = build_signal(rows, "ABC_USDT", [
            {"timestamp_ms": first_period_start + 1, "funding_rate": 0.001}
        ])
        self.assertLess(signal["long_returns"][0], 0.0)
        self.assertGreater(signal["short_returns"][0], 0.0)

    def test_selection_has_no_positive_score_gate_and_is_deterministic(self):
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": -float(i), "short_score": -float(99 - i)}
            for i in range(100)
        ]
        longs, shorts = select_portfolio(candidates)
        self.assertEqual(len(longs), 1)
        self.assertEqual(len(shorts), 1)
        self.assertEqual(longs[0]["symbol"], "S000")
        self.assertEqual(shorts[0]["symbol"], "S099")
        self.assertTrue(all(x["long_score"] <= 0 for x in longs))
        self.assertFalse({x["symbol"] for x in longs} & {x["symbol"] for x in shorts})

    def test_selection_uses_side_specific_funding_adjusted_sortino(self):
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": -float(i), "short_score": -float(i)}
            for i in range(100)
        ]
        candidates[0]["long_score"] = 5.0
        candidates[1]["short_score"] = 7.0
        # The best long and best short are selected from separate total-return streams.
        # A candidate need not have the worst long score to rank first as a short.
        longs, shorts = select_portfolio(candidates)
        self.assertEqual(longs[0]["symbol"], "S000")
        self.assertEqual(shorts[0]["symbol"], "S001")

    def test_overlap_fails_instead_of_substituting(self):
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": 1.0, "short_score": 1.0}
            for i in range(100)
        ]
        with self.assertRaisesRegex(RuntimeError, "overlap"):
            select_portfolio(candidates)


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
    def test_inverse_vol_weights_are_risk_matched_to_funding_adjusted_equal_path(self):
        base = [0.001 * math.sin(i / 3.0) + 0.002 for i in range(60)]
        candidates = [
            {
                "symbol": "L1", "long_returns": [x * 0.5 for x in base],
                "short_returns": [-x * 0.5 for x in base],
                "long_volatility_30w": 0.01, "short_volatility_30w": 0.01,
            },
            {
                "symbol": "S1", "long_returns": [-x * 0.8 for x in base],
                "short_returns": [x * 0.8 for x in base],
                "long_volatility_30w": 0.02, "short_volatility_30w": 0.02,
            },
        ]
        long_w, short_w, scale, reason = inverse_volatility_weights(candidates[:1], candidates[1:])
        self.assertIsNone(reason)
        self.assertIsNotNone(scale)
        self.assertAlmostEqual(sum(long_w.values()) + sum(short_w.values()), 2.0)
        equal_series = [
            a + b for a, b in zip(candidates[0]["long_returns"], candidates[1]["short_returns"])
        ]
        inv_series = [
            long_w["L1"] * a + short_w["S1"] * b
            for a, b in zip(candidates[0]["long_returns"], candidates[1]["short_returns"])
        ]
        self.assertAlmostEqual(
            statistics.pstdev([x * scale for x in inv_series]),
            statistics.pstdev(equal_series),
            places=12,
        )
        self.assertAlmostEqual((long_w["L1"] + short_w["S1"]) * scale, 2.0 * scale)

    def test_zero_volatility_disables_only_alternative_path(self):
        candidates = [
            {
                "symbol": "L1", "long_returns": [0.001] * 60,
                "short_returns": [-0.001] * 60,
                "long_volatility_30w": 0.0, "short_volatility_30w": 0.01,
            },
            {
                "symbol": "S1", "long_returns": [-0.001] * 60,
                "short_returns": [0.001] * 60,
                "long_volatility_30w": 0.01, "short_volatility_30w": 0.01,
            },
        ]
        long_w, short_w, scale, reason = inverse_volatility_weights(candidates[:1], candidates[1:])
        self.assertIsNone(long_w)
        self.assertIsNone(short_w)
        self.assertIsNone(scale)
        self.assertIn("zero/undefined", reason)



class ForwardCycleIntegrationTests(unittest.TestCase):
    def test_first_scheduled_weekly_cycle_opens_one_pair_and_next_poll_only_marks(self):
        import json
        from sortino_funding.paper import run_cycle

        latest_bar = _latest_completed_week_open_ms(1_800_000_000_000)
        now = latest_bar + WEEK_MS + 2_000
        start = latest_bar - 60 * WEEK_MS
        series = {}
        instruments = []
        for index in range(100):
            symbol = f"S{index:03d}_USDT"
            prices = [100.0]
            for week in range(60):
                if index == 0:
                    weekly_return = 0.001 + 0.0001 * math.sin(week / 4.0)
                elif index == 99:
                    weekly_return = -0.001 + 0.0001 * math.sin((week + 3.0) / 4.0)
                else:
                    weekly_return = 0.0005 if week % 2 == 0 else -0.0004
                prices.append(prices[-1] * (1.0 + weekly_return))
            rows = [
                {
                    "timestamp_ms": start + week * WEEK_MS,
                    "open": close, "high": close * 1.001, "low": close * 0.999,
                    "close": close, "volume_contracts": 1.0, "turnover_quote": close,
                }
                for week, close in enumerate(prices)
            ]
            series[symbol] = rows
            instruments.append({
                "symbol": symbol, "instrument_id": index + 1,
                "create_time_ms": None, "opening_time_ms": None,
                "category": "unclassified",
            })

        class FakeClient:
            def __init__(self):
                self.now = now
                self.instrument_calls = 0
                self.candle_calls = 0
                self.ticker_calls = 0
                self.candle_intervals = set()
                self.fail_second_ticker = True

            def server_time_ms(self):
                return self.now

            def instruments(self):
                self.instrument_calls += 1
                return instruments

            def candles(self, symbol, *, start_timestamp_ms, end_timestamp_ms, interval="Week1"):
                self.candle_calls += 1
                self.candle_intervals.add(interval)
                return [
                    row for row in series[symbol]
                    if start_timestamp_ms <= row["timestamp_ms"] < end_timestamp_ms
                ]

            def funding_history(self, symbol, *, start_timestamp_ms, end_timestamp_ms):
                return []

            def tickers(self):
                self.ticker_calls += 1
                if self.fail_second_ticker and self.ticker_calls == 2:
                    return {}
                return {
                    symbol: {
                        "symbol": symbol, "timestamp_ms": self.now,
                        "mark_price": rows[-1]["close"] * 1.01, "last_price": rows[-1]["close"] * 1.01,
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
                report_dir=reports, client=client, event_name="schedule",
            )
            state = json.loads((state_dir / "paper_state.json").read_text())
            self.assertEqual(first["status"], "WEEKLY_DECISION_COMPLETE")
            self.assertEqual(first["weekly_decision_due"], True)
            self.assertEqual(state["last_processed_week_ms"], latest_bar + WEEK_MS)
            self.assertEqual(len(state["paths"]["equal"]["positions"]), 2)
            self.assertEqual(len(state["paths"]["inverse_vol"]["positions"]), 2)
            self.assertEqual(state["paths"]["equal"]["positions"][0]["entry_time_ms"], now)
            self.assertEqual(state["paths"]["inverse_vol"]["positions"][0]["entry_time_ms"], now)
            self.assertEqual(state["activation_time_ms"], now)
            self.assertEqual(state["activation_timestamp_source"], "first paper execution")
            self.assertEqual(state["latest_breadth"]["long_symbols"], ["S000_USDT"])
            self.assertEqual(state["latest_breadth"]["short_symbols"], ["S099_USDT"])
            self.assertEqual(client.candle_intervals, {"Week1"})
            self.assertEqual(client.instrument_calls, 1)
            self.assertEqual(
                state["paths"]["inverse_vol"]["risk_diagnostics"]["risk_match_error_pct"], 0.0, places=10
            )
            event_count = len((state_dir / "events.jsonl").read_text().splitlines())
            self.assertEqual(event_count, 5)
            self.assertTrue((market / "data" / "weekly_candles" / "S000_USDT.csv").exists())
            self.assertTrue((market / "data" / "signals" / f"weekly-signal-{latest_bar + WEEK_MS}.csv").exists())
            manifest = json.loads((market / "data" / "universe" / "latest_manifest.json").read_text())
            self.assertEqual(manifest["execution_time_utc"], state["last_decision"]["execution_time_utc"])
            self.assertEqual(manifest["signal_interval"], "Week1")
            self.assertEqual(manifest["selected_longs"], ["S000_USDT"])
            self.assertEqual(manifest["selected_shorts"], ["S099_USDT"])
            coverage_file = market / "data" / "coverage" / f"weekly-coverage-{latest_bar + WEEK_MS}.csv"
            self.assertTrue(coverage_file.exists())
            self.assertEqual(
                manifest["coverage_csv_sha256"],
                hashlib.sha256(coverage_file.read_bytes()).hexdigest(),
            )
            with (state_dir / "snapshots.csv").open(newline="", encoding="utf-8") as handle:
                self.assertEqual(list(csv.DictReader(handle)), [])
            self.assertIn("MISSING_TICKER", (reports / "PAPER_STATUS.md").read_text())

            client.now += 300_000
            second = run_cycle(
                market_data_dir=market, paper_state_dir=state_dir,
                report_dir=reports, client=client, event_name="schedule",
            )
            state_after = json.loads((state_dir / "paper_state.json").read_text())
            self.assertEqual(second["status"], "SNAPSHOT_ONLY")
            self.assertFalse(second["weekly_decision_due"])
            self.assertEqual(client.instrument_calls, 1)
            self.assertEqual(state_after["last_processed_week_ms"], latest_bar + WEEK_MS)
            self.assertEqual(len(state_after["paths"]["equal"]["positions"]), 2)
            self.assertEqual(len(state_after["paths"]["inverse_vol"]["positions"]), 2)
            self.assertEqual(len((state_dir / "events.jsonl").read_text().splitlines()), event_count)
            self.assertEqual(state_after["snapshot_count"], 1)
            self.assertTrue((reports / "PAPER_STATUS.md").exists())
            self.assertTrue((reports / "equal_exposure_equity_curve.svg").exists())
            self.assertTrue((reports / "inverse_volatility_equity_curve.svg").exists())
            status_text = (reports / "PAPER_STATUS.md").read_text()
            self.assertIn("Signal-ready contracts", status_text)
            self.assertIn("Weekly signal-to-execution delay", status_text)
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


if __name__ == "__main__":
    unittest.main()
