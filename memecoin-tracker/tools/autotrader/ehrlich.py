#!/usr/bin/env python3
"""Ehrliche Gesamtauswertung des Papier-Auto-Traders (Überprüfung 15.12.2026, Nachtrag in VORAB_PHASE11.md).

Fasst in einem Werkzeug zusammen, was vorher auf mehrere Einzel-Skripte verteilt war:

* Honeypot-Korrektur: Ist das Token-Konto der kopierten Wallet für den Coin eingefroren, zählt der Trade −100 %
  (Nachtrag 15.12. 07:55 UTC). Abgefragt werden nur Coins, deren Adresse nicht auf "pump" oder "bonk" endet. Coins
  dieser Startplattformen haben keine Freeze-Authority. In den bisherigen Prüfungen war keines von 393 solchen
  Wallet/Coin-Paaren eingefroren, bei den übrigen 32 von 320. Ergebnisse bleiben in einer Cache-Datei, damit jede
  Abfrage nur einmal läuft. Trades ohne kopierte Wallet (bot, migriert) werden nicht korrigiert.
* Kosten: Die Papier-Rechnung enthält Pool-Gebühren, Preis-Auswirkung und 0,0001 SOL Netzwerkgebühr. Zusätzlich wird
  gezeigt, was beim Handeln über die Fomo-App mit 15 € je Trade dazukäme: je Kauf und Verkauf 2 % auf der
  günstigsten Route (5–47,5 USDC), auf anderen Routen bis zu 0,95 USDC Mindestgebühr (≈ 5,6 % bei 15 €).
* Vorab festgelegte Zusatzvarianten, jede ab ihrem eigenen Startzeitpunkt (Nachträge in VORAB_PHASE11.md).
* Bedingungen aus Teil C: ≥ 50 Trades, Ø nach Korrektur > 0, untere 95-%-Spanne > −3 %, ohne besten Trade ≥ 0.
* Kontoverlauf wie im Plan des Nutzers: 100 € Budget, 15 € je Trade, höchstens 4 Positionen gleichzeitig.

  python3 ehrlich.py ORDNER [--kol KOL/data] [--ab TS] [--honeypot] [--cache DATEI]

Ohne --honeypot werden nur bereits zwischengespeicherte Prüfungen verwendet (keine neuen RPC-Abfragen).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import time
import urllib.request
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

STAKE_EUR = 15.0
MAIN, MAIN_MIGRATED = "nachziehen", "fest50"
NOT_IN_ALL = {"fomo-roh", "migriert", "fomo-schnell", "fomo-sicher", "fomo-sicher-lp"}
LAUNCHPAD_SUFFIX = ("pump", "bonk")
FOMO_FEE_CHEAP = 0.04            # 2 × 2 % (Kauf + Verkauf) auf der günstigsten Fomo-Route bei 15 €
FOMO_FEE_MIN = 0.11              # 2 × 0,95 USDC bei ≈ 17 USDC Einsatz
RPC = "https://api.mainnet-beta.solana.com"

# Vorab festgelegte Zusatzvarianten: Name, Startzeit (UTC-Sekunden), Zeitfeld, Auswahl, Ausstiegsregel, je Coin einmal
VARIANTS: List[Tuple[str, float, str, Callable[[Dict[str, Any], Dict[str, Any]], bool], str, bool]] = [
    ("alle-kol ohne kolscan (12.12. 04:10)", 1797048600, "entry_ts",
     lambda t, w: t["src"] == "alle-kol" and (w.get(t.get("wallet")) or {}).get("group") != "kolscan", MAIN, True),
    ("alle ab 5k (12.12. 16:00)", 1797091200, "entry_ts",
     lambda t, w: t["src"] not in NOT_IN_ALL and (t.get("liq") or 0) >= 5000, MAIN, True),
    ("konsens3 ab 5k (12.12. 16:00)", 1797091200, "entry_ts",
     lambda t, w: t["src"] == "konsens3" and (t.get("liq") or 0) >= 5000, MAIN, False),
    ("fomo-sicher (14.12. 14:50)", 1797259800, "entry_ts", lambda t, w: t["src"] == "fomo-sicher", MAIN, True),
    ("fomo-sicher-lp (14.12. 14:50)", 1797259800, "entry_ts", lambda t, w: t["src"] == "fomo-sicher-lp", MAIN, True),
    ("migriert unter 20k (15.12. 11:00)", 1797332400, "signal_ts",
     lambda t, w: t["src"] == "migriert" and (t.get("liq") or 0) < 20000, MAIN_MIGRATED, False),
    # Nachtrag 16.12. 04:50 UTC: Name kam schon bei einem früheren Migriert-Coin vor („Namens-Welle“), Feld _kopie
    # setzt main() mit name_copies()
    ("migriert Namens-Welle (16.12. 06:00)", 1797400800, "signal_ts",
     lambda t, w: t["src"] == "migriert" and t.get("_kopie", False), MAIN_MIGRATED, False),
    # Nachtrag 16.12. 08:24 UTC: Coin hatte beim Einstieg ein verlinktes X-Konto (letzte Scanner-Beobachtung
    # höchstens 60 min vorher), Feld _xlink setzt main() mit x_link_ids(), nur mit --papiertest
    ("alle mit X-Link beim Einstieg (16.12. 09:00)", 1797411600, "entry_ts",
     lambda t, w: t["src"] not in NOT_IN_ALL and t.get("_xlink") is True, MAIN, True),
    # Nachtrag 16.12. 17:42 UTC (Nutzerwunsch +200 %/+300 %): Leiter-Ausstieg, gleiche Einstiege, nur Positionen,
    # die die neuen Regeln mitführen (Auto-Trader-Abschnitte ab 16.12. 19:00 UTC)
    ("alle Leiter +200 % (16.12. 19:00)", 1797447600, "entry_ts",
     lambda t, w: t["src"] not in NOT_IN_ALL and "leiter200" in t["pol"], "leiter200", True),
    ("alle Leiter +300 % (16.12. 19:00)", 1797447600, "entry_ts",
     lambda t, w: t["src"] not in NOT_IN_ALL and "leiter300" in t["pol"], "leiter300", True),
    ("migriert Leiter +200 % (16.12. 19:00)", 1797447600, "signal_ts",
     lambda t, w: t["src"] == "migriert" and "leiter200" in t["pol"], "leiter200", False),
    ("migriert Leiter +300 % (16.12. 19:00)", 1797447600, "signal_ts",
     lambda t, w: t["src"] == "migriert" and "leiter300" in t["pol"], "leiter300", False),
]
LADDER_START = 1797447600
XLINK_START = 1797411600
XLINK_MAX_AGE_S = 3600


def x_link_ids(trades: List[Dict[str, Any]], obs_path: str, start: float = XLINK_START) -> Dict[str, Optional[bool]]:
    """Für Trades ab start: hatte der Coin bei der letzten Scanner-Beobachtung vor dem Einstieg (höchstens 60 min
    alt) einen X-/Twitter-Link in market.socials? None = in dem Zeitraum nicht beobachtet."""
    want = [t for t in trades if t["entry_ts"] >= start]
    mints = {t["mint"] for t in want}
    obs: Dict[str, List[Tuple[float, bool]]] = {}
    if mints and os.path.exists(obs_path):
        with open(obs_path, "rb") as fh:
            for raw in fh:
                i = raw.find(b'"key":"')
                if i < 0:
                    continue
                j = raw.find(b'"', i + 7)
                mint = raw[i + 7:j].decode(errors="replace").split(":", 1)[-1]
                if mint not in mints:
                    continue
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                ts = d.get("ts") or 0
                if ts < start - XLINK_MAX_AGE_S:
                    continue
                types = {(s.get("type") or "").lower() for s in (d.get("market") or {}).get("socials") or []}
                obs.setdefault(mint, []).append((ts, bool(types & {"twitter", "x"})))
    out: Dict[str, Optional[bool]] = {}
    for t in want:
        prev = [o for o in obs.get(t["mint"], []) if t["entry_ts"] - XLINK_MAX_AGE_S <= o[0] <= t["entry_ts"]]
        out[t["id"]] = max(prev)[1] if prev else None
    return out


def name_copies(trades: Iterable[Dict[str, Any]]) -> set:
    """Migriert-Trades, deren Coin-Name (ohne Groß/klein, Leerzeichen am Rand) vorher schon ein anderer
    Migriert-Coin hatte. Die Vorgeschichte sind alle Migriert-Trades in trades.jsonl, auch vor dem Start."""
    first: Dict[str, str] = {}
    out = set()
    for t in sorted((t for t in trades if t.get("src") == "migriert"), key=lambda t: t["entry_ts"]):
        n = (t.get("name") or "").strip().lower()
        if not n:
            continue
        if n in first and first[n] != t["mint"]:
            out.add(t["id"])
        else:
            first.setdefault(n, t["mint"])
    return out


def needs_check(t: Dict[str, Any]) -> bool:
    """Nur Trades mit kopierter Wallet und Coins außerhalb der bekannten Startplattformen können eingefroren sein."""
    return bool(t.get("wallet")) and not t["mint"].endswith(LAUNCHPAD_SUFFIX)


class FrozenCache:
    """Ist das Token-Konto `wallet` für `mint` eingefroren? Antworten bleiben in einer JSON-Datei ("wallet|mint")."""

    def __init__(self, path: str, online: bool) -> None:
        self.path, self.online = path, online
        try:
            with open(path, encoding="utf-8") as fh:
                self.data: Dict[str, bool] = json.load(fh)
        except (OSError, ValueError):
            self.data = {}
        self.new = 0

    def __call__(self, wallet: str, mint: str) -> Optional[bool]:
        key = f"{wallet}|{mint}"
        if key in self.data or not self.online:
            return self.data.get(key)
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "getTokenAccountsByOwner",
                           "params": [wallet, {"mint": mint}, {"encoding": "jsonParsed"}]}).encode()
        for k in range(5):
            try:
                req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    d = json.load(r)
                if "result" in d:
                    vals = (d["result"] or {}).get("value") or []
                    self.data[key] = any(v["account"]["data"]["parsed"]["info"].get("state") == "frozen" for v in vals)
                    self.new += 1
                    if self.new % 50 == 0:
                        self.save()
                    time.sleep(0.4)
                    return self.data[key]
            except Exception:  # noqa: BLE001
                pass
            time.sleep(3 * (k + 1))
        return None

    def save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh)
        os.replace(tmp, self.path)


def ci(xs: List[float], n: int = 3000) -> Tuple[Optional[float], Optional[float]]:
    if len(xs) < 3:
        return None, None
    r = random.Random(7)
    ms = sorted(statistics.mean(r.choices(xs, k=len(xs))) for _ in range(n))
    return ms[int(.025 * n)], ms[int(.975 * n) - 1]


def dedupe(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Jeder Coin einmal je 2 h (erster Einstieg zählt)."""
    seen: Dict[str, float] = {}
    out = []
    for t in sorted(rows, key=lambda t: t["entry_ts"]):
        if t["mint"] in seen and t["entry_ts"] - seen[t["mint"]] < 7200:
            continue
        seen[t["mint"]] = t["entry_ts"]
        out.append(t)
    return out


def corrected(t: Dict[str, Any], pol: str, frozen: Callable[[str, str], Optional[bool]]) -> Tuple[float, Optional[bool]]:
    """(Ergebnis nach Honeypot-Korrektur, eingefroren?) – None = nicht geprüft/prüfbar."""
    ret = t["pol"][pol]["ret"]
    if not needs_check(t):
        return ret, False
    f = frozen(t["wallet"], t["mint"])
    return (-1.0 if f else ret), f


def budget_sim(rows: List[Dict[str, Any]], rets: Dict[str, float], budget: float = 100.0, stake: float = STAKE_EUR,
               max_open: int = 4) -> float:
    """Kontostand am Ende: Budget, fester Einsatz, höchstens max_open Positionen; Geld kommt beim Schließen zurück."""
    cash, open_ = budget, []
    for t in sorted(rows, key=lambda t: t["entry_ts"]):
        for o in [o for o in open_ if o[0] <= t["entry_ts"]]:
            cash += stake * (1 + o[1])
            open_.remove(o)
        if len(open_) >= max_open or cash < stake:
            continue
        cash -= stake
        open_.append((t.get("close_ts") or t["entry_ts"], rets[t["id"]]))
    return cash + sum(stake * (1 + o[1]) for o in open_)


def line(name: str, rows: List[Dict[str, Any]], pol: str, frozen: Callable[[str, str], Optional[bool]],
         conditions: bool) -> str:
    rows = [t for t in rows if (t.get("pol") or {}).get(pol, {}).get("ret") is not None]
    if not rows:
        return f"  {name}: noch keine Trades"
    raw = [t["pol"][pol]["ret"] * 100 for t in rows]
    res = [corrected(t, pol, frozen) for t in rows]
    xs = [r[0] * 100 for r in res]
    hp = sum(1 for r in res if r[1])
    unk = sum(1 for r in res if r[1] is None)
    lo, hi = ci(xs)
    best = max(xs)
    rest = list(xs)
    rest.remove(best)
    acct = budget_sim(rows, {t["id"]: x / 100 for t, x in zip(rows, xs)})
    if not any(t.get("wallet") for t in rows):
        hp_txt = "– (keine kopierte Wallet)"
    else:
        hp_txt = f"{hp}{f' (ungeprüft {unk})' if unk else ''}"
    s = (f"  {name}: {len(xs)} Tr. | Papier Ø {statistics.mean(raw):+.1f} % = {sum(raw) * STAKE_EUR / 100:+.0f} € | "
         f"Honeypots {hp_txt} | korrigiert Ø {statistics.mean(xs):+.1f} %"
         f"{f' ({lo:+.0f}..{hi:+.0f})' if lo is not None else ''} = {sum(xs) * STAKE_EUR / 100:+.0f} € | "
         f"mit Fomo-Gebühr {sum(xs) * STAKE_EUR / 100 - len(xs) * STAKE_EUR * FOMO_FEE_CHEAP:+.0f} € | "
         f"100-€-Konto → {acct:.0f} €")
    if conditions:
        ok = [len(xs) >= 50, statistics.mean(xs) > 0, lo is not None and lo > -3, sum(rest) >= 0]
        s += " | Bedingungen " + "".join("✓" if c else "✗" for c in ok)
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--kol", help="Ordner mit wallets.json (für „ohne kolscan“)")
    ap.add_argument("--ab", type=float, default=0, help="nur Einstiege ab diesem Zeitpunkt (Quellen-Tabelle)")
    ap.add_argument("--honeypot", action="store_true", help="fehlende Honeypot-Prüfungen per RPC nachholen")
    ap.add_argument("--cache", help="Cache-Datei (Standard: ORDNER/honeypot_cache.json)")
    ap.add_argument("--papiertest", help="Ordner des Papiertests (beobachtungen.jsonl) für die X-Link-Variante")
    a = ap.parse_args()
    trades = []
    for ln in open(os.path.join(a.folder, "trades.jsonl"), encoding="utf-8"):
        try:
            t = json.loads(ln)
        except ValueError:
            continue
        if t.get("pol"):
            trades.append(t)
    wallets: Dict[str, Any] = {}
    if a.kol:
        with open(os.path.join(a.kol, "wallets.json"), encoding="utf-8") as fh:
            wallets = json.load(fh)
    frozen = FrozenCache(a.cache or os.path.join(a.folder, "honeypot_cache.json"), a.honeypot)
    sel = [t for t in trades if t["entry_ts"] >= a.ab]
    if not sel:
        print("Keine abgeschlossenen Trades im Zeitraum.")
        return
    t0 = min(t["entry_ts"] for t in sel)
    print(f"Ehrliche Auswertung seit {time.strftime('%d.%m. %H:%M', time.gmtime(t0 + 3600))} Uhr (deutsche Zeit), "
          f"{len(sel)} Trades. Hauptregel nachziehen, migriert fest50. Fomo-Gebühr: günstigste Route "
          f"(−{FOMO_FEE_CHEAP * 100:.0f} Prozentpunkte je Trade, mit Mindestgebühr bis −{FOMO_FEE_MIN * 100:.0f}).")
    print("\nQuellen:")
    for src in sorted({t["src"] for t in sel}):
        pol = MAIN_MIGRATED if src == "migriert" else MAIN
        print(line(src, [t for t in sel if t["src"] == src], pol, frozen, False))
    print(line("alle (jeder Coin einmal)", dedupe(t for t in sel if t["src"] not in NOT_IN_ALL), MAIN, frozen, False))
    print("\nVorab festgelegte Zusatzvarianten (jeweils ab ihrem Startzeitpunkt, Bedingungen Teil C: "
          "≥50 Trades, Ø>0, untere Spanne >−3 %, ohne besten ≥0):")
    kopien = name_copies(trades)
    xl = x_link_ids(trades, os.path.join(a.papiertest, "beobachtungen.jsonl")) if a.papiertest else {}
    for t in trades:
        t["_kopie"] = t["id"] in kopien
        t["_xlink"] = xl.get(t["id"])
    for name, start, field, pick, pol, once in VARIANTS:
        rows = [t for t in trades if (t.get(field) or 0) >= start and pick(t, wallets)]
        print(line(name, dedupe(rows) if once else rows, pol, frozen, True))
    # Messungen seit der Überprüfung 15.12.: Coin-Prüfung beim Einstieg für jede Quelle
    checked = [t for t in sel if "gefahr" in t]
    if checked:
        print(f"\nCoin-Prüfung beim Einstieg (seit Einbau, {len(checked)} Trades): ohne Gefahr | mit Gefahr")
        for src in sorted({t["src"] for t in checked}):
            pol = MAIN_MIGRATED if src == "migriert" else MAIN
            ok = [t for t in checked if t["src"] == src and t["gefahr"] is None]
            bad = [t for t in checked if t["src"] == src and t["gefahr"] is not None]
            print(f"  {src}:", summary(ok, pol, frozen), "|", summary(bad, pol, frozen))
    lad = [t for t in trades if t["entry_ts"] >= LADDER_START and "leiter200" in t["pol"]]
    if lad:
        print("\nLeiter-Ausstieg gegen Hauptregel (gleiche Trades, nur Positionen mit den neuen Regeln):")
        for name, rows, main_pol in (("alle (jeder Coin einmal)", dedupe(t for t in lad if t["src"] not in NOT_IN_ALL),
                                      MAIN),
                                     ("migriert", [t for t in lad if t["src"] == "migriert"], MAIN_MIGRATED),
                                     ("fomo-sicher-lp", [t for t in lad if t["src"] == "fomo-sicher-lp"], MAIN)):
            if rows:
                big = sum(1 for t in rows if (t.get("peak_r") or 0) >= 2.0)
                print(f"  {name}: Hauptregel {summary(rows, main_pol, frozen)} | leiter200 "
                      f"{summary(rows, 'leiter200', frozen)} | leiter300 {summary(rows, 'leiter300', frozen)} | "
                      f"Höchststand ≥ +200 %: {big}")
    dpath = os.path.join(a.folder, "delay_buy.jsonl")
    if os.path.exists(dpath):
        xs = []
        for ln in open(dpath, encoding="utf-8"):
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            if d.get("tokens") and d.get("tokens_10s"):
                xs.append(d["tokens"] / d["tokens_10s"] - 1)
        if xs:
            # Ausreißer (Kurs in 10 s mehr als halbiert/verdoppelt, z. B. Pool leergeräumt oder kaputtes Angebot)
            # getrennt zählen, sonst verzerrt ein einziger Fall den Durchschnitt
            core = [x for x in xs if -0.5 < x < 0.5]
            print(f"\nEinstieg 10 s später (Coins für denselben Einsatz, positiv = später teurer, {len(xs)} Coins): "
                  f"Median {statistics.median(xs) * 100:+.2f} %, Ø ohne Ausreißer "
                  f"{statistics.mean(core) * 100 if core else 0:+.2f} %, teurer um >1 %: "
                  f"{sum(x > .01 for x in xs) / len(xs):.0%}, billiger um >1 %: {sum(x < -.01 for x in xs) / len(xs):.0%}, "
                  f"Ausreißer: {len(xs) - len(core)}")
    if frozen.new:
        frozen.save()


def summary(rows: List[Dict[str, Any]], pol: str, frozen: Callable[[str, str], Optional[bool]]) -> str:
    xs = [corrected(t, pol, frozen)[0] * 100 for t in rows if t["pol"].get(pol, {}).get("ret") is not None]
    if not xs:
        return "0 Tr."
    return f"{len(xs)} Tr. Ø {statistics.mean(xs):+.1f} % = {sum(xs) * STAKE_EUR / 100:+.0f} €"


if __name__ == "__main__":
    main()
