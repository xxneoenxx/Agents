"""Tests für den Wallet-Radar (Smart Money), ohne Netz."""
from __future__ import annotations

import os
import tempfile
import unittest

from memetracker.config import DEFAULTS
from memetracker.scoring import evaluate
from memetracker.wallets import WalletBook, WalletRadar, parse_gecko_trades, price_lookup_from_series

from tests.test_tracker import GREEN, clean_report, make_market

T0 = 1_796_400_000


def buy(ts, wallet, usd=200.0, price=1.0, block=1):
    return [ts, "buy", usd, wallet, block, price]


def sell(ts, wallet, usd=200.0, price=1.0, block=2):
    return [ts, "sell", usd, wallet, block, price]


class BookTest(unittest.TestCase):
    def test_learns_smart_wallet_and_flags_new_buy(self):
        book = WalletBook({"wallets": {"min_buys": 3}})
        prices = {}
        for i, coin in enumerate(("solana:A", "solana:B", "solana:C")):
            t = T0 + i * 100
            book.add_trades(coin, [buy(t, "SMART"), buy(t + 5, "DUMB", price=2.0)], now=t)  # DUMB kauft oben
            prices[coin] = 1.5  # 30 min später +50 %
        book.add_trades("solana:D", [buy(T0 + 400, "DUMB")], now=T0 + 400)
        prices["solana:D"] = 0.5
        done = book.settle(lambda key, ts: prices.get(key), now=T0 + 3000)
        self.assertEqual(done, 7)
        self.assertTrue(book.is_smart("SMART"))
        self.assertFalse(book.is_smart("DUMB"))  # kauft jedes Mal zu spät: -25 % bzw. -50 %
        sc = book.score("SMART")
        self.assertEqual(sc["n"], 3)
        self.assertGreater(sc["win_rate"], 0.7)
        # Neuer Kauf der Smart-Wallet in Coin E -> Indikator
        book.add_trades("solana:E", [buy(T0 + 5000, "SMART", usd=500)], now=T0 + 5000)
        hits = book.smart_buyers("solana:E", now=T0 + 5100)
        self.assertEqual([h["wallet"] for h in hits], ["SMART"])
        self.assertEqual(book.smart_buyers("solana:E", now=T0 + 5000 + 700), [])  # älter als 10 min

    def test_small_buys_and_duplicates_are_ignored(self):
        book = WalletBook()
        self.assertEqual(book.add_trades("solana:A", [buy(T0, "W", usd=10)], now=T0), 0)
        self.assertEqual(book.add_trades("solana:A", [buy(T0 + 1, "W", usd=100)], now=T0), 0)  # nicht der erste Kauf
        self.assertEqual(book.add_trades("solana:B", [buy(T0, "W", usd=100)] * 2, now=T0), 1)

    def test_bots_are_not_smart(self):
        book = WalletBook({"wallets": {"min_buys": 3}})
        prices = {}
        for i in range(6):
            coin = f"solana:C{i}"
            t = T0 + i * 1000
            book.add_trades(coin, [buy(t, "BOT"), sell(t + 30, "BOT")], now=t)
            prices[coin] = 1.3
        book.settle(lambda key, ts: prices.get(key), now=T0 + 20000)
        self.assertTrue(book.is_bot("BOT"))  # verkauft fast immer binnen Sekunden
        self.assertFalse(book.is_smart("BOT"))

    def test_pending_without_price_is_kept_then_dropped(self):
        book = WalletBook()
        book.add_trades("solana:A", [buy(T0, "W")], now=T0)
        self.assertEqual(book.settle(lambda k, t: None, now=T0 + 1800 + 60), 0)
        self.assertEqual(len(book.pending), 1)
        book.settle(lambda k, t: None, now=T0 + 1800 + 2000)
        self.assertEqual(book.pending, [])

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "w.json")
            book = WalletBook(path=path)
            book.add_trades("solana:A", [buy(T0, "W")], now=T0)
            book.settle(lambda k, t: 2.0, now=T0 + 1900)
            book.save()
            again = WalletBook(path=path)
            self.assertEqual(again.stats["W"]["n"], 1)
            self.assertEqual(again.stats["W"]["wins"], 1)

    def test_price_lookup_treats_empty_pool_as_zero(self):
        at = price_lookup_from_series({"solana:a": [(T0, 1.0, 50_000), (T0 + 30, 0.5, 500)]})
        self.assertEqual(at("solana:A", T0), 1.0)
        self.assertEqual(at("solana:A", T0 + 10), 0.0)
        self.assertIsNone(at("solana:B", T0))


class FakeHttp:
    def __init__(self, data):
        self.data, self.calls = data, []

    def get_json(self, url, params=None, ttl=0):
        self.calls.append(url)
        return self.data


class FakeDex:
    def __init__(self, markets):
        self.markets = markets

    def best_markets(self, chain, addresses):
        return {m.address.lower(): m for m in self.markets if m.chain == chain and m.address in addresses}


class RadarTest(unittest.TestCase):
    def test_parse_and_update(self):
        data = {"data": [{"attributes": {"block_timestamp": "2026-12-04T08:00:00Z", "kind": "buy", "volume_in_usd": "250",
                                         "tx_from_address": "SMART", "block_number": 5, "price_to_in_usd": "0.001",
                                         "price_from_in_usd": "1"}}]}
        trades = parse_gecko_trades(data)
        self.assertEqual(trades[0][1:4], ["buy", 250.0, "SMART"])
        self.assertAlmostEqual(trades[0][5], 0.001)
        radar = WalletRadar({**DEFAULTS, "wallets_file": ""}, FakeHttp(data), FakeDex([make_market(price_usd=0.002)]))
        # Smart-Wallet aus früheren Tagen bekannt machen
        radar.book.stats["SMART"] = {"n": 5, "wins": 4, "sum": 1.2, "coins": ["a", "b", "c"], "trades": 10, "fast": 0,
                                     "holds": 2, "last": 0}
        ev = evaluate(make_market(), clean_report(holders=5000), DEFAULTS, GREEN)
        now = trades[0][0] + 60
        radar.update([ev], now=now)
        self.assertEqual(ev.smart_money["wallets"], 1)
        self.assertEqual(ev.to_dict()["smart_money"]["wallets"], 1)
        # Käuferliste mit Bilanz für strengere Auswertungen (Konsens, nur erfahrene Wallets)
        b = ev.smart_money["buyers"][0]
        self.assertEqual((b["w"], b["n"], b["usd"]), ("SMART", 5, 250.0))
        # zweiter Scan direkt danach: nicht erneut abfragen (Rate-Limit), Indikator bleibt
        radar.update([ev], now=now + 30)
        self.assertEqual(len(radar.http.calls), 1)
        # nach 30 min wird der Kauf über den aktuellen Kurs bewertet (+100 %)
        radar.update([ev], now=now + 1900)
        self.assertEqual(radar.book.stats["SMART"]["n"], 6)


if __name__ == "__main__":
    unittest.main()
