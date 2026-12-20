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
        orig, orig_rpc = hl.fetch, hl.rpc_stats
        hl.fetch = lambda mint: antworten.pop(0)

        def kein_rpc(mint):
            raise RuntimeError("RPC gesperrt")
        hl.rpc_stats = kein_rpc                                            # Ersatzmessung schlägt fehl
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
            hl.fetch, hl.rpc_stats = orig, orig_rpc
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


    def test_ersatzmessung_ueber_die_blockchain(self):
        import base64
        import json as _json
        import tempfile

        def konto(owner_raw, menge):
            return {"pubkey": f"K{menge}", "account": {"data": [base64.b64encode(owner_raw + menge.to_bytes(8, "little")).decode(), "base64"]}}
        pool, wal, w2, w3 = bytes([1]) * 32, bytes([2]) * 32, bytes([3]) * 32, bytes([4]) * 32
        aufrufe = []

        lp_menge = {"wert": "0"}
        lp_mint_raw = bytes([9]) * 32

        def fake_rpc(method, params, timeout=30):
            aufrufe.append(method)
            if method == "getAccountInfo" and params[0] == "MINT":
                return {"value": {"owner": "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
                                  "data": {"parsed": {"info": {"supply": "1000"}}}}}
            if method == "getAccountInfo":                                 # Pool-Konto: LP-Mint ab Byte 107
                self.assertEqual(params[0], hl.b58(pool))
                raw = bytes(hl.LP_MINT_OFFSET) + lp_mint_raw + bytes(100)
                return {"value": {"data": [base64.b64encode(raw).decode(), "base64"]}}
            if method == "getTokenSupply":
                self.assertEqual(params[0], hl.b58(lp_mint_raw))
                return {"value": {"amount": lp_menge["wert"]}}
            if method == "getProgramAccounts":
                self.assertEqual(params[1]["filters"], [{"memcmp": {"offset": 0, "bytes": "MINT"}}])
                return [konto(pool, 200), konto(wal, 600), konto(w2, 50), konto(w3, 0)]
            if method == "getMultipleAccounts":
                return {"value": [{"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"} if e == hl.b58(pool)
                                  else {"owner": hl.SYSTEM_PROGRAMM} for e in params[0]]}
            raise AssertionError(method)
        orig = hl.rpc
        hl.rpc = fake_rpc
        try:
            s = hl.rpc_stats("MINT")
            lp_menge["wert"] = "5000"                                      # LP-Tokens im Umlauf: nicht gesperrt
            s_offen = hl.rpc_stats("MINT")
        finally:
            hl.rpc = orig
        self.assertEqual((s["lp_gesperrt_rpc"], s["lp_locked_pct"]), (True, 100.0))
        self.assertEqual((s_offen["lp_gesperrt_rpc"], s_offen["lp_locked_pct"]), (False, 0.0))
        self.assertTrue(hl.lp_gesperrt(s))
        self.assertFalse(hl.lp_gesperrt(s_offen))
        self.assertFalse(hl.lp_gesperrt({"risks": [hl.LP_OFFEN], "lp_gesperrt_rpc": True}))   # Rugcheck hat Vorrang
        self.assertIsNone(hl.lp_gesperrt({"risks": None}))
        self.assertEqual((s["top1_pct"], s["top10_pct"], s["top5"], s["holders"]), (60.0, 65.0, [60.0, 5.0], 3))
        self.assertEqual((s["top1_owner"], s["top1_amount"], s["top1_art"], s["quelle"]), (hl.b58(wal), 600, None, "rpc"))
        self.assertIsNone(s["risks"])
        self.assertEqual(hl.b58(bytes(32)), "1" * 32)
        # leerer Rugcheck-Bericht -> Ersatzmessung wird geschrieben, ohne Wiederholung
        orig_f, orig_s = hl.fetch, hl.rpc_stats
        hl.fetch = lambda mint: {"topHolders": [], "totalHolders": 0}
        hl.rpc_stats = lambda mint: {"top1_pct": 60.0, "top10_pct": 65.0, "holders": 3, "risks": None, "quelle": "rpc"}
        try:
            with tempfile.TemporaryDirectory() as d:
                wartend = {}
                self.assertTrue(hl.messung(d + "/h.jsonl", "M9", 5.0, wartend, 10.0))
                rec = _json.loads(open(d + "/h.jsonl").readline())
        finally:
            hl.fetch, hl.rpc_stats = orig_f, orig_s
        self.assertEqual((rec["mint"], rec["top1_pct"], rec["quelle"]), ("M9", 60.0, "rpc"))
        self.assertEqual(wartend, {})
        self.assertTrue(hl.gemessen(rec))


    def test_allein_lp_mit_blockchain_messung(self):
        t0 = hl.ALLEIN_LP_START_TS + 100
        trades = [trade("a", "M1", t0, 0.2), trade("b", "M2", t0 + 10, -1.0), trade("c", "M3", t0 + 20, 0.1)]
        holder = {"M1": [{"mint": "M1", "ts": t0, "top1_pct": 70.0, "top10_pct": 75.0, "holders": 9, "risks": None,
                          "lp_gesperrt_rpc": True}],
                  "M2": [{"mint": "M2", "ts": t0 + 10, "top1_pct": 70.0, "top10_pct": 75.0, "holders": 9,
                          "risks": None, "lp_gesperrt_rpc": False}],
                  "M3": [{"mint": "M3", "ts": t0 + 20, "top1_pct": 70.0, "top10_pct": 75.0, "holders": 9,
                          "risks": None, "lp_gesperrt_rpc": None}]}
        self.assertEqual(hl.allein_lp(trades, holder), [0.2])

    def test_rug_sperre_und_ausstieg_nach_lp(self):
        t0 = hl.PLUS_START_TS + 100

        def tr(i, mint, ts, f50, nz, liq):
            r = trade(i, mint, ts, f50)
            r["pol"]["nachziehen"] = {"ret": nz, "exits": [[900, nz, 1.0, 0.1 * (1 + nz)]]}
            r["liq"] = liq
            return r

        def h(mint, ts, top1, top10, **kw):
            return [{"mint": mint, "ts": ts, "top1_pct": top1, "top10_pct": top10, "holders": 50, **kw}]
        trades = [tr("a", "M1", t0, 0.5, 1.2, 9000),                 # LP offen, allein -> nachziehen
                  tr("b", "M2", t0 + 10, 0.5, -0.3, 9000),           # LP gesperrt, allein -> fest50
                  tr("c", "M3", t0 + 20, -1.0, -1.0, 40000),         # LP offen, Liquidität 40k -> Rug-Sperre
                  tr("d", "M4", t0 + 30, 0.2, 0.4, 40000),           # LP gesperrt, 40k -> zählt (fest50)
                  tr("e", "M5", t0 + 40, 0.1, 0.6, 9000),            # LP unbekannt -> fest50
                  tr("f", "M6", t0 + 50, 0.3, -0.2, 9000),           # LP gesperrt, nicht allein -> fest50
                  tr("g", "M7", t0 + 60, -0.5, 0.9, 30000),          # LP unbekannt, 30k -> Rug-Sperre
                  tr("h", "M8", hl.PLUS_START_TS - 50, 0.5, 0.9, 9000)]  # vor dem Start
        holder = {"M1": h("M1", t0, 80.0, 81.0, risks=[hl.LP_OFFEN]),
                  "M2": h("M2", t0 + 10, 60.0, 62.0, risks=[]),
                  "M3": h("M3", t0 + 20, 30.0, 33.0, risks=[hl.LP_OFFEN]),
                  "M4": h("M4", t0 + 30, 30.0, 33.0, risks=None, lp_gesperrt_rpc=True),
                  "M5": h("M5", t0 + 40, 70.0, 72.0, risks=None, lp_gesperrt_rpc=None),
                  "M6": h("M6", t0 + 50, 31.0, 75.0, risks=[]),
                  "M7": h("M7", t0 + 60, 70.0, 71.0, risks=None),
                  "M8": h("M8", hl.PLUS_START_TS - 50, 80.0, 81.0, risks=[hl.LP_OFFEN])}
        self.assertEqual(sorted(hl.plus(trades, holder)), sorted([1.2, 0.5, 0.2, 0.1, 0.3]))
        self.assertEqual(sorted(hl.plus(trades, holder, nur_allein=True)), sorted([1.2, 0.5, 0.2, 0.1]))
        self.assertEqual(sorted(hl.rug_muster_info(trades, holder)), [-1.0, -0.5])
        self.assertEqual(hl.ausstieg_nach_lp(holder["M1"][0]), "nachziehen")
        self.assertEqual(hl.ausstieg_nach_lp(holder["M5"][0]), "fest50")

    def test_echt_regel(self):
        t0 = hl.ECHT_START_TS + 100
        trades = [trade("a", "M1", t0, 0.5), trade("b", "M2", t0 + 10, -1.0), trade("c", "M3", t0 + 20, 0.2),
                  trade("d", "M4", hl.ECHT_START_TS - 50, 0.4)]
        trades[1]["liq"] = 40000                                               # Rug-Muster
        holder = {"M1": [{"mint": "M1", "ts": t0, "top1_pct": 40.0, "top10_pct": 70.0, "holders": 9, "risks": []}],
                  "M2": [{"mint": "M2", "ts": t0 + 10, "top1_pct": 40.0, "top10_pct": 42.0, "holders": 9,
                          "risks": [hl.LP_OFFEN]}],
                  "M3": [{"mint": "M3", "ts": t0 + 20, "top1_pct": 10.0, "top10_pct": 30.0, "holders": 9, "risks": []}],
                  "M4": [{"mint": "M4", "ts": hl.ECHT_START_TS - 50, "top1_pct": 50.0, "top10_pct": 52.0, "holders": 9,
                          "risks": []}]}
        self.assertEqual(hl.echt_regel(trades, holder), [0.5])

    def test_ohne_pumpfun(self):
        t0 = hl.OHNE_PF_START_TS + 100
        trades = [trade("a", "M1", t0, 0.5), trade("b", "M2", t0 + 10, -1.0), trade("c", "M3", t0 + 20, 0.2),
                  trade("d", "M4", hl.OHNE_PF_START_TS - 50, 0.4), trade("e", "M5", t0 + 30, -0.3)]
        holder = {"M1": [{"mint": "M1", "ts": t0, "top1_pct": 40.0, "top10_pct": 70.0, "holders": 9, "risks": [],
                          "launchpad": None, "quelle": "rpc"}],
                  "M2": [{"mint": "M2", "ts": t0 + 10, "top1_pct": 40.0, "top10_pct": 80.0, "holders": 9, "risks": [],
                          "launchpad": "Pump.Fun"}],
                  "M3": [{"mint": "M3", "ts": t0 + 20, "top1_pct": 10.0, "top10_pct": 30.0, "holders": 9, "risks": []}],
                  "M4": [{"mint": "M4", "ts": hl.OHNE_PF_START_TS - 50, "top1_pct": 50.0, "top10_pct": 52.0,
                          "holders": 9, "risks": []}],
                  "M5": [{"mint": "M5", "ts": t0 + 30, "top1_pct": 82.0, "top10_pct": 83.0, "holders": 9, "risks": [],
                          "launchpad": "letsbonk"}]}
        self.assertEqual(hl.ohne_pumpfun(trades, holder), [0.5, -0.3])

    def test_tagesbremse(self):
        t0 = hl.BREMSE_START_TS + 100
        rets = [-1.0, -1.0, -1.0, 0.5, 0.4]                 # drei Totalverluste = −45 €, danach Pause bis Mitternacht
        trades = [trade(str(i), f"M{i}", t0 + i * 1000, x) for i, x in enumerate(rets)]
        trades.append(trade("x", "MX", t0 + 24 * 3600, 0.3))  # nächster Tag: wieder kaufen
        trades.append(trade("y", "MY", hl.BREMSE_START_TS - 50, -1.0))  # vor dem Start: zählt nicht
        holder = {r["mint"]: [{"mint": r["mint"], "ts": r["entry_ts"], "top1_pct": 40.0, "top10_pct": 50.0,
                               "holders": 9, "risks": []}] for r in trades}
        self.assertEqual(hl.tagesbremse(trades, holder), [-1.0, -1.0, -1.0, 0.3])
        # noch offene Verluste zählen erst, wenn sie geschlossen sind
        trades2 = [trade("a", "A", t0, -1.0, [[5000, -1.0, 1.0, 0.0]]), trade("b", "B", t0 + 10, -1.0),
                   trade("c", "C", t0 + 20, -1.0), trade("d", "D", t0 + 900, 0.2)]
        holder2 = {r["mint"]: [{"mint": r["mint"], "ts": r["entry_ts"], "top1_pct": 40.0, "top10_pct": 50.0,
                                "holders": 9, "risks": []}] for r in trades2}
        self.assertEqual(hl.tagesbremse(trades2, holder2), [-1.0, -1.0, -1.0, 0.2])

    def test_ohne_serie_und_warte_einstieg(self):
        t0 = hl.SERIE_START_TS + 100
        trades = [trade("a", "M1", t0, 0.5), trade("b", "M2", t0 + 10, -1.0), trade("c", "M3", t0 + 20, 0.2),
                  trade("d", "M4", hl.SERIE_START_TS - 50, 0.4)]
        pf = {"launchpad": "Pump.Fun", "holders": 9, "risks": []}
        holder = {"M1": [{"mint": "M1", "ts": t0, "top1_pct": 40.0, "top10_pct": 50.0, **pf}],       # Rest 10: kein Muster
                  "M2": [{"mint": "M2", "ts": t0 + 10, "top1_pct": 40.0, "top10_pct": 78.0, **pf}],  # Muster
                  "M3": [{"mint": "M3", "ts": t0 + 20, "top1_pct": 40.0, "top10_pct": 78.0, "holders": 9,
                          "risks": [], "launchpad": None}],                                         # nicht Pump.Fun
                  "M4": [{"mint": "M4", "ts": hl.SERIE_START_TS - 50, "top1_pct": 40.0, "top10_pct": 50.0, **pf}]}
        self.assertEqual(hl.ohne_serie(trades, holder), [0.5, 0.2])
        trades[0]["pol"]["warte60"] = {"ret": 0.3}
        trades[1]["pol"]["warte60"] = {"ret": None, "why": "nicht gekauft"}
        gek, ohne, fest = hl.warte_einstieg(trades, holder)
        self.assertEqual((gek, ohne, fest), ([0.3], 1, [0.5, -1.0]))

    def test_nur_werktags(self):
        t0 = hl.WERKTAG_START_TS              # Mo 21.12. 8:00 deutsche Zeit
        trades = [trade("a", "M1", t0 + 60, 0.5),                  # Mo 8:01 -> drin
                  trade("b", "M2", t0 + 12 * 3600 + 60, -1.0),     # Mo 20:01 -> draußen
                  trade("c", "M3", t0 + 4 * 86400 + 3600, 0.2),    # Fr 9:00 -> drin
                  trade("d", "M4", t0 + 5 * 86400 + 3600, 0.4),    # Sa 9:00 -> draußen
                  trade("e", "M5", t0 - 3600, 0.3)]                # vor dem Start
        holder = {f"M{i}": [{"mint": f"M{i}", "ts": tr["entry_ts"], "top1_pct": 40.0, "top10_pct": 50.0,
                             "holders": 9, "risks": []}] for i, tr in enumerate(trades, 1)}
        self.assertTrue(hl.werktag_tags(t0))
        self.assertFalse(hl.werktag_tags(t0 - 1))
        self.assertEqual(hl.nur_werktags(trades, holder), [0.5, 0.2])
        self.assertEqual(hl.nur_werktags(trades, holder, drinnen=False), [-1.0, 0.4])


if __name__ == "__main__":
    unittest.main()
