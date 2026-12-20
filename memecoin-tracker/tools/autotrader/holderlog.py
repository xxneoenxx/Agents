#!/usr/bin/env python3
"""Großhalter beim Einstieg mitschreiben (Nachtrag 14.12.2026 11:20 UTC in VORAB_PHASE11.md).

Liest dieselben Migriert-Kaufsignale wie der Papier-Auto-Trader (neue Zeilen in PAPIERTEST/beobachtungen.jsonl,
gleiche Auswahl `autotrader.migrated`). Für jeden Coin holt es höchstens einmal in 2 h den Rugcheck-Bericht und schreibt
nach ORDNER/holder.jsonl: mint, sig_ts, ts (Abrufzeit), top1_pct (größter Halter ohne Pool-Konten), top10_pct, holders,
risks; ab 17.12. zusätzlich Angaben zum größten Halter (Konto, Art, Bestand), Top 5, Ersteller-Anteil, Insider, LP-Sperre. Zugeordnet wird beim Auswerten über Coin und Zeit (Abruf höchstens 90 s vom Einstieg entfernt).
Am Handeln des Auto-Traders ändert das nichts.

  python3 holderlog.py ORDNER messen --papiertest PAPIERTEST --minuten 115
  python3 holderlog.py ORDNER auswerten [--ab TS]
"""
import argparse
import json
import os
import statistics
import sys
import time
import urllib.request
from typing import Any, Dict, List, Optional

GRENZE_PCT = 20.0      # vorab festgelegt: größter Einzelhalter (ohne Pool) über 20 % -> Variante kauft nicht
MAX_VERZUG_S = 90      # Abruf mehr als 90 s vom Einstieg entfernt zählt nicht (Stand wäre nicht mehr der beim Kauf)
START_TS = 1797247200  # 14.12.2026 11:20 UTC: ab hier zählt die Variante
# Zusatzvariante „Großhalter 20–90 %“ (Nachtrag 16.12.2026 04:40 UTC): kauft nur, wenn der größte Halter (ohne Pool)
# über 20 % und höchstens 90 % besitzt. Die Obergrenze ist nach Ansicht der Daten gewählt, deshalb zählen nur Trades
# ab dem eigenen Start.
VARIANTE_START_TS = 1797400800  # 16.12.2026 06:00 UTC
VARIANTE_BEREICH = (20.0, 90.0)
STUFEN = ((20.0, "bis 20 %"), (50.0, "20–50 %"), (90.0, "50–90 %"), (float("inf"), "über 90 %"))
# Zusatzvariante „Großhalter allein“ (Nachtrag 17.12.2026 04:46 UTC, Nutzerwunsch: Fokus auf die Großhalter-Regel):
# wie „Großhalter 20–90 %“, aber die übrigen Top-10-Halter (Top 10 ohne den größten) besitzen zusammen höchstens 20 %.
# Gezählt mit fest50 (Hauptregel) und zusätzlich mit nachziehen; nur Trades ab dem eigenen Start.
ALLEIN_START_TS = 1797483600  # 17.12.2026 05:00 UTC
ALLEIN_REST_MAX = 20.0
# Zusatzvariante „Großhalter allein, LP gesperrt“ (Nachtrag 17.12.2026 04:55 UTC): wie „Großhalter allein“, aber ohne den
# Rugcheck-Hinweis „Large Amount of LP Unlocked“ (Liquidität gesperrt oder verbrannt, kann nicht abgezogen werden).
# Gezählt mit fest50 und zusätzlich mit nachziehen; nur Trades ab dem eigenen Start.
ALLEIN_LP_START_TS = 1797483600  # 17.12.2026 05:00 UTC (gleicher Start wie „Großhalter allein“)
LP_OFFEN = "Large Amount of LP Unlocked"
# Wal-Ausstieg (Nachtrag 17.12.2026 04:52 UTC): der Auto-Trader beobachtet ab seinem Abschnitt nach 06:15 UTC den größten
# Halter während Großhalter-Positionen und führt dafür die Regeln fest50+wal und nachziehen+wal (verkaufen alles, sobald
# der größte Halter mindestens 20 % seines Bestands abgegeben hat). Gezählt werden nur Trades mit Wal-Beobachtung, der
# Vergleich mit fest50/nachziehen läuft auf denselben Trades.
WAL_START_TS = 1797488100  # 17.12.2026 06:15 UTC
WAL_REGELN = ("fest50", "fest50+wal", "nachziehen", "nachziehen+wal")
# Zusatzvarianten „Großhalter mit Rug-Sperre, Ausstieg nach LP“ (Nachtrag 18.12.2026 06:19 UTC, Nutzerwunsch: weiter
# Fokus auf die Großhalter-Regel): wie „Großhalter 20–90 %“ bzw. „Großhalter allein“, aber
#  - Rug-Sperre: kein Kauf, wenn die Liquidität nicht nachweislich gesperrt ist (offen oder unbekannt) und beim Einstieg
#    mindestens RUG_LIQ_USD beträgt (Muster: hohe Liquidität, die der Ersteller jederzeit abziehen kann);
#  - Ausstieg nach LP: Liquidität nicht gesperrt (bekannt offen) -> nachziehen, sonst (gesperrt oder unbekannt) -> fest50.
# Nur Trades ab dem eigenen Start.
PLUS_START_TS = 1797577200  # 18.12.2026 07:00 UTC
RUG_LIQ_USD = 20000.0
# Zusatzvariante „Echt-Regel“ (Nachtrag 18.12.2026 19:53 UTC): genau die Regel des vorbereiteten Echt-Tests (Nachtrag
# 18.12. 12:03 UTC) – Großhalter 20–90 % mit Rug-Sperre, Ausstieg fest50 – damit sie auf Papier mitgezählt wird.
# Zur Information dieselbe Auswahl mit Wal-Ausstieg (fest50+wal). Nur Trades ab dem eigenen Start.
ECHT_START_TS = 1797624000  # 18.12.2026 20:00 UTC
# Zusatzvariante „Großhalter 20–90 % ohne Pump.Fun“ (Nachtrag 19.12.2026 07:56 UTC): wie „Großhalter 20–90 %“, aber
# kein Kauf, wenn Rugcheck als Plattform Pump.Fun nennt (launchpad == "Pump.Fun"). Unbekannte Plattform (z. B.
# Ersatzmessung über die Blockchain) zählt mit. Ausstieg fest50, zur Information dieselbe Auswahl mit fest50+wal.
# Nur Trades ab dem eigenen Start.
OHNE_PF_START_TS = 1797670800  # 19.12.2026 09:00 UTC
# Zusatzvariante „Großhalter 20–90 % mit Tages-Bremse“ (Nachtrag 19.12.2026 10:22 UTC, Nutzerwunsch: eine Bremse, damit
# ein schlechter Tag nicht immer weiter abrutscht): wie „Großhalter 20–90 %“, aber sobald die an diesem Tag (deutsche
# Zeit) bereits geschlossenen Trades der Variante zusammen BREMSE_EUR oder mehr verloren haben, keine neuen Käufe bis
# Mitternacht. Offene Positionen laufen normal zu Ende. Ausstieg fest50, zur Information dieselbe Regel mit fest50+wal.
BREMSE_START_TS = 1797678000  # 19.12.2026 11:00 UTC
BREMSE_EUR = 45.0             # drei Einsätze zu 15 €
# Zusatzvarianten nach dem Alarm am Abend des 19.12. (Nachtrag 19.12.2026 18:32 UTC, Nutzerwunsch):
#  A) „Großhalter 20–90 % ohne Serien-Muster“: kein Kauf bei Pump.Fun-Coins, deren größter Halter 35–45 % hält und
#     deren übrige Top 10 zusammen 28–45 % halten (Muster seit 18.12., am 19.12. 39 Trades, 12 Totalverluste, −144 €).
#  B) „Großhalter 20–90 % mit Warte-Einstieg“: Regel warte60 des Auto-Traders (60 s warten, nur kaufen, wenn der größte
#     Halter bis dahin nicht 20 % oder mehr abgegeben hat; Einstieg zum Preis nach dem Warten, Ausstieg wie fest50).
# Ausstieg fest50 (bei A zur Information auch fest50+wal). Nur Trades ab dem eigenen Start.
SERIE_START_TS = 1797706800   # 19.12.2026 19:00 UTC
WARTE_START_TS = 1797706800   # 19.12.2026 19:00 UTC
SERIE_TOP1 = (35.0, 45.0)
SERIE_REST = (28.0, 45.0)
# Zusatzvariante „Großhalter 20–90 % nur werktags tagsüber“ (Nachtrag 20.12.2026 08:15 UTC, Frage des Nutzers, ob der
# Einbruch am Wochenende liegt): wie „Großhalter 20–90 %“, aber nur Käufe Montag bis Freitag zwischen 8 und 20 Uhr
# deutscher Zeit (UTC+1). Ausstieg fest50, zur Information dieselbe Auswahl mit fest50+wal und die übrigen
# Großhalter-Trades im selben Zeitraum (nachts). Nur Trades ab dem eigenen Start (Montag 21.12. 8 Uhr).
WERKTAG_START_TS = 1797836400  # 21.12.2026 07:00 UTC = 8 Uhr deutscher Zeit
WERKTAG_STUNDEN = (8, 20)
API = "https://api.rugcheck.xyz/v1/tokens/{}/report"
# Leere Rugcheck-Berichte (Ergänzung 17.12.2026 12:45 UTC): Seit dem 17.12. ~10 UTC liefert Rugcheck für neue Coins oft
# erst nach Minuten Halter und Pool. Ein leerer Bericht wird bis zu zweimal neu abgefragt (nach 20 und 45 s, also noch
# innerhalb von MAX_VERZUG_S); bleibt er leer, zählt die Messung als nicht gemessen. getTokenLargestAccounts ist auf dem
# öffentlichen Knoten gesperrt, getProgramAccounts aber nicht – darauf beruht die Ersatzmessung unten.
WIEDERHOLEN_S = (20, 45)
# Ersatzmessung über die Blockchain (Ergänzung 17.12.2026 14:33 UTC): getProgramAccounts mit Filter auf den Coin liefert
# alle Token-Konten (Eigentümer und Bestand). Konten, deren Eigentümer einem Pool-/Kurvenprogramm gehört, zählen wie bei
# Rugcheck nicht. Wird nur genutzt, wenn der Rugcheck-Bericht leer ist; die Zeile bekommt "quelle": "rpc".
RPC_URL = "https://api.mainnet-beta.solana.com"
TOKEN_PROGRAMME = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA": 165,      # SPL Token (feste Kontogröße)
                   "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb": None}     # Token-2022 (Größe je nach Erweiterung)
POOL_PROGRAMME = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA",   # PumpSwap
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",   # pump.fun Bonding-Curve
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8",  # Raydium AMM v4
    "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",  # Raydium CPMM
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK",  # Raydium CLMM
    "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",   # Raydium LaunchLab
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo",   # Meteora DLMM
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG",   # Meteora DAMM v2
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",  # Meteora DAMM v1
    "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",   # Meteora DBC
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",   # Orca Whirlpool
}
POOL_AUTORITAETEN = {"5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1"}   # Raydium-AMM-v4-Autorität
SYSTEM_PROGRAMM = "11111111111111111111111111111111"
# LP-Sperre über die Blockchain (Ergänzung 17.12.2026 20:21 UTC): Im PumpSwap-Pool-Konto steht die LP-Mint ab Byte 107.
# Sind keine LP-Tokens mehr im Umlauf (verbrannt, wie bei echten Pump.Fun-Migrationen), kann niemand die Liquidität
# abziehen → „gesperrt“. Gibt es LP-Tokens, gilt die Liquidität als nicht gesperrt (wie der Rugcheck-Hinweis
# „Large Amount of LP Unlocked“). Gegenprobe 17.12.: 6 von 6 gesperrten Pools stimmen mit Rugcheck überein.
PUMPSWAP = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
LP_MINT_OFFSET = 107
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def holder_stats(rep: Dict[str, Any]) -> Dict[str, Any]:
    """Größter Halter und Top 10 ohne die Konten der Pools (Pool-Adresse ist Eigentümer des Token-Kontos)."""
    pools = set()
    for m in rep.get("markets") or []:
        pools.add(m.get("pubkey"))
        for side in ("liquidityAAccount", "liquidityBAccount"):
            owner = (m.get(side) or {}).get("owner")
            if owner:
                pools.add(owner)
    pools.discard(None)
    hs = [h for h in rep.get("topHolders") or [] if h.get("owner") not in pools and h.get("address") not in pools]
    pcts = sorted((float(h.get("pct") or 0) for h in hs), reverse=True)
    out = {"top1_pct": round(pcts[0], 2) if pcts else 0.0, "top10_pct": round(sum(pcts[:10]), 2),
           "holders": rep.get("totalHolders"), "risks": [r.get("name") for r in rep.get("risks") or []][:8]}
    out.update(zusatz(rep, hs, pcts))
    return out


def zusatz(rep: Dict[str, Any], hs: List[Dict[str, Any]], pcts: List[float]) -> Dict[str, Any]:
    """Zusätzliche Angaben ab 17.12.2026 (nur Messung, ändert keine Regel): wer der größte Halter ist (Konto, Eigentümer,
    Art laut Rugcheck: CREATOR, LOCKER, AMM oder unbekannt), sein Bestand, Top 5, Anteil des Erstellers, erkannte Insider,
    gesperrte LP, Startplattform."""
    out: Dict[str, Any] = {"top5": [round(p, 2) for p in pcts[:5]]}
    known = rep.get("knownAccounts") or {}
    creator = rep.get("creator")
    top = max(hs, key=lambda h: float(h.get("pct") or 0)) if hs else None
    if top:
        art = (known.get(top.get("owner")) or known.get(top.get("address")) or {}).get("type")
        if not art and creator and top.get("owner") == creator:
            art = "CREATOR"
        out.update({"top1_addr": top.get("address"), "top1_owner": top.get("owner"), "top1_art": art,
                    "top1_insider": bool(top.get("insider")), "top1_amount": top.get("amount")})
    token = rep.get("token") or {}
    try:
        supply = float(token.get("supply") or 0)
        out["creator_pct"] = round(100 * float(rep.get("creatorBalance") or 0) / supply, 2) if supply else None
    except (TypeError, ValueError):
        out["creator_pct"] = None
    lps = [((m.get("lp") or {}).get("lpLockedPct")) for m in rep.get("markets") or []]
    lps = [x for x in lps if x is not None]
    out["lp_locked_pct"] = round(min(lps), 1) if lps else None
    out["insider"] = rep.get("graphInsidersDetected")
    out["launchpad"] = (rep.get("launchpad") or {}).get("name")
    out["score"] = rep.get("score_normalised")
    return out


def bericht_leer(rep: Optional[Dict[str, Any]]) -> bool:
    """Rugcheck-Bericht ohne Halter (Störung seit 17.12. ~10 UTC): nicht verwendbar."""
    return not rep or not rep.get("topHolders") or not rep.get("totalHolders")


def gemessen(h: Optional[Dict[str, Any]]) -> bool:
    """Messung verwendbar: kein Fehler und kein leerer Rugcheck-Bericht (holders == 0)."""
    return bool(h) and not h.get("fehler") and h.get("holders") != 0


def b58(raw: bytes) -> str:
    n = int.from_bytes(raw, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    return "1" * (len(raw) - len(raw.lstrip(b"\0"))) + out


def rpc(method: str, params: List[Any], timeout: float = 30) -> Any:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC_URL, data=body, headers={"Content-Type": "application/json",
                                                              "User-Agent": "memetracker-papier/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    if "result" not in d:
        raise RuntimeError(f"RPC {method}: {str(d.get('error'))[:120]}")
    return d["result"]


def rpc_stats(mint: str) -> Dict[str, Any]:
    """Größter Halter, Top 10 und Halterzahl aus allen Token-Konten des Coins (ohne Pool-Konten), über die Blockchain."""
    import base64
    info = rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])["value"]
    prog = (info or {}).get("owner")
    if prog not in TOKEN_PROGRAMME:
        raise RuntimeError(f"unbekanntes Token-Programm {prog}")
    supply = float(info["data"]["parsed"]["info"]["supply"])
    filters: List[Dict[str, Any]] = [{"memcmp": {"offset": 0, "bytes": mint}}]
    if TOKEN_PROGRAMME[prog]:
        filters.append({"dataSize": TOKEN_PROGRAMME[prog]})
    accs = rpc("getProgramAccounts", [prog, {"encoding": "base64", "dataSlice": {"offset": 32, "length": 40},
                                             "filters": filters}], timeout=45)
    konten = []
    for a in accs:
        raw = base64.b64decode(a["account"]["data"][0])
        menge = int.from_bytes(raw[32:40], "little")
        if menge > 0:
            konten.append({"address": a["pubkey"], "owner": b58(raw[:32]), "amount": menge})
    konten.sort(key=lambda k: -k["amount"])
    oben = konten[:25]
    uniq = sorted({k["owner"] for k in oben})
    progs: Dict[str, Optional[str]] = {}
    if uniq:
        vals = rpc("getMultipleAccounts", [uniq, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0}}])
        progs = {e: (v or {}).get("owner") for e, v in zip(uniq, vals["value"])}
    hs = [k for k in oben if k["owner"] not in POOL_AUTORITAETEN and progs.get(k["owner"]) not in POOL_PROGRAMME]
    lp_gesperrt = None
    for pool in [e for e in uniq if progs.get(e) == PUMPSWAP]:
        try:
            acc = rpc("getAccountInfo", [pool, {"encoding": "base64"}])["value"]
            lp_mint = b58(base64.b64decode(acc["data"][0])[LP_MINT_OFFSET:LP_MINT_OFFSET + 32])
            frei = int(rpc("getTokenSupply", [lp_mint])["value"]["amount"]) > 0
        except Exception:  # noqa: BLE001 – dann bleibt die LP-Sperre unbekannt
            lp_gesperrt = None
            break
        lp_gesperrt = (lp_gesperrt is not False) and not frei     # ein Pool mit LP-Tokens genügt für „nicht gesperrt“
    pcts = [100 * k["amount"] / supply if supply else 0.0 for k in hs]
    out: Dict[str, Any] = {"top1_pct": round(pcts[0], 2) if pcts else 0.0, "top10_pct": round(sum(pcts[:10]), 2),
                           "holders": len(konten), "risks": None, "top5": [round(x, 2) for x in pcts[:5]],
                           "quelle": "rpc", "lp_gesperrt_rpc": lp_gesperrt,
                           "lp_locked_pct": None if lp_gesperrt is None else (100.0 if lp_gesperrt else 0.0)}
    if hs:
        top = hs[0]
        art = None if progs.get(top["owner"]) in (None, SYSTEM_PROGRAMM) else "PROGRAMM"
        out.update({"top1_addr": top["address"], "top1_owner": top["owner"], "top1_art": art,
                    "top1_insider": None, "top1_amount": top["amount"]})
    return out


def fetch(mint: str) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(API.format(mint), headers={"User-Agent": "memetracker-papier/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except Exception as exc:  # Netz, Rate-Limit, unbekannter Token
        print(f"rugcheck {mint[:8]}: {exc}", file=sys.stderr)
        return None


def messung(out_f: str, mint: str, sig_ts: Any, wartend: Dict[str, Dict[str, Any]], start: float) -> bool:
    """Bericht holen und schreiben; leerer Bericht: später erneut (WIEDERHOLEN_S ab start), zuletzt als leer
    schreiben. Gibt True zurück, wenn eine Zeile geschrieben wurde."""
    rep = fetch(mint)
    versuch = wartend.get(mint, {}).get("versuch", 0)
    if bericht_leer(rep):
        try:
            stats = rpc_stats(mint)
        except Exception as exc:  # noqa: BLE001 – Netz/Rate-Limit: dann wie bisher Rugcheck später erneut
            print(f"rpc {mint[:8]}: {exc}", file=sys.stderr)
            stats = None
        if stats is not None:
            wartend.pop(mint, None)
            rec = {"mint": mint, "sig_ts": sig_ts, "ts": round(time.time(), 1), **stats}
            with open(out_f, "a") as f:
                f.write(json.dumps(rec) + "\n")
            return True
    if rep is not None and bericht_leer(rep) and versuch < len(WIEDERHOLEN_S):
        wartend[mint] = {"faellig": start + WIEDERHOLEN_S[versuch], "versuch": versuch + 1, "sig_ts": sig_ts,
                         "start": start}
        return False
    wartend.pop(mint, None)
    rec = {"mint": mint, "sig_ts": sig_ts, "ts": round(time.time(), 1)}
    if rep is None:
        rec["fehler"] = True
    else:
        rec.update(holder_stats(rep))
        if bericht_leer(rep):
            rec["leer"] = True
        if versuch:
            rec["versuch"] = versuch
    with open(out_f, "a") as f:
        f.write(json.dumps(rec) + "\n")
    return True


def messen(folder: str, papiertest: str, minuten: float) -> None:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from autotrader import migrated  # gleiche Auswahl wie der Auto-Trader
    out_f = os.path.join(folder, "holder.jsonl")
    obs_f = os.path.join(papiertest, "beobachtungen.jsonl")
    last: Dict[str, float] = {}
    if os.path.exists(out_f):
        for line in open(out_f):
            try:
                rec = json.loads(line)
                last[rec["mint"]] = max(last.get(rec["mint"], 0), rec["ts"])
            except (ValueError, KeyError):
                pass
    off = os.path.getsize(obs_f) if os.path.exists(obs_f) else 0
    wartend: Dict[str, Dict[str, Any]] = {}     # Coins mit leerem Bericht, die noch einmal abgefragt werden
    end = time.time() + minuten * 60
    n = 0
    while time.time() < end:
        rows = []
        if os.path.exists(obs_f) and os.path.getsize(obs_f) > off:
            with open(obs_f, "rb") as f:
                f.seek(off)
                data = f.read()
            cut = data.rfind(b"\n") + 1
            off += cut
            for line in data[:cut].splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
        for r in rows:
            now = time.time()
            if not migrated(r, now):
                continue
            mint = r["key"].split(":", 1)[1]
            if now - last.get(mint, 0) < 7200:
                continue
            last[mint] = now
            if messung(out_f, mint, r.get("ts"), wartend, now):
                n += 1
        for mint in [m for m, w in wartend.items() if time.time() >= w["faellig"]]:
            if messung(out_f, mint, wartend[mint]["sig_ts"], wartend, wartend[mint]["start"]):
                n += 1
        time.sleep(3)
    print(f"{time.strftime('%d.%m. %H:%M:%S', time.gmtime())} UTC: {n} Migriert-Signale gemessen")


def verdaechtig(r: Dict[str, Any]) -> bool:
    ex = r["pol"]["fest50"].get("exits") or []
    return len(ex) == 1 and ex[0][3] / r["stake_sol"] - 1 - ex[0][1] > 0.5


def zuordnen_trades(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], ab: float):
    """Migriert-Trades (fest50 vorhanden, bereinigt, jeder Coin einmal je 2 h) mit ihrer Messung (None = nicht gemessen)."""
    rows = sorted((r for r in trades if r.get("src") == "migriert" and r["entry_ts"] >= ab
                   and (r.get("pol") or {}).get("fest50", {}).get("ret") is not None), key=lambda r: r["entry_ts"])
    seen: Dict[str, float] = {}
    for r in rows:
        if r["mint"] in seen and r["entry_ts"] - seen[r["mint"]] < 7200:
            continue
        seen[r["mint"]] = r["entry_ts"]
        if verdaechtig(r):
            continue
        hs = [h for h in holder.get(r["mint"], []) if abs(h["ts"] - r["entry_ts"]) <= MAX_VERZUG_S]
        h = min(hs, key=lambda h: abs(h["ts"] - r["entry_ts"])) if hs else None
        yield r, (h if gemessen(h) else None)


def zuordnen(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], ab: float):
    """Migriert-Trades (fest50, bereinigt, jeder Coin einmal je 2 h) mit ihrer Messung (None = nicht gemessen)."""
    for r, h in zuordnen_trades(trades, holder, ab):
        yield r["pol"]["fest50"]["ret"], h


def gruppen(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], ab: float) -> Dict[str, List[float]]:
    """Migriert-Trades (fest50, bereinigt, jeder Coin einmal je 2 h) nach Großhalter-Messung aufteilen."""
    g: Dict[str, List[float]] = {"ohne Großhalter": [], "mit Großhalter": [], "nicht gemessen": []}
    for ret, h in zuordnen(trades, holder, ab):
        if h is None:
            g["nicht gemessen"].append(ret)
        elif h["top1_pct"] > GRENZE_PCT:
            g["mit Großhalter"].append(ret)
        else:
            g["ohne Großhalter"].append(ret)
    return g


def stufen(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], ab: float) -> Dict[str, List[float]]:
    """Gemessene Migriert-Trades nach Anteil des größten Halters in Stufen (nur zur Information)."""
    s: Dict[str, List[float]] = {name: [] for _, name in STUFEN}
    for ret, h in zuordnen(trades, holder, ab):
        if h is not None:
            s[next(name for grenze, name in STUFEN if h["top1_pct"] <= grenze)].append(ret)
    return s


def variante(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]]) -> List[float]:
    """Zusatzvariante „Großhalter 20–90 %“ ab ihrem eigenen Start."""
    lo, hi = VARIANTE_BEREICH
    return [ret for ret, h in zuordnen(trades, holder, VARIANTE_START_TS)
            if h is not None and lo < h["top1_pct"] <= hi]


def ist_allein(h: Optional[Dict[str, Any]]) -> bool:
    """Großhalter 20–90 % und die übrigen Top-10-Halter zusammen höchstens ALLEIN_REST_MAX %."""
    lo, hi = VARIANTE_BEREICH
    return (h is not None and lo < h["top1_pct"] <= hi and h.get("top10_pct") is not None
            and h["top10_pct"] - h["top1_pct"] <= ALLEIN_REST_MAX)


def allein(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], pol: str = "fest50") -> List[float]:
    """Zusatzvariante „Großhalter allein“ ab ihrem eigenen Start, mit Ausstiegsregel pol."""
    return [r["pol"][pol]["ret"] for r, h in zuordnen_trades(trades, holder, ALLEIN_START_TS)
            if ist_allein(h) and (r["pol"].get(pol) or {}).get("ret") is not None]


def lp_gesperrt(h: Dict[str, Any]) -> Optional[bool]:
    """LP gesperrt? Rugcheck-Risikoliste, sonst die Blockchain-Messung; None = unbekannt (zählt nicht)."""
    if h.get("risks") is not None:
        return LP_OFFEN not in h["risks"]
    return h.get("lp_gesperrt_rpc")


def allein_lp(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], pol: str = "fest50") -> List[float]:
    """Zusatzvariante „Großhalter allein, LP gesperrt“ ab ihrem eigenen Start, mit Ausstiegsregel pol."""
    return [r["pol"][pol]["ret"] for r, h in zuordnen_trades(trades, holder, ALLEIN_LP_START_TS)
            if ist_allein(h) and lp_gesperrt(h) is True and (r["pol"].get(pol) or {}).get("ret") is not None]


def rug_muster(r: Dict[str, Any], h: Dict[str, Any]) -> bool:
    """Liquidität nicht nachweislich gesperrt und beim Einstieg mindestens RUG_LIQ_USD."""
    return lp_gesperrt(h) is not True and (r.get("liq") or 0) >= RUG_LIQ_USD


def ausstieg_nach_lp(h: Dict[str, Any]) -> str:
    """Bekannt offene Liquidität -> nachziehen, gesperrt oder unbekannt -> fest50."""
    return "nachziehen" if lp_gesperrt(h) is False else "fest50"


def plus(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], nur_allein: bool = False) -> List[float]:
    """Zusatzvariante „Großhalter (allein) mit Rug-Sperre, Ausstieg nach LP“ ab ihrem eigenen Start."""
    lo, hi = VARIANTE_BEREICH
    out: List[float] = []
    for r, h in zuordnen_trades(trades, holder, PLUS_START_TS):
        if h is None or not lo < h["top1_pct"] <= hi or (nur_allein and not ist_allein(h)) or rug_muster(r, h):
            continue
        ret = (r["pol"].get(ausstieg_nach_lp(h)) or {}).get("ret")
        if ret is not None:
            out.append(ret)
    return out


def echt_regel(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], pol: str = "fest50") -> List[float]:
    """Zusatzvariante „Echt-Regel“: Großhalter 20–90 % mit Rug-Sperre, Ausstieg pol, ab ECHT_START_TS."""
    lo, hi = VARIANTE_BEREICH
    return [r["pol"][pol]["ret"] for r, h in zuordnen_trades(trades, holder, ECHT_START_TS)
            if h is not None and lo < h["top1_pct"] <= hi and not rug_muster(r, h)
            and (r["pol"].get(pol) or {}).get("ret") is not None]


def ist_pumpfun(h: Dict[str, Any]) -> bool:
    return str(h.get("launchpad") or "").strip().lower() == "pump.fun"


def ohne_pumpfun(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], pol: str = "fest50") -> List[float]:
    """Zusatzvariante „Großhalter 20–90 % ohne Pump.Fun“, Ausstieg pol, ab OHNE_PF_START_TS."""
    lo, hi = VARIANTE_BEREICH
    return [r["pol"][pol]["ret"] for r, h in zuordnen_trades(trades, holder, OHNE_PF_START_TS)
            if h is not None and lo < h["top1_pct"] <= hi and not ist_pumpfun(h)
            and (r["pol"].get(pol) or {}).get("ret") is not None]


def _schluss(r: Dict[str, Any], pol: str) -> float:
    """Zeitpunkt, an dem der Trade unter Regel pol geschlossen war (close_ts, sonst Einstieg + letzter Ausstieg)."""
    if r.get("close_ts"):
        return float(r["close_ts"])
    exits = (r["pol"].get(pol) or {}).get("exits") or []
    return r["entry_ts"] + max((float(e[0]) for e in exits), default=0.0)


def _tag(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts + 3600))


def tagesbremse(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], pol: str = "fest50",
                limit_eur: float = BREMSE_EUR, stake: float = 15.0) -> List[float]:
    """Zusatzvariante „Großhalter 20–90 % mit Tages-Bremse“ ab BREMSE_START_TS: keine neuen Käufe mehr an einem
    (deutschen) Tag, sobald die an diesem Tag schon geschlossenen Trades der Variante zusammen ≤ −limit_eur ergeben."""
    lo, hi = VARIANTE_BEREICH
    rows = sorted((r for r, h in zuordnen_trades(trades, holder, BREMSE_START_TS)
                   if h is not None and lo < h["top1_pct"] <= hi and (r["pol"].get(pol) or {}).get("ret") is not None),
                  key=lambda r: r["entry_ts"])
    genommen: List[Dict[str, Any]] = []
    for r in rows:
        t = r["entry_ts"]
        heute = sum(stake * x["pol"][pol]["ret"] for x in genommen
                    if _tag(x["entry_ts"]) == _tag(t) and _schluss(x, pol) <= t)
        if heute <= -limit_eur:
            continue
        genommen.append(r)
    return [r["pol"][pol]["ret"] for r in genommen]


def serien_muster(h: Dict[str, Any]) -> bool:
    """Pump.Fun-Coin, größter Halter 35–45 %, übrige Top 10 zusammen 28–45 %."""
    rest = float(h.get("top10_pct") or 0) - float(h["top1_pct"])
    return (ist_pumpfun(h) and SERIE_TOP1[0] <= h["top1_pct"] <= SERIE_TOP1[1]
            and SERIE_REST[0] <= rest <= SERIE_REST[1])


def ohne_serie(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], pol: str = "fest50") -> List[float]:
    """Zusatzvariante A „Großhalter 20–90 % ohne Serien-Muster“, Ausstieg pol, ab SERIE_START_TS."""
    lo, hi = VARIANTE_BEREICH
    return [r["pol"][pol]["ret"] for r, h in zuordnen_trades(trades, holder, SERIE_START_TS)
            if h is not None and lo < h["top1_pct"] <= hi and not serien_muster(h)
            and (r["pol"].get(pol) or {}).get("ret") is not None]


def warte_einstieg(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]]):
    """Zusatzvariante B: Ergebnisse der Regel warte60 ab WARTE_START_TS (nur Großhalter 20–90 %), dazu die Zahl der
    Positionen ohne Kauf und fest50 auf allen diesen Positionen zum Vergleich."""
    lo, hi = VARIANTE_BEREICH
    gekauft, ohne, fest = [], 0, []
    for r, h in zuordnen_trades(trades, holder, WARTE_START_TS):
        w = (r.get("pol") or {}).get("warte60")
        if h is None or not lo < h["top1_pct"] <= hi or w is None:
            continue
        if (r["pol"].get("fest50") or {}).get("ret") is not None:
            fest.append(r["pol"]["fest50"]["ret"])
        if w.get("ret") is None:
            ohne += 1
        else:
            gekauft.append(w["ret"])
    return gekauft, ohne, fest


def werktag_tags(ts: float) -> bool:
    """Montag bis Freitag, 8 bis 20 Uhr deutscher Zeit (UTC+1)."""
    t = time.gmtime(ts + 3600)
    return t.tm_wday < 5 and WERKTAG_STUNDEN[0] <= t.tm_hour < WERKTAG_STUNDEN[1]


def nur_werktags(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], pol: str = "fest50",
                 drinnen: bool = True) -> List[float]:
    """Zusatzvariante „Großhalter 20–90 % nur werktags 8–20 Uhr“, Ausstieg pol, ab WERKTAG_START_TS.
    drinnen=False liefert zur Information die übrigen Großhalter-Trades im selben Zeitraum."""
    lo, hi = VARIANTE_BEREICH
    return [r["pol"][pol]["ret"] for r, h in zuordnen_trades(trades, holder, WERKTAG_START_TS)
            if h is not None and lo < h["top1_pct"] <= hi and werktag_tags(r["entry_ts"]) == drinnen
            and (r["pol"].get(pol) or {}).get("ret") is not None]


def rug_muster_info(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]]):
    """Nur Information: alle gemessenen Migriert-Trades ab PLUS_START_TS mit Rug-Muster (fest50)."""
    return [r["pol"]["fest50"]["ret"] for r, h in zuordnen_trades(trades, holder, PLUS_START_TS)
            if h is not None and rug_muster(r, h)]


def wal_vergleich(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], nur_allein: bool = False):
    """Großhalter-Trades ab WAL_START_TS mit Wal-Beobachtung: Ergebnis je Regel auf denselben Trades, Anzahl der
    Großhalter-Trades ohne Wal-Beobachtung und wie oft der größte Halter mindestens 20 % abgegeben hat."""
    lo, hi = VARIANTE_BEREICH
    rows = [(r, h) for r, h in zuordnen_trades(trades, holder, WAL_START_TS)
            if h is not None and lo < h["top1_pct"] <= hi and (not nur_allein or ist_allein(h))]
    mit = [r for r, _ in rows if "fest50+wal" in (r.get("pol") or {})]
    res = {pol: [r["pol"][pol]["ret"] for r in mit if (r["pol"].get(pol) or {}).get("ret") is not None]
           for pol in WAL_REGELN}
    return res, len(rows) - len(mit), sum(1 for r in mit if r.get("wal_raus"))


def ci_num(xs: List[float], n: int = 2000):
    import random
    if len(xs) < 2:
        return None, None
    rnd = random.Random(1)
    ms = sorted(statistics.mean(rnd.choices(xs, k=len(xs))) for _ in range(n))
    return ms[int(0.025 * n)], ms[int(0.975 * n)]


def ci(xs: List[float], n: int = 2000) -> str:
    lo, hi = ci_num(xs, n)
    return "" if lo is None else f" ({100 * lo:+.0f}..{100 * hi:+.0f})"


def auswerten(folder: str, ab: float) -> None:
    trades = [json.loads(l) for l in open(os.path.join(folder, "trades.jsonl"))]
    holder: Dict[str, List[Dict[str, Any]]] = {}
    hf = os.path.join(folder, "holder.jsonl")
    if os.path.exists(hf):
        for line in open(hf):
            rec = json.loads(line)
            holder.setdefault(rec["mint"], []).append(rec)
    alle: List[float] = []
    for name, xs in gruppen(trades, holder, max(ab, START_TS)).items():
        alle += xs
        if xs:
            print(f"  {name:16s} {len(xs):4d} Tr. Ø {100 * statistics.mean(xs):+6.1f} %{ci(xs)}, "
                  f"im Plus {sum(x > 0 for x in xs)}, Totalverlust {sum(x <= -0.99 for x in xs)}, "
                  f"Summe {15 * sum(xs):+.0f} €")
    if alle:
        print(f"  {'alle Migriert':16s} {len(alle):4d} Tr. Ø {100 * statistics.mean(alle):+6.1f} %")
    print("  Stufen nach größtem Halter (nachträglich angesehen, nur zur Information):")
    for name, xs in stufen(trades, holder, max(ab, START_TS)).items():
        if xs:
            print(f"    {name:10s} {len(xs):4d} Tr. Ø {100 * statistics.mean(xs):+6.1f} %{ci(xs)}, "
                  f"Totalverlust {sum(x <= -0.99 for x in xs)}, Summe {15 * sum(xs):+.0f} €")
    lo, hi = VARIANTE_BEREICH
    name = (f"Zusatzvariante Großhalter {lo:.0f}–{hi:.0f} % (ab "
            f"{time.strftime('%d.%m. %H:%M', time.gmtime(VARIANTE_START_TS + 3600))} Uhr, Bedingungen: "
            f"≥40 Trades, Ø>0, untere Spanne >0)")
    variant_line(name, variante(trades, holder))
    start = time.strftime('%d.%m. %H:%M', time.gmtime(ALLEIN_START_TS + 3600))
    for pol in ("fest50", "nachziehen"):
        variant_line(f"Zusatzvariante Großhalter allein, Rest ≤{ALLEIN_REST_MAX:.0f} %, {pol} (ab {start} Uhr)",
                     allein(trades, holder, pol))
    start = time.strftime('%d.%m. %H:%M', time.gmtime(ALLEIN_LP_START_TS + 3600))
    for pol in ("fest50", "nachziehen"):
        variant_line(f"Zusatzvariante Großhalter allein, LP gesperrt, {pol} (ab {start} Uhr)", allein_lp(trades, holder, pol))
    start = time.strftime('%d.%m. %H:%M', time.gmtime(WAL_START_TS + 3600))
    for nur_allein, nm in ((False, f"Großhalter {lo:.0f}–{hi:.0f} %"), (True, "Großhalter allein")):
        res, ohne, raus = wal_vergleich(trades, holder, nur_allein)
        for pol in ("fest50+wal", "nachziehen+wal"):
            variant_line(f"Zusatzvariante {nm} mit Wal-Ausstieg, {pol} (ab {start} Uhr)", res[pol])
        if res["fest50"]:
            vergleich = " | ".join(f"{pol} Ø {100 * statistics.mean(xs):+.1f} % = {15 * sum(xs):+.0f} €"
                                   for pol, xs in res.items() if xs)
            print(f"    gleiche Trades: {vergleich} | größter Halter gab ≥20 % ab: {raus}"
                  + (f" | ohne Wal-Beobachtung: {ohne}" if ohne else ""))
    start = time.strftime('%d.%m. %H:%M', time.gmtime(PLUS_START_TS + 3600))
    for nur_allein, nm in ((False, f"Großhalter {lo:.0f}–{hi:.0f} %"), (True, "Großhalter allein")):
        variant_line(f"Zusatzvariante {nm} mit Rug-Sperre, Ausstieg nach LP (ab {start} Uhr)",
                     plus(trades, holder, nur_allein))
    start_e = time.strftime('%d.%m. %H:%M', time.gmtime(ECHT_START_TS + 3600))
    variant_line(f"Zusatzvariante Echt-Regel: Großhalter {lo:.0f}–{hi:.0f} % mit Rug-Sperre, fest50 (ab {start_e} Uhr)",
                 echt_regel(trades, holder))
    xw = echt_regel(trades, holder, "fest50+wal")
    if xw:
        print(f"    gleiche Auswahl mit Wal-Ausstieg (fest50+wal, nur Trades mit Wal-Beobachtung): {len(xw)} Tr., "
              f"Summe {15 * sum(xw):+.0f} €")
    start_p = time.strftime('%d.%m. %H:%M', time.gmtime(OHNE_PF_START_TS + 3600))
    xp = ohne_pumpfun(trades, holder)
    if xp:
        variant_line(f"Zusatzvariante Großhalter {lo:.0f}–{hi:.0f} % ohne Pump.Fun, fest50 (ab {start_p} Uhr)", xp)
        xw = ohne_pumpfun(trades, holder, "fest50+wal")
        if xw:
            print(f"    gleiche Auswahl mit Wal-Ausstieg (fest50+wal, nur Trades mit Wal-Beobachtung): {len(xw)} Tr., "
                  f"Summe {15 * sum(xw):+.0f} €")
    else:
        print(f"  Zusatzvariante Großhalter {lo:.0f}–{hi:.0f} % ohne Pump.Fun, fest50 (ab {start_p} Uhr): noch keine Trades")
    start_b = time.strftime('%d.%m. %H:%M', time.gmtime(BREMSE_START_TS + 3600))
    nm_b = f"Zusatzvariante Großhalter {lo:.0f}–{hi:.0f} % mit Tages-Bremse −{BREMSE_EUR:.0f} €, fest50 (ab {start_b} Uhr)"
    xb = tagesbremse(trades, holder)
    if xb:
        variant_line(nm_b, xb)
        xw = tagesbremse(trades, holder, "fest50+wal")
        if xw:
            print(f"    gleiche Bremse mit Wal-Ausstieg (fest50+wal, nur Trades mit Wal-Beobachtung): {len(xw)} Tr., "
                  f"Summe {15 * sum(xw):+.0f} €")
    else:
        print(f"  {nm_b}: noch keine Trades")
    start_s = time.strftime('%d.%m. %H:%M', time.gmtime(SERIE_START_TS + 3600))
    nm_s = f"Zusatzvariante Großhalter {lo:.0f}–{hi:.0f} % ohne Serien-Muster, fest50 (ab {start_s} Uhr)"
    xs_s = ohne_serie(trades, holder)
    if xs_s:
        variant_line(nm_s, xs_s)
        xw = ohne_serie(trades, holder, "fest50+wal")
        if xw:
            print(f"    gleiche Auswahl mit Wal-Ausstieg (fest50+wal, nur Trades mit Wal-Beobachtung): {len(xw)} Tr., "
                  f"Summe {15 * sum(xw):+.0f} €")
    else:
        print(f"  {nm_s}: noch keine Trades")
    start_w = time.strftime('%d.%m. %H:%M', time.gmtime(WARTE_START_TS + 3600))
    nm_w = f"Zusatzvariante Großhalter {lo:.0f}–{hi:.0f} % mit Warte-Einstieg 60 s, fest50 (ab {start_w} Uhr)"
    gek, ohne, fest = warte_einstieg(trades, holder)
    if gek:
        variant_line(nm_w, gek)
    else:
        print(f"  {nm_w}: noch keine Trades")
    if gek or ohne:
        print(f"    ohne Kauf (größter Halter gab in 60 s ab o. Ä.): {ohne} | fest50 auf denselben Positionen: "
              f"{len(fest)} Tr., Summe {15 * sum(fest):+.0f} €")
    start_t = time.strftime('%d.%m. %H:%M', time.gmtime(WERKTAG_START_TS + 3600))
    nm_t = (f"Zusatzvariante Großhalter {lo:.0f}–{hi:.0f} % nur werktags {WERKTAG_STUNDEN[0]}–{WERKTAG_STUNDEN[1]} Uhr, "
            f"fest50 (ab {start_t} Uhr)")
    xt = nur_werktags(trades, holder)
    if xt:
        variant_line(nm_t, xt)
        xw = nur_werktags(trades, holder, "fest50+wal")
        if xw:
            print(f"    gleiche Auswahl mit Wal-Ausstieg (fest50+wal, nur Trades mit Wal-Beobachtung): {len(xw)} Tr., "
                  f"Summe {15 * sum(xw):+.0f} €")
    else:
        print(f"  {nm_t}: noch keine Trades")
    xn = nur_werktags(trades, holder, drinnen=False)
    if xn:
        print(f"    übrige Großhalter-Trades im selben Zeitraum (außerhalb Mo–Fr {WERKTAG_STUNDEN[0]}–"
              f"{WERKTAG_STUNDEN[1]} Uhr): {len(xn)} Tr., Totalverlust {sum(x <= -0.99 for x in xn)}, "
              f"Summe {15 * sum(xn):+.0f} €")
    xs = rug_muster_info(trades, holder)
    if xs:
        print(f"    Rug-Muster (LP nicht gesperrt, Liquidität ≥{RUG_LIQ_USD / 1000:.0f}k $), alle gemessenen Migriert ab "
              f"{start} Uhr: {len(xs)} Tr., Totalverlust {sum(x <= -0.99 for x in xs)}, Summe {15 * sum(xs):+.0f} €")


def variant_line(name: str, xs: List[float]) -> None:
    if xs:
        low, _ = ci_num(xs)
        ok = [len(xs) >= 40, statistics.mean(xs) > 0, low is not None and low > 0]
        print(f"  {name}: {len(xs)} Tr. Ø {100 * statistics.mean(xs):+.1f} %{ci(xs)}, Summe {15 * sum(xs):+.0f} €, "
              f"mit Fomo-Gebühr {15 * sum(xs) - 0.6 * len(xs):+.0f} €, Bedingungen "
              f"{''.join('✓' if c else '✗' for c in ok)}")
    else:
        print(f"  {name}: noch keine Trades")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("modus", choices=["messen", "auswerten"])
    ap.add_argument("--minuten", type=float, default=115)
    ap.add_argument("--papiertest", default="")
    ap.add_argument("--ab", type=float, default=0)
    a = ap.parse_args()
    if a.modus == "messen":
        messen(a.folder, a.papiertest, a.minuten)
    else:
        auswerten(a.folder, a.ab)


if __name__ == "__main__":
    main()
