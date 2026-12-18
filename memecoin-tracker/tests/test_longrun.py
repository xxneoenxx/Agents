"""Tests für den Dauerbetrieb über Wochen: Speicher bleibt begrenzt, Lerndaten werden komprimiert und bleiben lesbar."""
from __future__ import annotations

import gzip
import json
import os
import tempfile
import time
import unittest

from memetracker.analysis import load, load_recent
from memetracker.config import DEFAULTS
from memetracker.forwardtest import LiveRecorder
from memetracker.http import HttpClient
from memetracker.scoring import evaluate
from memetracker.server import AppContext, PushManager
from memetracker.wallets import WalletBook, WalletRadar

from tests.test_recorder import FakeDex, result_with
from tests.test_server import StubScanner, TempDirTest
from tests.test_tracker import GREEN, clean_report, make_market
from tests.test_wallets import T0, FakeHttp, buy

DAY = "2026-12-03"


class HttpCacheTest(unittest.TestCase):
    def client(self):
        c = HttpClient()
        c.calls = []

        def fake(method, url, payload=None, raw=False):
            c.calls.append(url)
            return "text" if raw else {"url": url}
        c._request = fake
        return c

    def test_expired_entries_are_purged(self):
        c = self.client()
        past = time.time() - 10
        for i in range(500):
            c._cache[f"https://example.invalid/alt/{i}"] = (past, {"i": i})
        c._purged = time.time() - 120
        c.get_json("https://example.invalid/neu", ttl=30)
        self.assertEqual(c.cache_size(), 1)
        # frischer Eintrag bleibt und wird wiederverwendet
        self.assertEqual(c.get_json("https://example.invalid/neu", ttl=30), {"url": "https://example.invalid/neu"})
        self.assertEqual(len(c.calls), 1)

    def test_hard_cap(self):
        c = self.client()
        c.CACHE_MAX = 10
        for i in range(25):
            c.get_json(f"https://example.invalid/{i}", ttl=600)
            c.get_text(f"https://example.invalid/rss/{i}", ttl=600)
        self.assertLessEqual(c.cache_size(), 10)
        self.assertEqual(c.get_json("https://example.invalid/24", ttl=600), {"url": "https://example.invalid/24"})

    def test_no_cache_without_ttl(self):
        c = self.client()
        c.get_json("https://example.invalid/x")
        c.get_json("https://example.invalid/x")
        self.assertEqual(c.cache_size(), 0)
        self.assertEqual(len(c.calls), 2)


class CheckCacheTest(TempDirTest):
    def test_expired_checks_are_forgotten(self):
        ctx = AppContext(self.cfg, StubScanner(self.cfg), PushManager(self.cfg, self.secret),
                         self.secret["access_key"], 90)
        past = time.time() - 5
        for i in range(300):
            ctx._check_cache[f"solana:alt{i}"] = (past, {"i": i})
        ctx.scanner.check = lambda address, chain: evaluate(make_market(address=address), clean_report(), self.cfg)
        self.assertIsNotNone(ctx.check("Neu1", "solana"))
        self.assertEqual(len(ctx._check_cache), 1)


class WalletMemoryTest(unittest.TestCase):
    def test_prune_forgets_idle_coins_but_keeps_wallet_memory(self):
        book = WalletBook()
        book.add_trades("solana:ALT", [buy(T0, "W1")], now=T0)
        later = T0 + 7 * 3600
        book.add_trades("solana:NEU", [buy(later, "W2")], now=later)
        self.assertEqual(book.prune(now=later), 1)
        self.assertNotIn("solana:ALT", book._seen)
        self.assertNotIn("solana:ALT", book._recent)
        self.assertIn("solana:NEU", book._seen)
        self.assertIn("W1", book.stats)          # Wallet-Gedächtnis bleibt
        self.assertEqual(len(book.pending), 2)   # vorgemerkte Käufe bleiben
        self.assertNotIn(("W1", "solana:ALT"), book._first_buy)   # Erstkäufe des vergessenen Coins sind weg
        self.assertIn(("W2", "solana:NEU"), book._first_buy)

    def test_prune_forgets_idle_unrated_wallets(self):
        """Wallets ohne einen bewerteten Kauf, die lange nicht gehandelt haben, werden vergessen; bewertete bleiben."""
        book = WalletBook()
        later = T0 + 7 * 3600
        base = {"wins": 0, "sum": 0.0, "coins": [], "trades": 3, "fast": 0, "holds": 0}
        book.stats = {"BEWERTET": {**base, "n": 5, "last": T0}, "EIN_KAUF": {**base, "n": 1, "last": T0},
                      "ALT": {**base, "n": 0, "last": T0}, "AKTIV": {**base, "n": 0, "last": later - 60},
                      "WARTET": {**base, "n": 0, "last": T0}}
        book.pending = [[later + 600, "WARTET", "solana:X", later - 1200, 0.001]]
        book.prune(now=later)
        self.assertEqual(set(book.stats), {"BEWERTET", "EIN_KAUF", "AKTIV", "WARTET"})

    def test_wallet_cap_keeps_rated_wallets(self):
        """Beim Kappen auf max_wallets verdrängen viele neue Wallets nicht die bewerteten."""
        with tempfile.TemporaryDirectory() as tmp:
            book = WalletBook({"wallets": {"max_wallets": 2}}, path=os.path.join(tmp, "wallets.json"))
            base = {"wins": 0, "sum": 0.0, "coins": [], "trades": 3, "fast": 0, "holds": 0}
            book.stats = {"BEWERTET": {**base, "n": 4, "last": T0}, "NEU1": {**base, "n": 0, "last": T0 + 100},
                          "NEU2": {**base, "n": 0, "last": T0 + 200}}
            book.save()
            self.assertEqual(set(book.stats), {"BEWERTET", "NEU2"})
            self.assertEqual(set(WalletBook({"wallets": {"max_wallets": 2}}, path=book.path).stats),
                             {"BEWERTET", "NEU2"})

    def test_old_buys_are_not_scored_with_todays_price(self):
        """Ein Kauf von vor 3 h (erster Abruf eines ruhigen Coins) darf nicht mit dem Kurs von jetzt bewertet werden."""
        now = T0 + 3 * 3600
        data = {"data": [{"attributes": {"block_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(T0)),
                                         "kind": "buy", "volume_in_usd": "250", "tx_from_address": "ALT",
                                         "block_number": 5, "price_to_in_usd": "0.001", "price_from_in_usd": "1"}},
                         {"attributes": {"block_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 1900)),
                                         "kind": "buy", "volume_in_usd": "250", "tx_from_address": "FRISCH",
                                         "block_number": 6, "price_to_in_usd": "0.001", "price_from_in_usd": "1"}}]}
        radar = WalletRadar({**DEFAULTS, "wallets_file": ""}, FakeHttp(data), FakeDex([make_market(price_usd=0.002)]))
        ev = evaluate(make_market(), clean_report(holders=5000), DEFAULTS, GREEN)
        radar.update([ev], now=now)
        self.assertEqual(radar.book.stats["ALT"]["n"], 0)      # zu alt: verworfen, nicht bewertet
        self.assertEqual(radar.book.stats["FRISCH"]["n"], 1)   # gerade fällig: mit aktuellem Kurs bewertet
        self.assertEqual(radar.book.pending, [])


class LearningDataTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "lerndaten")
        self.cfg = {**DEFAULTS, "learning": {**DEFAULTS["learning"], "dir": self.root, "keep_days": 30}}
        self.rec = LiveRecorder(self.cfg, FakeDex([make_market(price_usd=0.0002)]), say=lambda m: None)
        self.ev = evaluate(make_market(), clean_report(holders=5000), self.cfg, GREEN)
        self.ev.signal = "WATCH"

    def tearDown(self):
        self.tmp.cleanup()

    def write_day(self, ts):
        self.rec.record(result_with(self.ev), now=ts)
        self.rec.poll_prices(now=ts + 30)

    def test_finished_days_are_compressed_and_still_load(self):
        yesterday = time.mktime((2026, 12, 3, 12, 0, 0, 0, 0, -1))
        today = time.mktime((2026, 12, 4, 12, 0, 0, 0, 0, -1))
        self.write_day(yesterday)
        self.write_day(today)
        before_obs, before_prices = load(self.root)
        self.assertEqual(self.rec.cleanup(now=today), 0)
        day_dir = os.path.join(self.root, DAY)
        self.assertEqual(sorted(os.listdir(day_dir)), ["beobachtungen.jsonl.gz", "kurse.jsonl.gz"])
        today_dir = os.path.join(self.root, "2026-12-04")
        self.assertEqual(sorted(os.listdir(today_dir)), ["beobachtungen.jsonl", "kurse.jsonl"])  # heute unberührt
        obs, prices = load(self.root)
        self.assertEqual(len(obs), len(before_obs))
        self.assertEqual({k: len(v) for k, v in prices.items()}, {k: len(v) for k, v in before_prices.items()})
        obs1, _ = load(day_dir)                 # einzelner komprimierter Tag
        self.assertEqual(len(obs1), 1)
        obs2, _ = load_recent(self.root, days=1)  # nur der letzte Tag
        self.assertEqual(len(obs2), 1)

    def test_load_only_last_days(self):
        for day in (2, 3, 4):
            self.write_day(time.mktime((2026, 12, day, 12, 0, 0, 0, 0, -1)))
        self.assertEqual(len(load(self.root)[0]), 3)
        obs, prices = load(self.root, 2)
        self.assertEqual(len(obs), 2)
        self.assertEqual(sum(len(v) for v in prices.values()), 2)
        self.assertGreaterEqual(min(r["ts"] for r in obs), time.mktime((2026, 12, 3, 0, 0, 0, 0, 0, -1)))

    def test_late_rows_are_appended_to_existing_archive(self):
        yesterday = time.mktime((2026, 12, 3, 12, 0, 0, 0, 0, -1))
        today = time.mktime((2026, 12, 4, 12, 0, 0, 0, 0, -1))
        self.write_day(yesterday)
        self.rec.cleanup(now=today)
        self.ev.signal = "BUY"                  # Kaufsignale werden immer geschrieben
        self.rec.record(result_with(self.ev), now=yesterday + 600)   # späte Zeile im alten Tag
        self.rec.cleanup(now=today)
        day_dir = os.path.join(self.root, DAY)
        self.assertEqual(sorted(os.listdir(day_dir)), ["beobachtungen.jsonl.gz", "kurse.jsonl.gz"])
        with gzip.open(os.path.join(day_dir, "beobachtungen.jsonl.gz"), "rt", encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh]
        self.assertEqual(len(rows), 2)

    def test_old_compressed_days_are_deleted(self):
        old = time.mktime((2026, 10, 1, 12, 0, 0, 0, 0, -1))
        self.write_day(old)
        self.rec.cleanup(now=old + 86400)           # erst komprimiert
        self.assertTrue(os.path.exists(os.path.join(self.root, "2026-10-01", "beobachtungen.jsonl.gz")))
        today = time.mktime((2026, 12, 4, 12, 0, 0, 0, 0, -1))
        self.assertEqual(self.rec.cleanup(now=today), 1)   # nach keep_days gelöscht
        self.assertFalse(os.path.exists(os.path.join(self.root, "2026-10-01")))

    def test_throttle_memory_is_pruned(self):
        now = time.time()
        for i in range(400):
            self.rec._last[f"solana:alt{i}"] = now - 3600
        self.rec.scans = 199
        self.rec.record(result_with(self.ev), now=now)
        self.assertEqual(list(self.rec._last), [self.ev.market.key])


class CompressedSummaryTest(TempDirTest):
    def test_learning_summary_counts_compressed_days(self):
        root = os.path.join(self.tmp.name, "lerndaten")
        os.makedirs(os.path.join(root, DAY))
        with gzip.open(os.path.join(root, DAY, "beobachtungen.jsonl.gz"), "wb") as fh:
            fh.write(os.urandom(4000))  # nicht komprimierbar: Dateigröße ~4 KB
        cfg = {**self.cfg, "learning": {**self.cfg["learning"], "dir": root},
               "wallets_file": os.path.join(self.tmp.name, "w.json"),
               "news_state_file": os.path.join(self.tmp.name, "n.json")}
        ctx = AppContext(cfg, StubScanner(cfg), PushManager(cfg, self.secret), self.secret["access_key"], 90)
        out = ctx.learning_summary({})
        self.assertEqual(out["learning_days"], 1)
        self.assertGreater(out["learning_rows"], 15)


if __name__ == "__main__":
    unittest.main()
