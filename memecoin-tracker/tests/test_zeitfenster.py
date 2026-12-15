import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "autotrader"))
from zeitfenster import block_of, mark_honeypots, per_source, suspicious, waehle  # noqa: E402


def ts(h, m=0, day=14):
    return datetime(2026, 12, day, h, m, tzinfo=timezone.utc).timestamp()


def trade(src, mint, entry, ret, stake=0.25, exits=None):
    return {"src": src, "mint": mint, "entry_ts": entry, "stake_sol": stake,
            "pol": {"fest50": {"ret": ret, "exits": exits or [[60, ret, 1.0, stake * (1 + ret)]]},
                    "nachziehen": {"ret": ret}}}


class ZeitfensterTest(unittest.TestCase):
    def test_block_uses_german_winter_time(self):
        self.assertEqual(block_of(ts(7, 50)), 2)      # 8:50 Uhr deutscher Zeit → 08–12
        self.assertEqual(block_of(ts(23, 30)), 0)     # 0:30 Uhr am nächsten Tag → 00–04
        self.assertEqual(block_of(ts(3, 0)), 1)       # 4:00 Uhr → 04–08

    def test_suspicious_quote(self):
        ok = trade("migriert", "a", ts(1), 0.1)
        bad = trade("migriert", "b", ts(1), -0.75, exits=[[30, -0.75, 1.0, 0.25 * 4.6]])
        self.assertFalse(suspicious(ok))
        self.assertTrue(suspicious(bad))

    def test_per_source_counts_each_coin_once_in_two_hours(self):
        tr = [trade("konsens", "x", ts(1), 0.1), trade("konsens", "x", ts(2), 0.2),
              trade("konsens", "x", ts(4), 0.3), trade("alle-kol", "x", ts(1, 1), 0.1)]
        s = per_source(tr)
        self.assertEqual(len(s["konsens"]), 2)
        self.assertEqual(len(s["alle-kol"]), 1)
        self.assertEqual(len(s["alle"]), 2)           # 01:00 und 04:00

    def test_choice_rule(self):
        good, bad = ts(7, 10), ts(13, 10)             # Block 08–12 (gut) und 12–16 (schlecht)
        rows = [(good, 10.0, "m")] * 15 + [(bad, -5.0, "m")] * 15 + [(ts(20), -50.0, "m")] * 2
        self.assertEqual(waehle(rows), [2])           # wenig Daten + Quelle insgesamt im Minus → aus
        rows = [(good, 10.0, "m")] * 15 + [(bad, -5.0, "m")] * 15 + [(ts(20), 1.0, "m")] * 2
        self.assertEqual(waehle(rows), [0, 1, 2, 4, 5])   # Quelle insgesamt im Plus → Blöcke mit wenig Daten an


    def test_honeypot_cache_counts_frozen_wallet_as_total_loss(self):
        tr = [trade("konsens", "x", ts(1), 0.9), trade("konsens", "y", ts(1), 0.2)]
        tr[0]["wallet"] = tr[1]["wallet"] = "W"
        self.assertEqual(mark_honeypots(tr, {"W|x": True, "W|y": False}), 1)
        self.assertEqual(sorted(r for _, r, _ in per_source(tr)["konsens"]), [-100.0, 20.0])


if __name__ == "__main__":
    unittest.main()
