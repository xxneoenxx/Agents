import importlib.util
import os
import unittest

_P = os.path.join(os.path.dirname(__file__), "..", "tools", "autotrader", "holderlog.py")
_spec = importlib.util.spec_from_file_location("holderlog", _P)
hl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hl)


def trade(i, mint, ts, ret, exits=None):
    return {"id": i, "src": "migriert", "mint": mint, "entry_ts": ts, "stake_sol": 0.1,
            "pol": {"fest50": {"ret": ret, "exits": exits if exits is not None else [[600, ret, 1.0, 0.1 * (1 + ret)]]}}}


class HolderLogTest(unittest.TestCase):
    def test_pool_accounts_are_excluded(self):
        rep = {"markets": [{"pubkey": "POOL", "liquidityBAccount": {"owner": "POOL"}}],
               "topHolders": [{"address": "v1", "owner": "POOL", "pct": 70.0},
                              {"address": "a1", "owner": "W1", "pct": 25.0},
                              {"address": "a2", "owner": "W2", "pct": 3.0}],
               "totalHolders": 50, "risks": [{"name": "Single holder ownership"}]}
        s = hl.holder_stats(rep)
        self.assertEqual(s["top1_pct"], 25.0)
        self.assertEqual(s["top10_pct"], 28.0)
        self.assertEqual(s["risks"], ["Single holder ownership"])

    def test_groups_threshold_delay_and_dedupe(self):
        t0 = hl.START_TS + 100
        trades = [trade("a", "M1", t0, 0.2), trade("b", "M2", t0 + 10, -1.0), trade("c", "M3", t0 + 20, 0.1),
                  trade("d", "M1", t0 + 600, 0.5),          # gleicher Coin innerhalb 2 h: zählt nicht
                  trade("e", "M4", t0 + 30, 0.0), trade("f", "M5", hl.START_TS - 10, 0.3)]
        holder = {"M1": [{"mint": "M1", "ts": t0 - 3, "top1_pct": 10.0}],
                  "M2": [{"mint": "M2", "ts": t0 + 20, "top1_pct": 60.0}],
                  "M3": [{"mint": "M3", "ts": t0 + 200, "top1_pct": 5.0}]}  # zu weit vom Einstieg entfernt
        g = hl.gruppen(trades, holder, hl.START_TS)
        self.assertEqual(g["ohne Großhalter"], [0.2])
        self.assertEqual(g["mit Großhalter"], [-1.0])
        self.assertEqual(sorted(g["nicht gemessen"]), [0.0, 0.1])

    def test_stufen_und_variante_20_bis_90(self):
        t0 = hl.VARIANTE_START_TS + 100
        trades = [trade("a", "M1", t0, 0.2), trade("b", "M2", t0 + 10, -1.0), trade("c", "M3", t0 + 20, 0.1),
                  trade("d", "M4", t0 + 30, 0.4), trade("e", "M5", hl.VARIANTE_START_TS - 50, 0.3)]
        holder = {"M1": [{"mint": "M1", "ts": t0, "top1_pct": 10.0}],
                  "M2": [{"mint": "M2", "ts": t0 + 10, "top1_pct": 95.0}],
                  "M3": [{"mint": "M3", "ts": t0 + 20, "top1_pct": 77.0}],
                  "M4": [{"mint": "M4", "ts": t0 + 30, "top1_pct": 20.0}],     # genau 20 %: gehört nicht dazu
                  "M5": [{"mint": "M5", "ts": hl.VARIANTE_START_TS - 50, "top1_pct": 40.0}]}  # vor dem Start
        s = hl.stufen(trades, holder, hl.START_TS)
        self.assertEqual(s["bis 20 %"], [0.2, 0.4])
        self.assertEqual(s["20–50 %"], [0.3])
        self.assertEqual(s["50–90 %"], [0.1])
        self.assertEqual(s["über 90 %"], [-1.0])
        self.assertEqual(hl.variante(trades, holder), [0.1])
        # die vorab festgelegte Aufteilung bleibt unverändert
        g = hl.gruppen(trades, holder, hl.START_TS)
        self.assertEqual(g["ohne Großhalter"], [0.2, 0.4])
        self.assertEqual(sorted(g["mit Großhalter"]), [-1.0, 0.1, 0.3])


if __name__ == "__main__":
    unittest.main()
