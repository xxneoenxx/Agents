import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "autotrader"))
import ehrlich  # noqa: E402


def trade(i, src, mint, ret, wallet="W", entry=1000, close=1100, liq=8000):
    return {"id": str(i), "src": src, "mint": mint, "wallet": wallet, "entry_ts": entry, "close_ts": close,
            "liq": liq, "pol": {"nachziehen": {"ret": ret}, "fest50": {"ret": ret}}}


class EhrlichTest(unittest.TestCase):
    def test_name_copies_need_same_name_on_an_earlier_other_coin(self):
        def mig(i, mint, name, entry):
            t = trade(i, "migriert", mint, .1, entry=entry)
            t["name"] = name
            return t
        rows = [mig(1, "A", "BROK", 10), mig(2, "B", "brok ", 20), mig(3, "A", "BROK", 9000),
                mig(4, "C", "TWO", 30), mig(6, "E", "", 50), dict(trade(5, "konsens", "D", .1, entry=5), name="TWO")]
        # 2: anderer Coin mit demselben Namen danach -> Welle; 3: derselbe Coin erneut -> nein;
        # 4: neuer Name (der konsens-Trade zählt nicht als Vorgeschichte); 6: kein Name
        self.assertEqual(ehrlich.name_copies(rows), {"2"})

    def test_x_link_uses_latest_observation_before_entry(self):
        import json
        import tempfile
        s = ehrlich.XLINK_START
        rows = [trade(i, "konsens", f"M{i}", .1, entry=s + 5000) for i in range(1, 6)]
        rows.append(trade(6, "konsens", "M6", .1, entry=s - 10))            # vor dem Start: nicht bewertet
        obs = [{"ts": s + 4900, "key": "solana:M1", "market": {"socials": [{"type": "twitter", "url": "https://x.com/a"}]}},
               {"ts": s + 4000, "key": "solana:M2", "market": {"socials": [{"type": "twitter"}]}},
               {"ts": s + 4950, "key": "solana:M2", "market": {"socials": [{"type": "telegram"}]}},  # neuere ohne X
               {"ts": s + 5100, "key": "solana:M3", "market": {"socials": [{"type": "twitter"}]}},  # erst danach
               {"ts": s + 1000, "key": "solana:M4", "market": {"socials": [{"type": "twitter"}]}},  # über 60 min alt
               {"ts": s + 4990, "key": "solana:M5", "market": {"socials": [{"type": "X"}]}}]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as fh:
            for o in obs:
                fh.write(json.dumps(o, separators=(",", ":")) + "\n")
        xl = ehrlich.x_link_ids(rows, fh.name)
        os.unlink(fh.name)
        self.assertEqual(xl, {"1": True, "2": False, "3": None, "4": None, "5": True})

    def test_launchpad_coins_are_not_checked(self):
        self.assertFalse(ehrlich.needs_check(trade(1, "konsens", "Abcpump", .5)))
        self.assertFalse(ehrlich.needs_check(trade(1, "konsens", "Abcbonk", .5)))
        self.assertFalse(ehrlich.needs_check(trade(1, "bot", "Xyz", .5, wallet=None)))
        self.assertTrue(ehrlich.needs_check(trade(1, "konsens", "Xyz", .5)))

    def test_frozen_wallet_counts_as_total_loss(self):
        frozen = lambda w, m: m == "HP"
        self.assertEqual(ehrlich.corrected(trade(1, "fomo", "HP", .9), "nachziehen", frozen), (-1.0, True))
        self.assertEqual(ehrlich.corrected(trade(2, "fomo", "OK", .9), "nachziehen", frozen), (.9, False))
        self.assertEqual(ehrlich.corrected(trade(3, "fomo", "HPpump", .9), "nachziehen", frozen), (.9, False))

    def test_budget_respects_max_open_and_returns_money_on_close(self):
        rows = [trade(i, "x", f"M{i}", .5, entry=i, close=100) for i in range(6)]
        end = ehrlich.budget_sim(rows, {t["id"]: .5 for t in rows}, budget=100, stake=15, max_open=4)
        self.assertAlmostEqual(end, 100 + 4 * 7.5)          # nur 4 gleichzeitig, je +7,50 €

    def test_dedupe_once_per_coin_and_two_hours(self):
        rows = [trade(1, "a", "M", .1, entry=0), trade(2, "b", "M", .2, entry=100), trade(3, "a", "M", .3, entry=8000)]
        self.assertEqual([t["id"] for t in ehrlich.dedupe(rows)], ["1", "3"])

    def test_offline_cache_does_not_query(self):
        import tempfile, json
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            json.dump({"W|A": True}, open(p, "w"))
            fc = ehrlich.FrozenCache(p, online=False)
            self.assertTrue(fc("W", "A"))
            self.assertIsNone(fc("W", "B"))                   # unbekannt, keine Abfrage
            line = ehrlich.line("t", [trade(1, "fomo", "A", .5), trade(2, "fomo", "B", .5)], "nachziehen", fc, True)
            self.assertIn("Honeypots 1 (ungeprüft 1)", line)


if __name__ == "__main__":
    unittest.main()
