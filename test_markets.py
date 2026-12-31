import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
import markets


class MarketTests(unittest.TestCase):
    def test_seoul_and_new_york(self):
        for iso, expected in [
                ("2026-12-30T00:00", True), ("2026-12-30T06:40", True),
                ("2026-12-30T06:41", False), ("2026-12-30T14:29", False),
                ("2026-12-30T14:30", True), ("2026-12-30T21:11", False),
                ("2026-07-08T13:30", True), ("2026-07-08T20:11", False),
                ("2026-07-11T13:30", False)]:
            with self.subTest(iso=iso):
                self.assertEqual(markets.in_session(datetime.fromisoformat(iso+"+00:00")), expected)

    def test_quotes(self):
        meta = {"symbol": "KRW=X", "instrumentType": "CURRENCY", "currency": "KRW",
                "regularMarketTime": int(datetime.now(timezone.utc).timestamp()), "regularMarketPrice": 1350}
        with patch.object(markets, "read", side_effect=lambda url: json.dumps({"chart": {"result": [{"meta": meta}]}})):
            self.assertEqual(markets.market(*markets.QUOTES["usdkrw"])["value"], 1350)
            with self.assertRaises(ValueError):
                markets.market(*markets.QUOTES["wti"])
            meta["regularMarketTime"] = 0
            with self.assertRaises(ValueError):
                markets.market(*markets.QUOTES["usdkrw"])

    def test_retry_uses_same_observation_even_for_a_longer_window(self):
        stamp = int(datetime.now(timezone.utc).timestamp()) - 86400
        meta = {"symbol": "^KS200", "instrumentType": "INDEX", "currency": "KRW",
                "regularMarketTime": stamp, "regularMarketPrice": 430}
        response = json.dumps({"chart": {"result": [{"meta": meta}]}})
        with patch.object(markets, "read", side_effect=[TimeoutError, response]) as read:
            quote = markets.market(*markets.QUOTES["kospi200"])
            self.assertEqual(quote["time"], datetime.fromtimestamp(stamp, timezone.utc).isoformat())
            self.assertIn("range=5d", read.call_args.args[0])

    def test_missing_unit_requires_exact_kospi200_identity(self):
        meta = {"symbol": "^KS200", "instrumentType": "INDEX", "currency": "", "exchangeName": "KSC",
                "shortName": "KOSPI 200 Index", "exchangeTimezoneName": "Asia/Seoul",
                "regularMarketTime": int(datetime.now(timezone.utc).timestamp()), "regularMarketPrice": 430}
        def check(fields, key="kospi200"):
            response = json.dumps({"chart": {"result": [{"meta": fields}]}})
            with patch.object(markets, "read", return_value=response):
                return markets.market(*markets.QUOTES[key])
        self.assertEqual(check(meta)["value"], 430)
        self.assertEqual(check(dict(meta, currency=None))["value"], 430)
        for change in [{"currency": "USD"}, {"exchangeName": "NMS"}, {"shortName": "KOSPI"},
                       {"symbol": "^KS11"}, {"instrumentType": "EQUITY"}, {"exchangeTimezoneName": "UTC"}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                check({**meta, **change})
        with self.assertRaises(ValueError):
            check(dict(meta, symbol="^TNX"), "us10y")

    def test_news(self):
        stamp = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
        def xml(url):
            return f"<item><title>Markets - Publisher</title><source>Publisher</source><link>{url}</link><pubDate>{stamp}</pubDate></item>"
        data = "<rss><channel>"+xml("https://news.google.com/rss/a")+xml("https://example.org/")+"</channel></rss>"
        with patch.object(markets, "read", return_value=data):
            rows = markets.articles("test")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "Markets")

    def test_partial_failure(self):
        with patch.object(markets, "articles", side_effect=TimeoutError), patch.object(markets, "market", return_value={"value": 3}):
            self.assertEqual(markets.gather()["missed"], ["KR", "US"])
        with patch.object(markets, "articles", side_effect=TimeoutError), patch.object(markets, "market", side_effect=TimeoutError):
            with self.assertRaises(RuntimeError):
                markets.gather()
