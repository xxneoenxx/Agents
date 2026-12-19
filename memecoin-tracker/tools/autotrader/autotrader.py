"""Auto-Trader im Papiermodus: handelt Kandidaten automatisch – nur auf Papier, aber zu echten Live-Preisen.

Kein Geld, keine Wallet, kein Schlüssel. Preise kommen von Jupiter (lite-api.jup.ag):
  Kauf     = echtes Kaufangebot (Quote) SOL → Coin für den Einsatz (inkl. Pool-Gebühren und Preis-Auswirkung)
  Verlauf  = Jupiter-Preis alle `--takt` Sekunden (mehrere Coins je Abfrage)
  Verkauf  = echtes Verkaufsangebot Coin → SOL für die gehaltene Menge
Dazu 2 × 0,00005 SOL Netzwerk-/Priority-Gebühr je Trade.

Kandidaten (Quellen):
  bot        Kaufsignale des Bots im laufenden Papiertest (BUY/STRONG_BUY in beobachtungen.jsonl)
  vorauswahl neue Käufe der vorausgewählten KOL-Wallets (VORAUSWAHL_KOL.md), erkannt über ihre Bestände
  fomo       neue Käufe der Fomo-Trader
  konsens    mind. 2 verschiedene beobachtete Wallets kaufen denselben Coin binnen 30 min (Einstieg bei der 2.)
  Zusätzlich (Nachtrag 10.12.): konsens3 (mind. 3 Wallets), fomo-konsens (mind. 2 Fomo-Trader), frueh-konsens
  (mind. 2 Frühkäufer), alle-kol (jeder erkannte Wallet-Kauf als Vergleich, mit --alle)
  migriert   (Nachtrag 13.12. 16:40 UTC) frisch zu PumpSwap migrierte Coins: Pool beim ersten Auftauchen im Papiertest
             höchstens 10 min alt, Liquidität ab 5.000 $; zählt nicht in „alle“
Filter: Kauf der Wallet mind. 50 $ wert, Pool mind. 3.000 $ Liquidität (Jupiter; ausgewertet auch getrennt ab
10.000 $), Preis-Auswirkung beim Kauf höchstens 5 %, je Coin und Quelle 1× pro 2 h.

Jede Position wird mit mehreren Ausstiegsregeln parallel gerechnet (gleicher Einstieg), siehe POLICIES.

Aufruf: python3 autotrader.py ORDNER --kol KOLORDNER --papiertest DATENORDNER --vorauswahl JSON [--minuten 115]
"""
from __future__ import annotations

import argparse
import json
import os
import copy
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

JUP = "https://lite-api.jup.ag"
SOL = "So11111111111111111111111111111111111111112"
EUR_USD = 1.08
STAKE_EUR = 15.0
NET_FEE_SOL = 0.0001          # Netzwerk + Priority-Gebühr für Kauf und Verkauf zusammen
MIN_USD, MIN_LIQ = 50.0, 3_000.0   # Auswertung zusätzlich getrennt nach Liquidität ab 10.000 $
MAX_IMPACT = 0.05             # mehr als 5 % Preis-Auswirkung beim Kauf: nicht handeln
LOCK_S = 7200
NO_MIN_USD = {"fomo-roh"}          # Zusatzvariante ohne Mindestkauf der Wallet (Nachtrag 12.12. 14:15 UTC)
NOT_IN_ALL = {"fomo-roh", "migriert", "fomo-schnell", "fomo-sicher", "fomo-sicher-lp"}   # zählt nicht in die Gesamtwertung "alle"
# Quelle "fomo-schnell" (Nachträge 14.12. 12:00 und 13:45 UTC): Käufe der Fomo-Wallets aus einer eigenen, schnellen
# Beobachtung nur dieser Wallets (kolwatch.py watch ORDNER, Runde ~30 s statt ~4 min): neue Bestände wie bei "fomo"
# und zusätzlich genaue Käufe
FAST_GROUPS = ("fomo", "fomo-neu")
# Quellen "fomo-sicher" und "fomo-sicher-lp" (Nachtrag 14.12. 14:50 UTC, nach dem Honeypot-Verlust im echten Test):
# dieselben Kandidaten wie fomo, fomo-konsens, fomo-neu und fomo-schnell, jeder Coin einmal in 2 h, aber nur, wenn der
# Coin beim Einstieg sicher aussieht (mint_danger). "-lp" verlangt zusätzlich, dass laut Rugcheck mindestens 90 % der
# Liquidität im größten Pool gesperrt oder verbrannt sind.
FOMO_ALL = ("fomo", "fomo-konsens", "fomo-neu", "fomo-schnell")
SAFE_SOURCES = ("fomo-sicher", "fomo-sicher-lp")
RPC_URL = "https://api.mainnet-beta.solana.com"
RPC_FALLBACK = "https://solana-rpc.publicnode.com"
BAD_EXT = {"permanentDelegate", "transferHook", "pausableConfig", "defaultAccountState", "nonTransferable",
           "transferFeeConfig", "confidentialTransferMint"}
LP_MIN_LOCKED = 90.0


def _get_json(url: str, body: Optional[Dict[str, Any]] = None, timeout: float = 15) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "Accept": "application/json",
                                                         "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def mint_danger(mint: str) -> Optional[str]:
    """Grund, den Coin nicht zu kaufen (Freeze-/Mint-Authority, gefährliche Token-2022-Erweiterung), sonst None."""
    v, err = None, None
    for url in (RPC_URL, RPC_FALLBACK):      # Überprüfung 15.12.: zweiter Knoten, falls der erste nicht antwortet
        try:
            v = _get_json(url, {"jsonrpc": "2.0", "id": 1, "method": "getAccountInfo",
                                "params": [mint, {"encoding": "jsonParsed"}]})["result"]["value"]
            err = None
            break
        except Exception as exc:  # noqa: BLE001
            err = exc
    if err is not None:
        return f"Coin-Prüfung nicht möglich ({type(err).__name__})"
    if not v:
        return "Coin-Konto nicht gefunden"
    info = (v.get("data") or {}).get("parsed", {}).get("info", {})
    if info.get("freezeAuthority"):
        return "Freeze-Authority (Honeypot-Gefahr)"
    if info.get("mintAuthority"):
        return "Mint-Authority (Nachdrucken möglich)"
    ext = {e.get("extension") for e in info.get("extensions") or []} & BAD_EXT
    if ext:
        return f"Token-2022 {sorted(ext)}"
    return None


def lp_danger(mint: str) -> Optional[str]:
    """Grund, wenn im größten Pool (Rugcheck) weniger als LP_MIN_LOCKED % der Liquidität gesperrt sind."""
    try:
        d = _get_json(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=20)
    except Exception as exc:  # noqa: BLE001
        return f"Rugcheck nicht erreichbar ({type(exc).__name__})"
    mk = [m for m in d.get("markets") or [] if m.get("lp")]
    if not mk:
        return "Rugcheck kennt keinen Pool"
    top = max(mk, key=lambda m: float((m["lp"].get("quoteUSD") or 0)) + float(m["lp"].get("baseUSD") or 0))
    locked = float(top["lp"].get("lpLockedPct") or 0)
    if locked < LP_MIN_LOCKED:
        return f"Liquidität nur {locked:.0f} % gesperrt ({top.get('marketType')})"
    return None
CONSENSUS_S = 1800
DELAY_S = 10
# Überprüfung 15.12.2026 (Nachtrag in VORAB_PHASE11.md), nur Messungen, keine Regeländerung:
# - "gefahr": Ergebnis von mint_danger beim Einstieg für jede Quelle (None = keine Gefahr gefunden)
# - Einstiegs-Verzögerungstest: dieselbe Kaufanfrage 10 s später (delay_buy.jsonl), einmal je Coin und Minute
BUY_DELAY_DEDUP_S = 60
# Quelle "migriert" (Nachtrag 13.12. 16:40 UTC): Pool-Alter, Mindest-Liquidität laut Tracker, höchstes Zeilenalter
MIGRATED_DEX = "pumpswap"
MIGRATED_MAX_AGE_S, MIGRATED_MIN_LIQ, MIGRATED_MAX_DELAY_S = 600, 5_000.0, 120


def migrated(r: Dict[str, Any], now: float) -> bool:
    """Zeile des Papiertests = frisch zu PumpSwap migrierter Solana-Coin, der noch rechtzeitig gekauft werden kann."""
    m = r.get("market") or {}
    created = m.get("created_at_ms")
    if not str(r.get("key", "")).startswith("solana:") or m.get("dex") != MIGRATED_DEX or not created:
        return False
    ts = r.get("ts", 0)
    return (0 <= ts - created / 1000 <= MIGRATED_MAX_AGE_S and (m.get("liquidity_usd") or 0) >= MIGRATED_MIN_LIQ
            and now - ts <= MIGRATED_MAX_DELAY_S)

# ---------------------------------------------------------------- Ausstiegsregeln
# sl: Notbremse (Anteil); base_hold: ohne +arm nach so vielen Sekunden raus; arm: ab hier "Gewinnmodus";
# part: Anteil, der beim Erreichen von arm verkauft wird; trail: Abstand zum Hoch; floor: im Gewinnmodus nie unter
# diesen Gewinn; tp_max: spätestens hier alles raus; hold: längste Haltezeit; fast/fast_trail: Schwung-Regel.
POLICIES: Dict[str, Dict[str, Any]] = {
    "fest50": dict(sl=.25, tp_all=.50, hold=600),
    "nachziehen": dict(sl=.25, base_hold=600, arm=.50, trail=.20, floor=.30, tp_max=1.50, hold=1800),
    "halb+nachziehen": dict(sl=.25, base_hold=600, arm=.50, part=.5, trail=.20, floor=.25, tp_max=1.50, hold=1800),
    "schwung": dict(sl=.25, base_hold=600, arm=.50, trail=.15, fast=120, fast_trail=.30, floor=.30, tp_max=1.50,
                    hold=1800),
    # Nutzerwunsch 16.12.: auch +200 % / +300 % mitnehmen, aber abgesichert (Nachtrag 16.12. 17:42 UTC). Bei +100 %
    # wird die Hälfte verkauft (Einsatz zurück), der Rest läuft bis zum Ziel weiter, mit Stopp 35 % unter dem Hoch und
    # nie unter dem Einstieg; längstens 60 min. Die übrigen Regeln bleiben unverändert.
    "leiter200": dict(sl=.25, base_hold=600, arm=1.00, part=.5, trail=.35, floor=0.0, tp_max=2.00, hold=3600),
    "leiter300": dict(sl=.25, base_hold=600, arm=1.00, part=.5, trail=.35, floor=0.0, tp_max=3.00, hold=3600),
}
# Wal-Ausstieg (Nachtrag 17.12.2026, Nutzerwunsch: Fokus auf die Großhalter-Regel). Für Migriert-Positionen, bei denen
# holderlog beim Einstieg einen größten Halter (ohne Pool) mit über 20 % und höchstens 90 % gemessen hat, wird dessen
# Token-Konto alle WAL_TAKT_S Sekunden abgefragt. Hat er mindestens WAL_VERKAUF seines Bestands abgegeben (verkauft,
# verschoben oder Konto geschlossen), verkaufen die Zusatzregeln "fest50+wal" und "nachziehen+wal" sofort alles. Bis
# dahin verhalten sie sich genau wie fest50 bzw. nachziehen (ihr Zustand wird beim Zuordnen kopiert). Nur diese
# Positionen führen die beiden Regeln; alle anderen Regeln bleiben unverändert.
WAL_POLICIES = {"fest50+wal": "fest50", "nachziehen+wal": "nachziehen"}
for _k, _base in WAL_POLICIES.items():
    POLICIES[_k] = {**POLICIES[_base], "wal": True}
WAL_BEREICH = (20.0, 90.0)
WAL_VERKAUF = 0.20       # Anteil seines Bestands, ab dem verkauft wird
WAL_INFO = 0.05          # nur zur Information: Zeitpunkt, ab dem er mindestens 5 % abgegeben hat
WAL_TAKT_S = 10
WAL_ZUORDNUNG_S = 120    # so lange nach dem Einstieg wird auf die Messung von holderlog gewartet
WAL_VERZUG_S = 90        # Messung höchstens so weit vom Einstieg entfernt (wie holderlog.MAX_VERZUG_S)
# Warte-Einstieg (Nachtrag 19.12.2026, Nutzerwunsch nach dem Alarm am Abend): Für dieselben Großhalter-Positionen
# rechnet die Zusatzregel "warte60" einen eigenen, späteren Kauf: Sie wartet WARTE_S Sekunden und kauft nur, wenn der
# größte Halter bis dahin nicht WAL_VERKAUF oder mehr abgegeben hat (mindestens eine Bestandsabfrage ab WARTE_S − 10 s).
# Dann wird mit demselben Einsatz zum Kaufangebot in diesem Moment gekauft und wie fest50 ausgestiegen (Zeiten und
# Gewinn ab diesem Kauf). Hat er abgegeben, gibt es keinen Kauf (Ergebnis leer, Grund "nicht gekauft"). Kommt bis
# WARTE_S + 60 s keine Bestandsabfrage zustande, ebenfalls kein Kauf. Die übrigen Regeln bleiben unverändert.
WARTE_POLICY = "warte60"
WARTE_S = 60
POLICIES[WARTE_POLICY] = {**POLICIES["fest50"], "warte": True}


def decide(p: Dict[str, Any], st: Dict[str, Any], r: float, age: float) -> float:
    """Welcher Anteil der (noch gehaltenen) Position jetzt verkauft wird: 0 … 1.

    p = Regel, st = Zustand dieser Position (peak, armed, armed_age, held), r = Gewinn seit Einstieg (0,5 = +50 %),
    age = Sekunden seit Einstieg. Ändert st."""
    st["peak"] = max(st.get("peak", 0.0), r)
    if p.get("wal") and st.get("wal_raus"):
        return 1.0                                     # größter Halter hat abgegeben: sofort alles verkaufen
    if r <= -p["sl"]:
        return 1.0                                     # Notbremse
    if age >= p["hold"]:
        return 1.0                                     # längste Haltezeit
    if p.get("tp_all") is not None and r >= p["tp_all"]:
        return 1.0                                     # festes Ziel
    if not st.get("armed"):
        if p.get("arm") is not None and r >= p["arm"]:
            st["armed"], st["armed_age"] = True, age
            if p.get("part"):
                return p["part"]                       # Teilgewinn sichern
            return 0.0
        if p.get("base_hold") and age >= p["base_hold"]:
            return 1.0                                 # +50 % nicht erreicht: nach der Grundhaltezeit raus
        return 0.0
    if r >= p["tp_max"]:
        return 1.0                                     # Höchstziel
    trail = p["trail"]
    if p.get("fast") and st.get("armed_age", 1e9) <= p["fast"]:
        trail = p["fast_trail"]                        # schneller Anstieg: mehr Luft lassen
    stop = max(p["floor"], (1 + st["peak"]) * (1 - trail) - 1)
    return 1.0 if r <= stop else 0.0


# ---------------------------------------------------------------- Jupiter
class Jup:
    def __init__(self, gap: float = 1.1) -> None:
        self.gap, self.last, self.calls, self.errors = gap, 0.0, 0, 0

    def get(self, path: str) -> Optional[Dict[str, Any]]:
        for k in range(4):
            wait = self.last + self.gap - time.time()
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            self.calls += 1
            try:
                req = urllib.request.Request(JUP + path, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return json.load(resp)
            except urllib.error.HTTPError as exc:
                self.errors += 1
                if exc.code in (400, 404):
                    return None                        # keine Route / unbekannter Coin
                time.sleep(3 * (k + 1))
            except (urllib.error.URLError, OSError, ValueError):
                self.errors += 1
                time.sleep(3 * (k + 1))
        return None

    def prices(self, mints: List[str]) -> Dict[str, Dict[str, float]]:
        out: Dict[str, Dict[str, float]] = {}
        for i in range(0, len(mints), 50):
            d = self.get("/price/v3?ids=" + ",".join(mints[i:i + 50])) or {}
            for m, v in d.items():
                if isinstance(v, dict) and v.get("usdPrice"):
                    out[m] = {"usd": float(v["usdPrice"]), "liq": float(v.get("liquidity") or 0)}
        return out

    def quote(self, in_mint: str, out_mint: str, amount: int) -> Optional[Dict[str, Any]]:
        if amount <= 0:
            return None
        return self.get(f"/swap/v1/quote?inputMint={in_mint}&outputMint={out_mint}&amount={amount}&slippageBps=500")


# ---------------------------------------------------------------- Quellen
def tail(path: str, offset: int) -> Tuple[List[Dict[str, Any]], int]:
    rows: List[Dict[str, Any]] = []
    if not os.path.exists(path):
        return rows, offset
    with open(path, "rb") as fh:
        if offset > os.path.getsize(path):
            offset = 0                                  # Datei neu angelegt
        fh.seek(offset)
        data = fh.read()
    end = data.rfind(b"\n")
    if end < 0:
        return rows, offset
    for line in data[:end].splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows, offset + end + 1


class Trader:
    def __init__(self, a: argparse.Namespace) -> None:
        self.a = a
        self.state_f = os.path.join(a.folder, "state.json")
        try:
            self.state = json.load(open(self.state_f))
        except (OSError, ValueError):
            self.state = {}
        self.state.setdefault("offsets", {})
        self.state.setdefault("open", {})       # id -> Position
        self.state.setdefault("lock", {})       # "quelle|mint" -> bis
        self.state.setdefault("recent", {})     # mint -> [[ts, wallet], ...] (Konsens)
        self.jup = Jup()
        self.sol_usd = 0.0
        self.pre = set(json.load(open(a.vorauswahl)).get("wallets", {})) if a.vorauswahl else set()
        self.wallets = json.load(open(os.path.join(a.kol, "wallets.json")))
        self.log_f = open(os.path.join(a.folder, "trades.jsonl"), "a", encoding="utf-8")
        self.skip_f = open(os.path.join(a.folder, "skipped.jsonl"), "a", encoding="utf-8")
        # Verzögerungstest (Nachtrag 10.12.): jeder Verkauf wird 10 s später nochmals angefragt, um zu sehen, wie viel
        # eine langsamere echte Ausführung kostet. Ändert keine Regel, schreibt nur delay.jsonl.
        self.delay_f = open(os.path.join(a.folder, "delay.jsonl"), "a", encoding="utf-8")
        self.delay_buy_f = open(os.path.join(a.folder, "delay_buy.jsonl"), "a", encoding="utf-8")
        self.state.setdefault("delayed", [])
        # Wal-Ausstieg: Messungen von holderlog (gleicher Ordner) und Abfrage-Zeitpunkt
        self.holder_f = os.path.join(a.folder, "holder.jsonl")
        self.holder_off: Optional[int] = None
        self.holder_recs: Dict[str, List[Dict[str, Any]]] = {}
        self.last_wal = 0.0
        self.wal_fehler = 0

    def save(self) -> None:
        tmp = self.state_f + ".tmp"
        json.dump(self.state, open(tmp, "w"))
        os.replace(tmp, self.state_f)
        self.log_f.flush()
        self.skip_f.flush()

    # -------------------------------------------------- Kandidaten einsammeln
    def candidates(self, now: float) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        hold_f = os.path.join(self.a.kol, "holdings.jsonl")
        rows, self.state["offsets"]["hold"] = tail(hold_f, self.state["offsets"].get("hold", os.path.getsize(hold_f)
                                                                                         if os.path.exists(hold_f) else 0))
        for e in rows:
            if e.get("kind") != "up" or not e.get("new") or now - e["ts"] > 600:
                continue
            w, m = e["wallet"], e["mint"]
            info = {"ts": e["ts"], "mint": m, "wallet": w, "name": e.get("name"), "tokens": e["now"] - e["prev"]}
            group = lambda x: (self.wallets.get(x) or {}).get("group")
            if w in self.pre:
                out.append({**info, "src": "vorauswahl"})
            if group(w) == "fomo":
                out.append({**info, "src": "fomo"})
            if group(w) == "fomo-neu":
                out.append({**info, "src": "fomo-neu"})     # Fomo-Ranglisten vom 12.12. (Nachtrag), eigene Quelle
            if group(w) in ("fomo", "fomo-neu"):
                out.append({**info, "src": "fomo-roh"})     # Nachtrag 12.12. 14:15: ohne 50-$-Mindestkauf, nicht in "alle"
            rec =[x for x in self.state["recent"].get(m, []) if e["ts"] - x[0] <= CONSENSUS_S and x[1] != w]
            others = {x[1] for x in rec}
            if others:
                out.append({**info, "src": "konsens", "others": len(others)})
            # Zusätzliche Varianten (Nachtrag 10.12., Nutzerwunsch: möglichst viele Vergleichspunkte)
            if len(others) >= 2:
                out.append({**info, "src": "konsens3", "others": len(others)})          # mind. 3 Wallets
            if group(w) == "fomo" and any(group(o) == "fomo" for o in others):
                out.append({**info, "src": "fomo-konsens"})                             # mind. 2 Fomo-Trader
            if group(w) == "fruehkaeufer" and any(group(o) == "fruehkaeufer" for o in others):
                out.append({**info, "src": "frueh-konsens"})                            # mind. 2 Frühkäufer
            if self.a.alle:
                out.append({**info, "src": "alle-kol"})                                 # jeder Kauf (Vergleich)
            self.state["recent"][m] = (self.state["recent"].get(m, []) + [[e["ts"], w]])[-20:]
        if getattr(self.a, "schnell", None):
            fh_f = os.path.join(self.a.schnell, "holdings.jsonl")
            rows, self.state["offsets"]["schnell_hold"] = tail(fh_f, self.state["offsets"].get(
                "schnell_hold", os.path.getsize(fh_f) if os.path.exists(fh_f) else 0))
            for e in rows:
                if e.get("kind") != "up" or not e.get("new") or now - e["ts"] > 600:
                    continue
                if (self.wallets.get(e["wallet"]) or {}).get("group") not in FAST_GROUPS:
                    continue
                out.append({"ts": e["ts"], "mint": e["mint"], "wallet": e["wallet"], "src": "fomo-schnell",
                            "name": e.get("name"), "tokens": e["now"] - e["prev"]})
            fast_f = os.path.join(self.a.schnell, "trades.jsonl")
            rows, self.state["offsets"]["schnell"] = tail(fast_f, self.state["offsets"].get(
                "schnell", os.path.getsize(fast_f) if os.path.exists(fast_f) else 0))
            for e in rows:
                if e.get("kind") != "buy" or not e.get("ts") or now - e["ts"] > 600:
                    continue
                if (self.wallets.get(e["wallet"]) or {}).get("group") not in FAST_GROUPS:
                    continue
                out.append({"ts": e["ts"], "mint": e["mint"], "wallet": e["wallet"], "src": "fomo-schnell",
                            "name": e.get("name"), "tokens": e.get("tokens")})
        obs_f = os.path.join(self.a.papiertest, "beobachtungen.jsonl")
        rows, self.state["offsets"]["obs"] = tail(obs_f, self.state["offsets"].get("obs", os.path.getsize(obs_f)
                                                                                       if os.path.exists(obs_f) else 0))
        for r in rows:
            if r.get("signal") in ("BUY", "STRONG_BUY") and str(r.get("key", "")).startswith("solana:") \
                    and now - r.get("ts", 0) <= 300:
                out.append({"ts": r["ts"], "mint": r["key"].split(":", 1)[1], "src": "bot", "signal": r["signal"],
                            "name": (r.get("market") or {}).get("symbol"), "tokens": None})
            if migrated(r, now):
                out.append({"ts": r["ts"], "mint": r["key"].split(":", 1)[1], "src": "migriert",
                            "name": (r.get("market") or {}).get("symbol"), "tokens": None})
        # Sichere Fomo-Varianten (Nachtrag 14.12. 14:50 UTC): dieselben Kandidaten, Prüfung beim Einstieg
        out += [{**c, "src": s} for c in list(out) if c["src"] in FOMO_ALL for s in SAFE_SOURCES]
        # Konsens-Gedächtnis klein halten
        self.state["recent"] = {m: v for m, v in self.state["recent"].items() if now - v[-1][0] <= CONSENSUS_S}
        return out

    # -------------------------------------------------- Einstieg
    def safe_check(self, mint: str, now: float, lp: bool) -> Optional[str]:
        """Sicherheitsprüfung einmal je Coin und Minute zwischenspeichern (beide Varianten fragen denselben Coin ab)."""
        cache = self.__dict__.setdefault("_safe", {})
        key = (mint, lp)
        if key not in cache or now - cache[key][0] > 60:
            why = mint_danger(mint)
            if not why and lp:
                why = lp_danger(mint)
            cache[key] = (now, why)
        return cache[key][1]

    def enter(self, c: Dict[str, Any], now: float) -> None:
        key = f"{c['src']}|{c['mint']}"
        if self.state["lock"].get(key, 0) > now:
            return
        self.state["lock"][key] = now + LOCK_S
        pr = self.jup.prices([c["mint"]]).get(c["mint"])
        why = None
        if not pr:
            why = "kein Jupiter-Preis"
        elif pr["liq"] < MIN_LIQ:
            why = f"Liquidität {pr['liq']:.0f} $"
        elif c.get("tokens") is not None and c["src"] not in NO_MIN_USD and c["tokens"] * pr["usd"] < MIN_USD:
            why = f"Kauf der Wallet nur {c['tokens'] * pr['usd']:.0f} $"
        if not why and c["src"] in SAFE_SOURCES:
            why = self.safe_check(c["mint"], now, lp=c["src"] == "fomo-sicher-lp")
        stake_sol = STAKE_EUR * EUR_USD / self.sol_usd if self.sol_usd else 0
        q = None if why else self.jup.quote(SOL, c["mint"], int(stake_sol * 1e9))
        if not why and not q:
            why = "keine Kauf-Route"
        if not why:
            impact = float(q.get("priceImpactPct") or 0)
            if impact > MAX_IMPACT:
                why = f"Preis-Auswirkung {impact:.1%}"
        if why:
            self.skip_f.write(json.dumps({"ts": now, **c, "why": why}) + "\n")
            return
        tokens = int(q["outAmount"])
        mid_usd_raw = pr["usd"]
        pid = f"{int(now)}-{c['src']}-{c['mint'][:8]}"
        self.state["open"][pid] = {
            "id": pid, "src": c["src"], "mint": c["mint"], "name": c.get("name"), "wallet": c.get("wallet"),
            "signal_ts": c["ts"], "entry_ts": now, "stake_sol": stake_sol, "tokens": tokens,
            "mid_at_entry": mid_usd_raw, "liq": pr["liq"], "impact": float(q.get("priceImpactPct") or 0),
            "pol": {k: {"held": 1.0, "sol_back": 0.0, "peak": 0.0} for k in POLICIES
                    if not POLICIES[k].get("wal") and not POLICIES[k].get("warte")}}
        # Messungen der Überprüfung 15.12. (erst nach dem Kaufangebot, damit der Einstiegskurs unverändert bleibt)
        self.state["open"][pid]["gefahr"] = self.safe_check(c["mint"], now, lp=False)
        seen = self.state.setdefault("buy_delay_seen", {})
        if now - seen.get(c["mint"], 0) > BUY_DELAY_DEDUP_S:
            seen[c["mint"]] = now
            self.state.setdefault("delayed_buy", []).append({"id": pid, "src": c["src"], "mint": c["mint"],
                                                             "lamports": int(stake_sol * 1e9), "tokens": tokens,
                                                             "due": now + DELAY_S})

    # -------------------------------------------------- Verlauf und Ausstieg
    def wal_lesen(self) -> None:
        """Neue Messungen von holderlog (holder.jsonl) einlesen; beim Start die letzten ~300 kB."""
        try:
            size = os.path.getsize(self.holder_f)
        except OSError:
            return
        if self.holder_off is None or size < self.holder_off:
            self.holder_off = max(0, size - 300_000)
        if size == self.holder_off:
            return
        with open(self.holder_f, "rb") as f:
            f.seek(self.holder_off)
            data = f.read(size - self.holder_off)
        cut = data.rfind(b"\n") + 1
        self.holder_off += cut
        for line in data[:cut].splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and "ts" in rec and "mint" in rec:
                self.holder_recs.setdefault(rec["mint"], []).append(rec)
        cutoff = time.time() - 7200
        for m in [m for m, rs in self.holder_recs.items() if rs[-1]["ts"] < cutoff]:
            del self.holder_recs[m]

    def wal_zuordnen(self, now: float) -> None:
        """Migriert-Positionen ohne Zuordnung: Messung von holderlog suchen; bei Großhalter 20–90 % mit bekanntem Konto
        die Wal-Regeln als Kopie von fest50 und nachziehen anlegen."""
        lo, hi = WAL_BEREICH
        for pos in self.state["open"].values():
            if pos.get("src") != "migriert" or "wal" in pos:
                continue
            recs = [h for h in self.holder_recs.get(pos["mint"], [])
                    if abs(h["ts"] - pos["entry_ts"]) <= WAL_VERZUG_S and not h.get("fehler") and h.get("holders") != 0]
            if not recs:
                if now - pos["entry_ts"] > WAL_ZUORDNUNG_S:
                    pos["wal"] = None
                continue
            h = min(recs, key=lambda h: abs(h["ts"] - pos["entry_ts"]))
            try:
                menge0 = int(h.get("top1_amount"))
            except (TypeError, ValueError):
                menge0 = 0
            if not (lo < float(h.get("top1_pct") or 0) <= hi) or not h.get("top1_addr") or menge0 <= 0:
                pos["wal"] = None
                continue
            pos["wal"] = {"konto": h["top1_addr"], "menge0": menge0, "top1": h["top1_pct"],
                          "rest": round(float(h.get("top10_pct") or 0) - float(h["top1_pct"]), 2),
                          "art": h.get("top1_art")}
            for k, base in WAL_POLICIES.items():
                pos["pol"][k] = copy.deepcopy(pos["pol"][base])
            pos["pol"][WARTE_POLICY] = {"held": 1.0, "sol_back": 0.0, "peak": 0.0, "wartet": True}

    def wal_pruefen(self, now: float) -> None:
        """Bestand der beobachteten Großhalter abfragen (ein RPC-Aufruf für alle) und Abgaben vermerken."""
        if now - self.last_wal < WAL_TAKT_S:
            return
        watch = [pos for pos in self.state["open"].values() if pos.get("wal") and not pos.get("wal_raus")
                 and (any(pos["pol"].get(k, {}).get("held", 0) > 0 for k in WAL_POLICIES)
                      or pos["pol"].get(WARTE_POLICY, {}).get("wartet"))]
        if not watch:
            return
        self.last_wal = now
        try:
            vals = _get_json(RPC_URL, {"jsonrpc": "2.0", "id": 1, "method": "getMultipleAccounts",
                                       "params": [[p["wal"]["konto"] for p in watch],
                                                  {"encoding": "jsonParsed", "commitment": "confirmed"}]},
                             timeout=8)["result"]["value"]
        except Exception:  # noqa: BLE001 – Netz/Rate-Limit: beim nächsten Takt erneut
            self.wal_fehler += 1
            return
        for pos, v in zip(watch, vals):
            if v is None:
                menge = 0                                  # Konto geschlossen
            else:
                try:
                    menge = int(v["data"]["parsed"]["info"]["tokenAmount"]["amount"])
                except (KeyError, TypeError, ValueError):
                    continue
            abgabe = 1 - menge / pos["wal"]["menge0"]
            pos["wal_geprueft"] = round(now - pos["entry_ts"])   # letzte erfolgreiche Abfrage (Sekunden nach Einstieg)
            info = [round(now - pos["entry_ts"]), round(abgabe, 3), pos.get("last_r")]
            if abgabe >= WAL_INFO and "wal_5" not in pos:
                pos["wal_5"] = info
            if abgabe >= WAL_VERKAUF:
                pos["wal_raus"] = info
                for k in WAL_POLICIES:
                    if k in pos["pol"]:
                        pos["pol"][k]["wal_raus"] = True

    def step(self, now: float) -> None:
        if not self.state["open"]:
            return
        self.wal_lesen()
        self.wal_zuordnen(now)
        self.wal_pruefen(now)
        mints = sorted({p["mint"] for p in self.state["open"].values()})
        px = self.jup.prices(mints)
        for pid, pos in list(self.state["open"].items()):
            info = px.get(pos["mint"])
            age = now - pos["entry_ts"]
            if not info:
                if age > 3600:   # seit einer Stunde kein Preis: als Totalverlust schließen
                    for k, st in pos["pol"].items():
                        if st["held"] > 0:
                            st["held"] = 0.0
                            st["exit_why"] = "kein Preis mehr"
                    self.close(pid, pos, now)
                continue
            # Gewinn seit Einstieg: Mittelkurs jetzt gegen Mittelkurs beim Einstieg (Kaufkosten stecken im Verkauf
            # über die echte Quote)
            r = info["usd"] / pos["mid_at_entry"] - 1
            pos["last_seen"] = round(age)    # Messung 17.12.: letzter Preis (zeigt bei "kein Preis mehr", wann er fehlte)
            pos["last_r"], pos["peak_r"] = r, max(pos.get("peak_r", 0.0), r)
            for k, st in pos["pol"].items():
                if st["held"] <= 0:
                    continue
                r_k, age_k, tokens_k = r, age, pos["tokens"]
                if POLICIES[k].get("warte"):
                    if st.get("wartet"):
                        self.warte_kauf(pos, st, info, age)
                        continue
                    # eigener Einstieg: Gewinn und Haltezeit ab dem späteren Kauf
                    r_k, age_k, tokens_k = info["usd"] / st["mid0"] - 1, age - st["t0"], st["tokens"]
                if st.get("pending"):
                    st["peak"] = max(st.get("peak", 0.0), r_k)
                    frac = st["pending"]                       # früherer Verkauf kam nicht zustande: erneut versuchen
                else:
                    frac = decide(POLICIES[k], st, r_k, age_k)
                if frac > 0:
                    qty = int(tokens_k * st["held"] * min(1.0, frac)) if frac < 1 else int(tokens_k * st["held"])
                    q = self.jup.quote(pos["mint"], SOL, qty)
                    if not q:
                        # Kein Verkaufsangebot (Netz, Rate-Limit oder wirklich unverkäuflich): bis zu 1 min weiter
                        # versuchen, erst dann als Verlust buchen
                        st["pending"] = frac
                        st["sell_fail"] = st.get("sell_fail", 0) + 1
                        if st["sell_fail"] < 12:
                            continue
                        sol = 0.0
                        st["exit_why"] = "unverkäuflich (kein Verkaufsangebot)"
                    else:
                        sol = int(q["outAmount"]) / 1e9
                    st.pop("pending", None)
                    st["sell_fail"] = 0
                    st["sol_back"] += sol
                    if qty > 0 and sol > 0:
                        self.state["delayed"].append({"id": pos["id"], "src": pos["src"], "pol": k, "qty": qty,
                                                      "mint": pos["mint"], "sol": sol, "due": now + DELAY_S,
                                                      "stake_sol": pos["stake_sol"]})
                    st.setdefault("exits", []).append([round(age_k), round(r_k, 4), round(frac, 2), round(sol, 6)])
                    st["held"] = st["held"] * (1 - frac) if frac < 1 else 0.0
                    if st["held"] < 1e-6:
                        st["held"] = 0.0
            if all(st["held"] <= 0 for st in pos["pol"].values()):
                self.close(pid, pos, now)

    def warte_kauf(self, pos: Dict[str, Any], st: Dict[str, Any], info: Dict[str, Any], age: float) -> None:
        """Regel warte60: nach WARTE_S Sekunden kaufen, wenn der größte Halter noch hält (sonst kein Kauf)."""
        if age < WARTE_S:
            return
        if pos.get("wal_raus"):
            st.update(held=0.0, wartet=False, nicht_gekauft=True,
                      exit_why=f"nicht gekauft: größter Halter gab nach {pos['wal_raus'][0]} s ab")
            return
        if (pos.get("wal_geprueft") or -1) < WARTE_S - WAL_TAKT_S:
            if age > WARTE_S + 60:
                st.update(held=0.0, wartet=False, nicht_gekauft=True, exit_why="nicht gekauft: keine Bestandsabfrage")
            return                                         # auf eine aktuelle Bestandsabfrage warten
        q = self.jup.quote(SOL, pos["mint"], int(pos["stake_sol"] * 1e9))
        if not q or int(q.get("outAmount") or 0) <= 0:
            if age > WARTE_S + 60:
                st.update(held=0.0, wartet=False, nicht_gekauft=True, exit_why="nicht gekauft: kein Kaufangebot")
            return
        st.update(wartet=False, tokens=int(q["outAmount"]), mid0=info["usd"], t0=round(age),
                  impact=float(q.get("priceImpactPct") or 0))

    def close(self, pid: str, pos: Dict[str, Any], now: float) -> None:
        res = {}
        for k, st in pos["pol"].items():
            if st.get("nicht_gekauft") or st.get("wartet"):
                res[k] = {"ret": None, "exits": [], "why": st.get("exit_why") or "nicht gekauft"}
                continue
            ret = (st["sol_back"] - NET_FEE_SOL) / pos["stake_sol"] - 1 if pos["stake_sol"] else None
            res[k] = {"ret": round(ret, 4) if ret is not None else None, "exits": st.get("exits", []),
                      "why": st.get("exit_why")}
            if POLICIES.get(k, {}).get("warte"):
                res[k].update(t0=st.get("t0"), mid0=st.get("mid0"))
        self.log_f.write(json.dumps({**{k: pos[k] for k in ("id", "src", "mint", "name", "wallet", "signal_ts",
                                                             "entry_ts", "stake_sol", "liq", "impact")},
                                     **({"gefahr": pos["gefahr"]} if "gefahr" in pos else {}),
                                     **{k: pos[k] for k in ("wal", "wal_5", "wal_raus", "last_seen")
                                        if pos.get(k) is not None},
                                     "close_ts": now, "peak_r": round(pos.get("peak_r", 0.0), 4), "pol": res}) + "\n")
        del self.state["open"][pid]

    def delayed(self, now: float) -> None:
        keep = []
        for d in self.state["delayed"]:
            if d["due"] > now:
                keep.append(d)
                continue
            q = self.jup.quote(d["mint"], SOL, d["qty"])
            d["sol_10s"] = int(q["outAmount"]) / 1e9 if q else 0.0
            self.delay_f.write(json.dumps(d) + "\n")
        self.state["delayed"] = keep
        self.delay_f.flush()
        # Einstiegs-Verzögerungstest: wie viele Coins hätte derselbe Einsatz 10 s später gebracht?
        keep_b = []
        for d in self.state.get("delayed_buy", []):
            if d["due"] > now:
                keep_b.append(d)
                continue
            q = self.jup.quote(SOL, d["mint"], d["lamports"])
            if q:
                d["tokens_10s"] = int(q["outAmount"])
                self.delay_buy_f.write(json.dumps(d) + "\n")
        self.state["delayed_buy"] = keep_b
        self.state["buy_delay_seen"] = {m: t for m, t in self.state.get("buy_delay_seen", {}).items()
                                        if now - t <= BUY_DELAY_DEDUP_S}
        self.delay_buy_f.flush()

    # -------------------------------------------------- Schleife
    def run(self) -> None:
        end = time.time() + self.a.minuten * 60
        last_sol = 0.0
        n_loop = 0
        while time.time() < end:
            now = time.time()
            if now - last_sol > 600 or not self.sol_usd:
                p = self.jup.prices([SOL]).get(SOL)
                if p:
                    self.sol_usd = p["usd"]
                last_sol = now
            for c in self.candidates(now):
                self.enter(c, time.time())
            self.step(time.time())
            self.delayed(time.time())
            n_loop += 1
            if n_loop % 12 == 0:
                self.save()
                print(f"{time.strftime('%d.%m. %H:%M:%S', time.gmtime())} UTC: offen {len(self.state['open'])}, "
                      f"Jupiter-Abrufe {self.jup.calls}, Fehler {self.jup.errors}"
                      + (f", Wal-Abfragen fehlgeschlagen {self.wal_fehler}" if self.wal_fehler else ""), flush=True)
            rest = self.a.takt - (time.time() - now)
            if rest > 0:
                time.sleep(rest)
        self.save()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--kol", required=True)
    ap.add_argument("--papiertest", required=True)
    ap.add_argument("--vorauswahl")
    ap.add_argument("--minuten", type=float, default=115)
    ap.add_argument("--takt", type=float, default=5)
    ap.add_argument("--alle", action="store_true", help="zusätzlich jeden erkannten Wallet-Kauf handeln (Vergleich)")
    ap.add_argument("--schnell", help="Ordner der schnellen Fomo-Beobachtung (Quelle fomo-schnell)")
    a = ap.parse_args()
    os.makedirs(a.folder, exist_ok=True)
    Trader(a).run()


if __name__ == "__main__":
    main()
