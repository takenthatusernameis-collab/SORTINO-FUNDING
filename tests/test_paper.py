from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from sortino_funding.paper import (
    DAY_MS,
    _close_positions,
    _load_seen_events,
    _mark_paths,
    _save_event,
    build_signal,
    inverse_volatility_weights,
    select_portfolio,
    sortino_score,
)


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

    def test_sortino_uses_downside_rms_over_all_observations(self):
        values = [0.01] * 59 + [-0.02]
        mean = sum(values) / 60
        downside_rms = math.sqrt((0.02 ** 2) / 60)
        self.assertAlmostEqual(sortino_score(values), mean / downside_rms * math.sqrt(365.0))

    def test_signal_requires_61_consecutive_closes(self):
        rows = self.make_rows([0.001] * 60)
        self.assertIsNotNone(build_signal(rows, "ABC_USDT"))
        rows[20]["timestamp_ms"] += 1
        self.assertIsNone(build_signal(rows, "ABC_USDT"))

    def test_selection_has_no_positive_score_gate_and_is_deterministic(self):
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": -float(i), "short_score": -float(99 - i)}
            for i in range(100)
        ]
        longs, shorts = select_portfolio(candidates)
        self.assertEqual(len(longs), 30)
        self.assertEqual(len(shorts), 30)
        self.assertEqual(longs[0]["symbol"], "S000")
        self.assertEqual(shorts[0]["symbol"], "S099")
        self.assertTrue(all(x["long_score"] <= 0 for x in longs))
        self.assertFalse({x["symbol"] for x in longs} & {x["symbol"] for x in shorts})

    def test_overlap_fails_instead_of_substituting(self):
        candidates = [
            {"symbol": f"S{i:03d}", "long_score": 1.0, "short_score": 1.0}
            for i in range(100)
        ]
        with self.assertRaisesRegex(RuntimeError, "overlap"):
            select_portfolio(candidates)


class FundingAndStateTests(unittest.TestCase):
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
        complete, reason, _ = _mark_paths(state, ticker, 10_000)
        self.assertFalse(complete)
        self.assertIn("STALE_TICKER", reason)


class InverseVolatilityTests(unittest.TestCase):
    def test_inverse_vol_weights_are_risk_matched_to_equal_path(self):
        base = [0.001 * math.sin(i / 3.0) + 0.002 for i in range(60)]
        candidates = [
            {"symbol": "L1", "returns": [x * 0.5 for x in base], "volatility_30d": 0.01},
            {"symbol": "L2", "returns": [x * 2.0 for x in base], "volatility_30d": 0.04},
            {"symbol": "S1", "returns": [-x * 0.8 for x in base], "volatility_30d": 0.02},
            {"symbol": "S2", "returns": [-x * 1.6 for x in base], "volatility_30d": 0.04},
        ]
        long_w, short_w, scale, reason = inverse_volatility_weights(candidates[:2], candidates[2:])
        self.assertIsNone(reason)
        self.assertIsNotNone(scale)
        self.assertAlmostEqual(sum(long_w.values()), 1.0)
        self.assertAlmostEqual(sum(short_w.values()), 1.0)
        self.assertGreater(scale, 0)
        alt_gross = sum(long_w.values()) * scale + sum(short_w.values()) * scale
        self.assertGreater(alt_gross, 0)

    def test_zero_volatility_disables_only_alternative_path(self):
        candidates = [
            {"symbol": "L1", "returns": [0.001] * 60, "volatility_30d": 0.0},
            {"symbol": "S1", "returns": [-0.001] * 60, "volatility_30d": 0.01},
        ]
        long_w, short_w, scale, reason = inverse_volatility_weights(candidates[:1], candidates[1:])
        self.assertIsNone(long_w)
        self.assertIsNone(short_w)
        self.assertIsNone(scale)
        self.assertIn("zero/undefined", reason)


if __name__ == "__main__":
    unittest.main()
