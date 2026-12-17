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


    def test_zusatzangaben_zum_groessten_halter(self):
        rep = {"markets": [{"pubkey": "POOL", "liquidityBAccount": {"owner": "POOL"}, "lp": {"lpLockedPct": 100}}],
               "topHolders": [{"address": "v1", "owner": "POOL", "pct": 20.0, "amount": 1},
                              {"address": "a1", "owner": "CR", "pct": 60.0, "amount": 600, "insider": True},
                              {"address": "a2", "owner": "LOCK", "pct": 10.0, "amount": 100},
                              {"address": "a3", "owner": "W3", "pct": 2.0, "amount": 20}],
               "knownAccounts": {"LOCK": {"name": "Streamflow Vault", "type": "LOCKER"}},
               "creator": "CR", "creatorBalance": 600, "token": {"supply": 1000, "decimals": 6},
               "graphInsidersDetected": 3, "launchpad": {"name": "Pump.Fun"}, "score_normalised": 40,
               "totalHolders": 10, "risks": []}
        s = hl.holder_stats(rep)
        self.assertEqual((s["top1_pct"], s["top10_pct"]), (60.0, 72.0))
        self.assertEqual((s["top1_addr"], s["top1_owner"], s["top1_art"], s["top1_insider"], s["top1_amount"]),
                         ("a1", "CR", "CREATOR", True, 600))
        self.assertEqual(s["top5"], [60.0, 10.0, 2.0])
        self.assertEqual((s["creator_pct"], s["lp_locked_pct"]), (60.0, 100.0))
        self.assertEqual((s["insider"], s["launchpad"], s["score"]), (3, "Pump.Fun", 40))
        rep["topHolders"][1]["pct"] = 5.0          # jetzt ist der Locker der größte Halter
        self.assertEqual(hl.holder_stats(rep)["top1_art"], "LOCKER")
        self.assertIsNone(hl.holder_stats({"topHolders": []}).get("top1_addr"))

    def test_variante_allein_rest_und_start(self):
        t0 = hl.ALLEIN_START_TS + 100

        def tr(i, mint, ts, f50, nz):
            t = trade(i, mint, ts, f50)
            t["pol"]["nachziehen"] = {"ret": nz, "exits": []}
            return t
        trades = [tr("a", "M1", t0, 0.2, 0.5), tr("b", "M2", t0 + 10, -0.3, -0.3), tr("c", "M3", t0 + 20, 0.1, 0.0),
                  tr("d", "M4", hl.ALLEIN_START_TS - 50, 0.4, 0.4), tr("e", "M5", t0 + 30, 0.3, 0.3)]
        holder = {"M1": [{"mint": "M1", "ts": t0, "top1_pct": 70.0, "top10_pct": 75.0}],        # Rest 5 %: zählt
                  "M2": [{"mint": "M2", "ts": t0 + 10, "top1_pct": 31.0, "top10_pct": 75.0}],   # Rest 44 %: nicht
                  "M3": [{"mint": "M3", "ts": t0 + 20, "top1_pct": 40.0, "top10_pct": 60.0}],   # Rest genau 20 %: zählt
                  "M4": [{"mint": "M4", "ts": hl.ALLEIN_START_TS - 50, "top1_pct": 60.0, "top10_pct": 61.0}],
                  "M5": [{"mint": "M5", "ts": t0 + 30, "top1_pct": 95.0, "top10_pct": 96.0}]}   # über 90 %: nicht
        self.assertEqual(hl.allein(trades, holder), [0.2, 0.1])
        self.assertEqual(hl.allein(trades, holder, "nachziehen"), [0.5, 0.0])
        # die bisherige Variante bleibt unverändert
        self.assertEqual(sorted(hl.variante(trades, holder)), [-0.3, 0.1, 0.2, 0.4])


    def test_wal_vergleich_auf_gleichen_trades(self):
        t0 = hl.WAL_START_TS + 100

        def tr(i, mint, ts, rets, raus=None):
            t = trade(i, mint, ts, rets["fest50"])
            for k, v in rets.items():
                t["pol"][k] = {"ret": v, "exits": []}
            if raus:
                t["wal_raus"] = raus
            return t

        def full(a, b, c, d):
            return {"fest50": a, "fest50+wal": b, "nachziehen": c, "nachziehen+wal": d}
        trades = [tr("a", "M1", t0, full(0.5, 0.5, 0.8, 0.8)),
                  tr("b", "M2", t0 + 10, full(-0.9, -0.2, -0.9, -0.2), raus=[60, 0.4, -0.1]),
                  tr("c", "M3", t0 + 20, {"fest50": 0.3}),                   # Großhalter ohne Wal-Beobachtung
                  tr("d", "M4", t0 + 30, full(0.1, 0.1, 0.1, 0.1)),           # kein Großhalter
                  tr("e", "M5", hl.WAL_START_TS - 10, full(0.2, 0.2, 0.2, 0.2))]   # vor dem Start
        holder = {"M1": [{"mint": "M1", "ts": t0, "top1_pct": 70.0, "top10_pct": 72.0}],
                  "M2": [{"mint": "M2", "ts": t0 + 10, "top1_pct": 31.0, "top10_pct": 75.0}],
                  "M3": [{"mint": "M3", "ts": t0 + 20, "top1_pct": 50.0, "top10_pct": 52.0}],
                  "M4": [{"mint": "M4", "ts": t0 + 30, "top1_pct": 5.0, "top10_pct": 20.0}],
                  "M5": [{"mint": "M5", "ts": hl.WAL_START_TS - 10, "top1_pct": 60.0, "top10_pct": 61.0}]}
        res, ohne, raus = hl.wal_vergleich(trades, holder)
        self.assertEqual(res["fest50"], [0.5, -0.9])
        self.assertEqual(res["fest50+wal"], [0.5, -0.2])
        self.assertEqual(res["nachziehen+wal"], [0.8, -0.2])
        self.assertEqual((ohne, raus), (1, 1))
        res, ohne, raus = hl.wal_vergleich(trades, holder, nur_allein=True)
        self.assertEqual(res["fest50+wal"], [0.5])
        self.assertEqual((ohne, raus), (1, 0))


    def test_variante_allein_lp_gesperrt(self):
        t0 = hl.ALLEIN_LP_START_TS + 100
        trades = [trade("a", "M1", t0, 0.2), trade("b", "M2", t0 + 10, -1.0), trade("c", "M3", t0 + 20, 0.1),
                  trade("d", "M4", hl.ALLEIN_LP_START_TS - 50, 0.4)]
        holder = {"M1": [{"mint": "M1", "ts": t0, "top1_pct": 70.0, "top10_pct": 75.0, "risks": []}],
                  "M2": [{"mint": "M2", "ts": t0 + 10, "top1_pct": 80.0, "top10_pct": 81.0, "risks": [hl.LP_OFFEN]}],
                  "M3": [{"mint": "M3", "ts": t0 + 20, "top1_pct": 31.0, "top10_pct": 75.0, "risks": []}],  # Rest 44 %
                  "M4": [{"mint": "M4", "ts": hl.ALLEIN_LP_START_TS - 50, "top1_pct": 60.0, "top10_pct": 61.0}]}
        self.assertEqual(hl.allein_lp(trades, holder), [0.2])
        self.assertIn(-1.0, hl.allein(trades, holder))                    # „allein“ zählt M2 (LP offen) weiter mit


    def test_leere_berichte_zaehlen_nicht_und_werden_wiederholt(self):
        import json as _json
        import tempfile
        voll = {"topHolders": [{"address": "a1", "owner": "W1", "pct": 40.0, "amount": 4}], "totalHolders": 50,
                "markets": [], "risks": []}
        leer = {"topHolders": [], "totalHolders": 0, "markets": [], "risks": [{"name": "Low Liquidity"}]}
        self.assertTrue(hl.bericht_leer(leer))
        self.assertTrue(hl.bericht_leer(None))
        self.assertFalse(hl.bericht_leer(voll))
        self.assertFalse(hl.gemessen({"top1_pct": 0.0, "holders": 0}))
        self.assertTrue(hl.gemessen({"top1_pct": 30.0, "holders": 120}))
        self.assertTrue(hl.gemessen({"top1_pct": 30.0}))                 # alte Messungen ohne Halterzahl
        antworten = []
        orig = hl.fetch
        hl.fetch = lambda mint: antworten.pop(0)
        try:
            with tempfile.TemporaryDirectory() as d:
                out = d + "/holder.jsonl"
                wartend = {}
                antworten[:] = [leer, voll]                                # erst leer, dann vollständig
                self.assertFalse(hl.messung(out, "M1", 1.0, wartend, 100.0))
                self.assertEqual(wartend["M1"]["faellig"], 100.0 + hl.WIEDERHOLEN_S[0])
                self.assertTrue(hl.messung(out, "M1", 1.0, wartend, 100.0))
                antworten[:] = [leer, leer, leer]                          # bleibt leer: nach 2 Wiederholungen schreiben
                self.assertFalse(hl.messung(out, "M2", 2.0, wartend, 200.0))
                self.assertFalse(hl.messung(out, "M2", 2.0, wartend, 200.0))
                self.assertTrue(hl.messung(out, "M2", 2.0, wartend, 200.0))
                antworten[:] = [None]                                      # Netzfehler
                self.assertTrue(hl.messung(out, "M3", 3.0, wartend, 300.0))
                recs = [_json.loads(l) for l in open(out)]
        finally:
            hl.fetch = orig
        self.assertEqual(wartend, {})
        self.assertEqual([(r["mint"], r.get("versuch"), r.get("leer"), r.get("fehler")) for r in recs],
                         [("M1", 1, None, None), ("M2", 2, True, None), ("M3", None, None, True)])
        self.assertEqual(recs[0]["top1_pct"], 40.0)
        # leere Messung zählt bei der Zuordnung als nicht gemessen
        t0 = hl.START_TS + 100
        trades = [trade("a", "M2", t0, 0.3)]
        g = hl.gruppen(trades, {"M2": [{"mint": "M2", "ts": t0, "top1_pct": 0.0, "top10_pct": 0, "holders": 0}]},
                       hl.START_TS)
        self.assertEqual(g["nicht gemessen"], [0.3])
        self.assertEqual(g["ohne Großhalter"], [])


if __name__ == "__main__":
    unittest.main()
