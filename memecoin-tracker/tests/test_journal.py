"""Tests für das Trade-Tagebuch (echte Käufe/Verkäufe aus der App)."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

from memetracker.alerts import TargetWatch, exit_push_payload, exit_telegram_text
from memetracker.analysis import trade_cost
from memetracker.config import DEFAULTS
from memetracker.fees import EUR_USD
from memetracker.journal import Journal
from memetracker.server import AppContext, PushManager, create_server

from tests.test_recorder import FakeDex
from tests.test_server import StubScanner, TempDirTest
from tests.test_tracker import make_market

PLAN = DEFAULTS["trade_plan"]
ADDR = "So1anaTokenAddress1111111111111111111111111"


class JournalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "journal.json")
        self.j = Journal(self.path, PLAN)

    def tearDown(self):
        self.tmp.cleanup()

    def test_buy_sell_with_fomo_proceeds_is_exact(self):
        t0 = 1_796_400_000
        t = self.j.buy("solana", ADDR, "PEPE", 0.001, 50_000, now=t0, stake_eur=15, signal_ts=t0 - 40)
        self.assertIs(self.j.buy("solana", ADDR, "PEPE", 0.002, 50_000, now=t0 + 5), t)  # Doppeltipp
        self.j.sell("solana", ADDR, 0.0012, 48_000, now=t0 + 600, proceeds_eur=16.5)
        r = self.j.summary()["trades"][0]
        self.assertTrue(r["exact"])
        self.assertAlmostEqual(r["net"], 0.10)
        self.assertEqual(r["eur"], 1.5)
        self.assertEqual(r["delay_s"], 40)
        self.assertEqual(r["hold_s"], 600)

    def test_estimate_from_prices_includes_fomo_cost(self):
        t0 = 1_796_400_000
        self.j.buy("solana", ADDR, "PEPE", 0.001, 50_000, now=t0)
        self.j.sell("solana", ADDR, 0.0011, 50_000, now=t0 + 300)
        r = self.j.summary()["trades"][0]
        self.assertFalse(r["exact"])
        self.assertAlmostEqual(r["net"], 0.10 - trade_cost(15 * EUR_USD, 50_000))
        self.assertNotIn("delay_s", r)  # kein Signal vorher

    def test_old_signal_is_not_counted_as_delay(self):
        t0 = 1_796_400_000
        t = self.j.buy("solana", ADDR, "PEPE", 0.001, 50_000, now=t0, signal_ts=t0 - 3 * 3600)
        self.assertIsNone(t["signal_ts"])

    def test_undo_and_persistence(self):
        t0 = 1_796_400_000
        t = self.j.buy("solana", ADDR, "PEPE", 0.001, 50_000, now=t0)
        self.j.sell("solana", ADDR, 0.0009, 50_000, now=t0 + 100)
        self.assertEqual(self.j.undo(t["id"]), "sell")
        self.assertIsNotNone(self.j.open_trade("solana", ADDR))
        again = Journal(self.path, PLAN)  # gespeichert
        self.assertEqual(len(again.trades), 1)
        self.assertIsNone(again.trades[0]["sell_ts"])
        self.assertEqual(self.j.undo(t["id"]), "buy")
        self.assertEqual(self.j.trades, [])
        self.assertIsNone(self.j.undo("gibtsnicht"))
        self.assertIsNone(self.j.sell("solana", ADDR, 0.001, 1, now=t0))  # nichts offen

    def test_summary(self):
        t0 = 1_796_400_000
        for i, (sig_delay, proceeds) in enumerate(((30, 18.0), (95, 12.0), (50, 15.6))):
            addr = f"Coin{i}" + "1" * 30
            self.j.buy("solana", addr, f"C{i}", 0.001, 50_000, now=t0 + i * 1000, signal_ts=t0 + i * 1000 - sig_delay)
            self.j.sell("solana", addr, 0.001, 50_000, now=t0 + i * 1000 + 400, proceeds_eur=proceeds)
        self.j.buy("solana", ADDR, "OPEN", 0.001, 50_000, now=t0 + 5000)
        s = self.j.summary({"solana:" + ADDR.lower(): 0.0012})
        self.assertEqual(s["closed"], 3)
        self.assertEqual(s["wins"], 2)
        self.assertAlmostEqual(s["sum_eur"], 0.6)
        self.assertAlmostEqual(s["avg_net"], (0.2 - 0.2 + 0.04) / 3)
        self.assertEqual(s["median_delay_s"], 50)
        self.assertEqual(s["late_buys"], 1)          # 95 s > 60 s laut Plan
        self.assertEqual(len(s["open"]), 1)
        self.assertAlmostEqual(s["open"][0]["gain_now"], 0.2)
        self.assertEqual(s["trades"][0]["symbol"], "OPEN")  # neueste zuerst


class PlanCompareTest(unittest.TestCase):
    def test_trades_are_matched_to_the_same_push(self):
        from memetracker.journal import plan_compare
        t_push = time.mktime((2026, 12, 4, 14, 0, 0, 0, 0, -1))
        key = f"solana:{ADDR}".lower()
        cache = {f"solana:{ADDR}@2026-12-04 14:00:00": {"exit": "zeit", "net_pct": 3.0},
                 f"solana:{ADDR}@2026-12-04 18:00:00": {"exit": "zeit", "net_pct": -20.0},   # spätere Push, anderer Trade
                 "solana:Anders1111111111111111111111111111@2026-12-04 14:00:00": {"exit": "zeit", "net_pct": 50.0},
                 f"solana:{ADDR}@2026-12-04 19:00:00": {"exit": "keine_daten", "net_pct": None}}
        trades = [{"key": key, "signal_ts": t_push + 20, "net": -0.02},       # 20 s Uhrzeit-Abweichung: passt
                  {"key": key, "signal_ts": t_push + 3600, "net": 0.10},      # keine Push in der Nähe
                  {"key": key, "signal_ts": None, "net": 0.05}]               # ohne Push
        out = plan_compare(trades, cache)
        self.assertEqual(out["n"], 1)
        self.assertAlmostEqual(out["real_avg"], -0.02)
        self.assertAlmostEqual(out["plan_avg"], 0.03)
        self.assertAlmostEqual(out["gap"], -0.05)
        self.assertEqual(plan_compare([], cache), {"n": 0})


class DayTextTest(unittest.TestCase):
    def test_day_text_for_daily_report(self):
        j = Journal("", PLAN)
        t0 = time.mktime((2026, 12, 4, 14, 0, 0, 0, 0, -1))
        j.buy("solana", ADDR, "PEPE", 0.001, 50_000, now=t0, signal_ts=t0 - 50)
        j.sell("solana", ADDR, 0.0012, 50_000, now=t0 + 500, proceeds_eur=16.5)
        j.buy("solana", "Other" + "1" * 30, "B", 0.001, 50_000, now=t0 + 1000, signal_ts=t0 + 1000 - 70)
        j.sell("solana", "Other" + "1" * 30, 0.001, 50_000, now=t0 + 1400, proceeds_eur=13.5)
        self.assertEqual(j.day_text("2026-12-04"), "2 Trades · Ø netto +0,0 % · +0,00 € · Kauf im Median 60 s nach der Push")
        self.assertIsNone(j.day_text("2026-12-05"))


class ManualWatchTest(unittest.TestCase):
    def test_manual_position_replaces_signal_and_is_removed_after_sell(self):
        w = TargetWatch(PLAN)
        key = f"solana:{ADDR}".lower()
        now = time.time()
        w.open[key] = {"ts": now - 300, "price": 1.0, "liq": 50_000, "symbol": "PEPE", "chain": "solana",
                       "address": ADDR, "signal": "BUY", "url": "https://dexscreener.com/x"}
        w.add_manual({"key": key, "ts": now - 60, "price": 1.2, "liq": None, "symbol": "PEPE", "chain": "solana",
                      "address": ADDR})
        pos = w.open[key]
        self.assertTrue(pos["manual"])
        self.assertEqual(pos["price"], 1.2)          # ab deinem Kaufkurs
        self.assertEqual(pos["liq"], 50_000)         # Liquidität vom Signal übernommen
        self.assertEqual(pos["url"], "https://dexscreener.com/x")
        self.assertTrue(w.snapshot(now)[0]["manual"])
        m = make_market(address=ADDR, price_usd=1.8, liquidity_usd=50_000)
        hits = w.check({key: m}, now=now)
        self.assertEqual(hits[0]["kind"], "ziel")    # +50 % ab 1,2
        self.assertIn("seit deinem Kauf", exit_push_payload(hits[0], w)["body"])
        self.assertIn("seit deinem Kauf", exit_telegram_text(hits[0], w))
        w.add_manual({"key": key, "ts": now, "price": 1.0, "chain": "solana", "address": ADDR})
        self.assertTrue(w.remove(key))
        self.assertEqual(w.check({key: m}, now=now + 1), [])


class JournalServerTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.cfg["journal_file"] = os.path.join(self.tmp.name, "journal.json")
        self.ctx = AppContext(self.cfg, StubScanner(self.cfg), PushManager(self.cfg, self.secret),
                              self.secret["access_key"], 90)
        self.market = make_market(address=ADDR, price_usd=0.002, liquidity_usd=60_000)
        self.ctx.scanner.dex = FakeDex([self.market])

    def test_buy_measures_delay_and_feeds_exit_watch(self):
        now = time.time()
        self.ctx.state.data[self.market.key] = {"ts": now - 45, "signal": "BUY"}
        trade = self.ctx.journal_buy("solana", ADDR, stake_eur=20, now=now)
        self.assertEqual(trade["buy_price"], 0.002)
        self.assertEqual(trade["stake_eur"], 20)
        self.assertAlmostEqual(trade["delay_s"], 45, delta=1)
        self.assertEqual(self.ctx.apply_watch_ops(), 1)
        pos = self.ctx.watch.open[self.market.key.lower()]
        self.assertTrue(pos["manual"])
        self.ctx.journal_sell("solana", ADDR, proceeds_eur=22, now=now + 300)
        self.ctx.apply_watch_ops()
        self.assertEqual(self.ctx.watch.open, {})
        self.assertIsNone(self.ctx.journal_sell("solana", ADDR))
        s = self.ctx.journal_summary()
        self.assertEqual(s["closed"], 1)
        self.assertAlmostEqual(s["avg_net"], 0.1)

    def test_open_trade_shows_current_gain_from_last_scan(self):
        self.ctx.journal_buy("solana", ADDR)
        self.ctx.set_payload({"generated_at": time.time(), "stats": {},
                              "tokens": [{"chain": "solana", "address": ADDR, "price_usd": 0.0025}]})
        s = self.ctx.journal_summary()
        self.assertAlmostEqual(s["open"][0]["gain_now"], 0.25)

    def test_undo_keeps_exit_watch_in_sync(self):
        now = time.time()
        trade = self.ctx.journal_buy("solana", ADDR, now=now)
        self.ctx.apply_watch_ops()
        key = self.market.key.lower()
        self.assertIn(key, self.ctx.watch.open)
        self.ctx.journal_sell("solana", ADDR, now=now + 60)
        self.ctx.apply_watch_ops()
        self.assertNotIn(key, self.ctx.watch.open)
        self.assertEqual(self.ctx.journal_undo(trade["id"]), "sell")    # Verkauf war ein Vertipper
        self.ctx.apply_watch_ops()
        self.assertEqual(self.ctx.watch.open[key]["ts"], trade["buy_ts"])  # Meldungen wieder ab dem Kauf
        self.assertEqual(self.ctx.journal_undo(trade["id"]), "buy")     # Kauf war auch einer
        self.ctx.apply_watch_ops()
        self.assertNotIn(key, self.ctx.watch.open)

    def test_daily_report_contains_journal_and_progress(self):
        from unittest import mock
        from memetracker.server import send_daily_report
        day = time.strftime("%Y-%m-%d")
        now = time.time()
        self.ctx.journal.buy("solana", ADDR, "PEPE", 0.001, 50_000, now=now - 600, signal_ts=now - 650)
        self.ctx.journal.sell("solana", ADDR, 0.0011, 50_000, now=now - 60, proceeds_eur=16.5)
        sent = []
        self.ctx.scanner.gecko = None
        self.ctx.push.notify_payload = lambda payload, signal: sent.append(payload) or 1
        bilanz = {"rows": [{"time": f"{day} 10:00:00", "plan": {"exit": "zeit", "net_pct": -2.0}}],
                  "plan_summary": {"count": 1}, "plan_all": {"count": 42, "avg_net": -1.25}}
        with mock.patch("memetracker.server.compute_bilanz", return_value=bilanz):
            send_daily_report(self.ctx, day, telegram=False, say=lambda m, e: None)
        body = sent[0]["body"]
        self.assertIn("📓 Dein Tagebuch: 1 Trade · Ø netto +10,0 % · +1,50 € · Kauf im Median 50 s nach der Push", body)
        # Lernprotokoll: Momentaufnahme des Abends, ein Tag nur einmal
        from memetracker.analysis import read_learning_log
        log = read_learning_log(self.ctx.learning_log_path())
        self.assertEqual([(r["art"], r["name"], r["anzahl"]) for r in log],
                         [("nachweis", "bilanz_nach_plan", "42"), ("tagebuch", "eigene_trades", "1")])
        self.assertTrue(self.ctx.learning_log_path().startswith(self.tmp.name))
        with mock.patch("memetracker.server.compute_bilanz", return_value=bilanz):
            send_daily_report(self.ctx, day, telegram=False, say=lambda m, e: None)
        self.assertEqual(len(read_learning_log(self.ctx.learning_log_path())), 2)
        hist = self.ctx.learning_history()
        self.assertEqual(hist[0]["proof"]["n"], 42)
        self.assertIn("📈 Nachweis: 42 von 370 Kaufsignalen nach Plan bewertet, bisher Ø netto −1,2 %".replace("−", "-"),
                      body.replace("−", "-"))

    def test_open_trades_survive_a_restart(self):
        now = time.time()
        self.ctx.journal_buy("solana", ADDR, now=now - 120)              # vor 2 min gekauft
        self.ctx.journal.buy("solana", "Alt" + "1" * 32, "ALT", 1.0, 50_000, now=now - 3600)   # vor 1 h: vorbei
        again = AppContext(self.cfg, StubScanner(self.cfg), PushManager(self.cfg, self.secret),
                           self.secret["access_key"], 90)                 # Neustart des Servers
        self.assertEqual(again.apply_watch_ops(), 1)
        pos = again.watch.open[self.market.key.lower()]
        self.assertTrue(pos["manual"])
        self.assertAlmostEqual(pos["ts"], now - 120, delta=1)

    def test_running_signals_survive_a_restart(self):
        import csv
        from memetracker.alerts import LOG_FIELDS
        now = time.time()
        with open(self.cfg["signal_log"], "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=LOG_FIELDS, delimiter=";")
            w.writeheader()
            for minutes, addr, signal in ((3, ADDR, "BUY"), (30, "Alt" + "1" * 32, "BUY"), (2, "Wat" + "1" * 32, "WATCH")):
                w.writerow({"zeit": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now - minutes * 60)),
                            "chain": "solana", "adresse": addr, "symbol": "X", "signal": signal, "preis_usd": "0.002",
                            "liquiditaet_usd": "60000", "dexscreener": ""})
        again = AppContext(self.cfg, StubScanner(self.cfg), PushManager(self.cfg, self.secret),
                           self.secret["access_key"], 90)
        self.assertEqual(list(again.watch.open), [f"solana:{ADDR}".lower()])   # nur das laufende Kaufsignal
        self.assertFalse(again.watch.open[f"solana:{ADDR}".lower()].get("manual"))

    def test_buy_without_price_is_still_recorded(self):
        self.ctx.scanner.dex = None  # DexScreener nicht erreichbar
        trade = self.ctx.journal_buy("solana", ADDR, symbol="PEPE")
        self.assertIsNone(trade["buy_price"])
        self.assertEqual(self.ctx.apply_watch_ops(), 0)  # ohne Kurs keine Ausstiegsmeldungen
        self.assertEqual(len(self.ctx.journal.trades), 1)


class JournalHttpTest(JournalServerTest):
    def setUp(self):
        super().setUp()
        self.httpd = create_server(self.ctx, "127.0.0.1", 0)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def call(self, path, body=None, key=True):
        headers = {"X-Access-Key": self.secret["access_key"]} if key else {}
        data = json.dumps(body).encode() if body is not None else None
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read() or b"{}")

    def test_endpoints(self):
        self.assertEqual(self.call("/api/journal/buy", {"chain": "solana", "address": ADDR}, key=False)[0], 401)
        self.assertEqual(self.call("/api/journal/buy", {"chain": "mars", "address": ADDR})[0], 400)
        self.assertEqual(self.call("/api/journal/buy", {"chain": "solana", "address": "kurz"})[0], 400)
        self.assertEqual(self.call("/api/journal/buy", {"chain": "solana", "address": ADDR, "eur": "abc"})[0], 400)
        self.assertEqual(self.call("/api/journal/sell", {"chain": "solana", "address": ADDR})[0], 404)
        status, out = self.call("/api/journal/buy", {"chain": "solana", "address": ADDR, "eur": "12,5"})
        self.assertEqual(status, 200)
        self.assertEqual(out["trade"]["stake_eur"], 12.5)
        status, out = self.call("/api/journal/sell", {"chain": "solana", "address": ADDR, "eur": ""})
        self.assertEqual(status, 200)
        self.assertFalse(out["trade"]["exact"])      # aus dem Kurs geschätzt
        status, summary = self.call("/api/journal")
        self.assertEqual(status, 200)
        self.assertEqual(summary["closed"], 1)
        tid = summary["trades"][0]["id"]
        self.assertEqual(self.call("/api/journal/undo", {"id": tid})[1]["undone"], "sell")
        self.assertEqual(self.call("/api/journal/undo", {"id": "nix"})[0], 404)


if __name__ == "__main__":
    unittest.main()
