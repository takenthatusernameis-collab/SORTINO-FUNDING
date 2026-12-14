from __future__ import annotations

import unittest

from sortino_funding.mexc import MEXCAPIError, MEXCPublicClient


def contract(symbol="ABC_USDT", **overrides):
    row = {
        "id": 7, "symbol": symbol, "futureType": 1, "positionOpenType": 2,
        "state": 0, "apiAllowed": True, "quoteCoin": "USDT", "settleCoin": "USDT",
        "baseCoin": "ABC", "contractSize": "1", "underlyingType": "Equity",
        "takerFeeRate": "0.0008",
    }
    row.update(overrides)
    return row


class MEXCPublicClientTests(unittest.TestCase):
    def make_client(self, handler):
        return MEXCPublicClient(
            minimum_interval_seconds=0,
            retries=0,
            transport=lambda path, params: (200, handler(path, params), {}),
            sleeper=lambda seconds: None,
            clock=lambda: 1.0,
        )

    def test_universe_preserves_all_categories_but_requires_usdt_cross_margin_perpetual(self):
        client = self.make_client(lambda path, params: {
            "success": True, "code": 0,
            "data": [
                contract(),
                contract("DELIVERY_USDT", futureType=2),
                contract("ISOLATED_USDT", positionOpenType=1),
                contract("BTC_USD", settleCoin="BTC"),
                contract("DISABLED_USDT", state=1),
            ],
        })
        instruments = client.instruments()
        self.assertEqual([x["symbol"] for x in instruments], ["ABC_USDT"])
        self.assertEqual(instruments[0]["category"], "Equity")

    def test_per_contract_funding_rate_returns_collection_cycle_and_next_settlement(self):
        def handler(path, params):
            self.assertEqual(path, "/api/v1/contract/funding_rate/ABC_USDT")
            return {
                "success": True, "code": 0,
                "data": {
                    "symbol": "ABC_USDT", "fundingRate": "-0.0013",
                    "maxFundingRate": "0.0018", "minFundingRate": "-0.0018",
                    "collectCycle": 8, "nextSettleTime": 1_800_000_100_000,
                    "timestamp": 1_800_000_000_000,
                },
            }
        client = self.make_client(handler)
        result = client.funding_rate("ABC_USDT")
        self.assertEqual(result["funding_rate"], -0.0013)
        self.assertEqual(result["collect_cycle_hours"], 8)
        self.assertEqual(result["next_funding_timestamp_ms"], 1_800_000_100_000)
        self.assertEqual(result["timestamp_ms"], 1_800_000_000_000)

    def test_missing_funding_cycle_is_rejected(self):
        client = self.make_client(lambda path, params: {
            "success": True, "code": 0,
            "data": {
                "symbol": "ABC_USDT", "fundingRate": "-0.001",
                "nextSettleTime": 1_800_000_100_000,
                "timestamp": 1_800_000_000_000,
            },
        })
        with self.assertRaisesRegex(MEXCAPIError, "collectCycle"):
            client.funding_rate("ABC_USDT")

    def test_ticker_prefers_fair_price_to_last_price(self):
        client = self.make_client(lambda path, params: {
            "success": True, "code": 0,
            "data": [{
                "symbol": "ABC_USDT", "timestamp": 1_800_000_000_000,
                "fairPrice": "12.5", "lastPrice": "12.4",
                "bid1": "12.3", "ask1": "12.6", "fundingRate": "0.001",
            }],
        })
        ticker = client.tickers()["ABC_USDT"]
        self.assertEqual(ticker["mark_price"], 12.5)
        self.assertEqual(ticker["last_price"], 12.4)

    def test_missing_ticker_funding_is_not_converted_to_zero(self):
        client = self.make_client(lambda path, params: {
            "success": True, "code": 0,
            "data": [{
                "symbol": "ABC_USDT", "timestamp": 1_800_000_000_000,
                "fairPrice": "12.5", "lastPrice": "12.4",
                "nextSettleTime": 1_800_000_100_000,
            }],
        })
        ticker = client.tickers()["ABC_USDT"]
        self.assertIsNone(ticker["funding_rate"])
        self.assertEqual(ticker["next_funding_timestamp_ms"], 1_800_000_100_000)

    def test_candles_normalize_unix_second_timestamps(self):
        stamp = 1_800_000_000
        def handler(path, params):
            return {
                "success": True, "code": 0,
                "data": {
                    "time": [stamp], "open": ["10"], "high": ["12"],
                    "low": ["9"], "close": ["11"], "vol": ["5"], "amount": ["55"],
                },
            }
        client = self.make_client(handler)
        rows = client.candles("ABC_USDT", start_timestamp_ms=stamp * 1000, end_timestamp_ms=(stamp + 86_400) * 1000)
        self.assertEqual(rows[0]["timestamp_ms"], stamp * 1000)
        self.assertEqual(rows[0]["close"], 11.0)

    def test_weekly_candles_use_seven_day_api_interval(self):
        stamp = 1_800_000_000
        calls = []
        def handler(path, params):
            calls.append(params)
            return {
                "success": True, "code": 0,
                "data": {
                    "time": [stamp], "open": ["10"], "high": ["12"],
                    "low": ["9"], "close": ["11"], "vol": ["5"], "amount": ["55"],
                },
            }
        client = self.make_client(handler)
        rows = client.candles(
            "ABC_USDT",
            start_timestamp_ms=stamp * 1000,
            end_timestamp_ms=(stamp + 604_800) * 1000,
            interval="Week1",
        )
        self.assertEqual(rows[0]["timestamp_ms"], stamp * 1000)
        self.assertEqual(calls[0]["interval"], "Week1")
        self.assertEqual(calls[0]["end"] - calls[0]["start"], 604_800)

    def test_funding_pagination_and_open_interval_filter(self):
        calls = []
        pages = {
            1: [
                {"settleTime": 130, "fundingRate": "0.02"},
                {"settleTime": 120, "fundingRate": "0.01"},
                {"settleTime": 110, "fundingRate": "-0.005"},
            ],
            2: [
                {"settleTime": 100, "fundingRate": "0.5"},
                {"settleTime": 90, "fundingRate": "0.5"},
            ],
        }
        def handler(path, params):
            calls.append(params["page_num"])
            return {"success": True, "code": 0, "data": {"resultList": pages[params["page_num"]]}}
        client = self.make_client(handler)
        rows = client.funding_history("ABC_USDT", start_timestamp_ms=100, end_timestamp_ms=130, page_size=3)
        self.assertEqual(calls, [1, 2])
        self.assertEqual([x["timestamp_ms"] for x in rows], [110, 120, 130])

    def test_funding_pagination_limit_is_not_silently_accepted(self):
        def handler(path, params):
            return {
                "success": True, "code": 0,
                "data": {"resultList": [
                    {"settleTime": 200, "fundingRate": "0.01"},
                    {"settleTime": 190, "fundingRate": "0.01"},
                ]},
            }
        client = self.make_client(handler)
        with self.assertRaisesRegex(MEXCAPIError, "limit reached"):
            client.funding_history("ABC_USDT", start_timestamp_ms=100, end_timestamp_ms=300, page_size=2, max_pages=1)

    def test_malformed_eligible_contract_metadata_fails_closed(self):
        client = self.make_client(lambda path, params: {
            "success": True, "code": 0,
            "data": [contract("BROKEN_USDT", contractSize=None)],
        })
        with self.assertRaisesRegex(MEXCAPIError, "Malformed metadata for eligible"):
            client.instruments()

    def test_malformed_cross_margin_eligibility_fails_closed(self):
        bad = contract("BROKEN_USDT")
        bad.pop("state")
        client = self.make_client(lambda path, params: {
            "success": True, "code": 0, "data": [bad],
        })
        with self.assertRaisesRegex(MEXCAPIError, "Malformed state"):
            client.instruments()


if __name__ == "__main__":
    unittest.main()
