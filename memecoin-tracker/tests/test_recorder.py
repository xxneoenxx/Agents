"""Tests für das Dauer-Lernen im Server (Lerndaten in Tagesordnern)."""
from __future__ import annotations

import os
import tempfile
import time
import unittest

from memetracker.analysis import features, load
from memetracker.config import DEFAULTS
from memetracker.forwardtest import LiveRecorder
from memetracker.scanner import ScanResult
from memetracker.scoring import evaluate

from tests.test_tracker import GREEN, clean_report, make_market


class FakeDex:
    def __init__(self, markets):
        self.markets = markets

    def best_markets(self, chain, addresses):
        return {m.address.lower(): m for m in self.markets if m.chain == chain and m.address in addresses}


def result_with(*evs):
    r = ScanResult()
    r.evaluations = list(evs)
    return r


class RecorderTest(unittest.TestCase):
    def test_records_deep_coins_throttled_and_polls_prices(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = {**DEFAULTS, "learning": {**DEFAULTS["learning"], "dir": os.path.join(tmp, "lerndaten")}}
            m = make_market()
            rec = LiveRecorder(cfg, FakeDex([make_market(price_usd=0.00012)]), say=lambda msg: None)
            ev = evaluate(m, clean_report(holders=5000), cfg, GREEN)
            ev.signal = "WATCH"
            shallow = evaluate(make_market(address="Shallow1"), None, cfg, GREEN)
            now = time.time()
            self.assertEqual(rec.record(result_with(ev, shallow), now=now), 1)   # nur tief geprüfte
            self.assertEqual(rec.record(result_with(ev), now=now + 30), 0)       # gedrosselt (2 min)
            ev.signal = "BUY"
            self.assertEqual(rec.record(result_with(ev), now=now + 60), 1)       # Kaufsignale immer
            self.assertEqual(rec.poll_prices(now=now + 90), 1)
            day = time.strftime("%Y-%m-%d", time.localtime(now))
            obs, prices = load(os.path.join(tmp, "lerndaten", day))
            self.assertEqual(len(obs), 2)
            self.assertEqual(len(prices[m.key.lower()]), 1)
            f = features(obs[0])
            self.assertEqual(f["holders"], 5000)
            self.assertEqual(f["stage"], "deep")
            # Ganzer Lerndaten-Ordner (alle Tage) lädt genauso
            obs_all, _ = load(os.path.join(tmp, "lerndaten"))
            self.assertEqual(len(obs_all), 2)

    def test_cleanup_removes_only_old_day_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "lerndaten")
            for name in ("2026-01-01", "2026-12-03", "notizen"):
                os.makedirs(os.path.join(root, name))
                open(os.path.join(root, name, "beobachtungen.jsonl"), "w").close()
            cfg = {**DEFAULTS, "learning": {**DEFAULTS["learning"], "dir": root, "keep_days": 30}}
            rec = LiveRecorder(cfg, FakeDex([]), say=lambda msg: None)
            now = time.mktime((2026, 12, 4, 12, 0, 0, 0, 0, -1))
            self.assertEqual(rec.cleanup(now=now), 1)
            self.assertEqual(sorted(os.listdir(root)), ["2026-12-03", "notizen"])

    def test_disabled(self):
        cfg = {**DEFAULTS, "learning": {**DEFAULTS["learning"], "enabled": False}}
        rec = LiveRecorder(cfg, FakeDex([]), say=lambda msg: None)
        ev = evaluate(make_market(), clean_report(), cfg, GREEN)
        self.assertEqual(rec.record(result_with(ev)), 0)


if __name__ == "__main__":
    unittest.main()
