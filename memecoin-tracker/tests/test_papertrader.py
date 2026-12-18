import json
import os
import tempfile
import time
import unittest
from types import SimpleNamespace

from memetracker.papertrader import PaperTrader, dedupe, summarize


def trade(src, mint, entry, ret_n, ret_s=None, close=None):
    return {"id": f"{entry}-{src}", "src": src, "mint": mint, "name": mint[:4], "entry_ts": entry,
            "close_ts": close or entry + 300, "liq": 12000, "peak_r": 0.3,
            "pol": {"nachziehen": {"ret": ret_n}, "schwung": {"ret": ret_s if ret_s is not None else ret_n}}}


class SummaryTest(unittest.TestCase):
    def test_summary_per_source_and_dedupe(self):
        now = time.time()
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "auto"))
            os.makedirs(os.path.join(d, "kol"))
            rows = [trade("fomo", "AAAA1", now - 5000, 0.5), trade("alle-kol", "AAAA1", now - 4990, 0.4),
                    trade("konsens", "BBBB2", now - 3000, -0.2), trade("fomo", "CCCC3", now - 100000, 0.1)]
            with open(os.path.join(d, "auto", "trades.jsonl"), "w") as f:
                f.write("\n".join(json.dumps(r) for r in rows) + "\nkaputt\n")
            json.dump({"open": {"x": {"src": "fomo", "name": "DDDD", "mint": "DDDD4", "entry_ts": now - 60}}},
                      open(os.path.join(d, "auto", "state.json"), "w"))
            json.dump({"W1": {"group": "fomo"}, "W2": {"group": "kolscan"}}, open(os.path.join(d, "kol", "wallets.json"), "w"))
            s = summarize(d, now)
        tot = s["policies"]["nachziehen"]["total"]
        self.assertEqual(tot["n"], 3)                       # AAAA1 nur einmal (2-h-Regel)
        self.assertAlmostEqual(tot["sum_eur"], (0.5 - 0.2 + 0.1) * 15, places=2)
        fomo = next(r for r in s["policies"]["nachziehen"]["sources"] if r["src"] == "fomo")
        self.assertEqual((fomo["n"], fomo["wins"]), (2, 2))
        self.assertEqual(s["day"]["nachziehen"]["n"], 2)    # der Trade von vor 28 h zählt nicht
        self.assertEqual(s["open"][0]["mint"], "DDDD4")
        self.assertEqual(s["wallets"], {"total": 2, "groups": {"fomo": 1, "kolscan": 1}})
        self.assertEqual(len(dedupe([trade("a", "M", 0, 0), trade("b", "M", 7300, 0)])), 2)

    def test_record_signals_writes_bot_observations(self):
        with tempfile.TemporaryDirectory() as d:
            p = PaperTrader({"autotrader": {"enabled": True, "folder": d}})
            os.makedirs(p.bot, exist_ok=True)
            m_sol = SimpleNamespace(chain="solana", address="MINT1", symbol="ABC")
            m_eth = SimpleNamespace(chain="ethereum", address="0x1", symbol="E")
            p.record_signals([SimpleNamespace(signal="BUY", market=m_sol), SimpleNamespace(signal="WATCH", market=m_sol),
                              SimpleNamespace(signal="STRONG_BUY", market=m_eth)], now=1.0)
            rows = [json.loads(x) for x in open(os.path.join(p.bot, "beobachtungen.jsonl"))]
        self.assertEqual(rows, [{"ts": 1.0, "key": "solana:MINT1", "signal": "BUY", "market": {"symbol": "ABC"}}])

    def test_disabled(self):
        p = PaperTrader({"autotrader": {"enabled": False}})
        self.assertFalse(p.start())
        self.assertEqual(p.summary(), {"enabled": False})


if __name__ == "__main__":
    unittest.main()
