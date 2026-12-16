"""KOL-Wallet-Beobachtung: liest Käufe und Verkäufe ausgewählter Solana-Wallets direkt von der Blockchain.

Nur öffentliche Daten (öffentliche Solana-RPC-Knoten), kein API-Schlüssel. Zwei Wege:

1. Genaue Trades (trades.jsonl): Jede Transaktion einer Wallet wird auf Saldenänderungen geprüft.
     Kauf    = Token-Bestand steigt und SOL (inkl. WSOL) sinkt um mind. 0,01 SOL oder USDC/USDT um mind. 1 $
     Verkauf = Token-Bestand sinkt und SOL (inkl. WSOL) steigt um mind. 0,005 SOL oder USDC/USDT um mind. 1 $
   Geht nur bei Wallets ohne Spam: Bekannte KOL-Adressen tauchen in Tausenden fremder Transaktionen pro Stunde auf
   (Copy-Bots, Address-Poisoning). Liegen die letzten 1.000 Signaturen in weniger als 2 Stunden, gilt die Wallet als
   "zugespammt" und bekommt nur Weg 2.
2. Bestände (holdings.jsonl, alle Wallets): Alle `intervall` Sekunden werden die Token-Konten der Wallet abgefragt.
   Steigt ein Bestand, ist das ein erkannter Kauf (Zeitpunkt = Abfrage), sinkt er, ein erkannter Verkauf/Abgang. Das
   ist genau das, was ein Nachkäufer in Echtzeit sehen könnte.

Aufrufe (ORDNER enthält wallets.json):
  python3 kolwatch.py backfill ORDNER [--sigs 400] [--tage 7]       genaue Trades der Vergangenheit (Weg 1)
  python3 kolwatch.py watch ORDNER [--minuten 115] [--intervall 120]  laufend: Bestände (Weg 2) + genaue Trades
  python3 kolwatch.py watch ORDNER --nur-genau --intervall 15          laufend nur genaue Trades (schnell, wenige Wallets)

wallets.json: {"<adresse>": {"name": "...", "group": "kolscan" | "radar" | ...}, ...}
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

MAINNET = "https://api.mainnet-beta.solana.com"     # volle Historie
PUBLICNODE = "https://solana-rpc.publicnode.com"    # nur ~1,5 Tage Signatur-Historie
WSOL = "So11111111111111111111111111111111111111112"
STABLE = {"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",   # USDC
          "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"}   # USDT
TOKEN_PROGRAMS = ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
MIN_BUY_SOL, MIN_SELL_SOL = 0.01, 0.005
MIN_STABLE = 1.0   # USDC/USDT
SPAM_SPAN_S = 2 * 3600
DEADLINE_GRACE_S = 120   # so lange darf die letzte Runde nach --minuten noch laufen
WATCH_MAIN_TIMEOUT_S, WATCH_TRIES = 25.0, 3   # laufender Betrieb: schneller aufgeben, nächste Runde holt nach


class Rpc:
    """Je Knoten höchstens `rate` Anfragen/s über alle Threads, Wiederholung mit Pause bei 429/Fehlern.

    Bestände und Signaturen nur über MAINNET (PUBLICNODE lehnt getTokenAccountsByOwner ab und hat kaum Historie),
    Transaktionen bevorzugt über PUBLICNODE, beim Fehlschlag über MAINNET. Hängt PUBLICNODE (PN_MAX_FAILS
    Fehlschläge in Folge), werden Transaktionen PN_PAUSE_S lang nur über MAINNET geholt."""

    PN_TIMEOUT_S = 20
    PN_MAX_FAILS = 3
    PN_PAUSE_S = 600

    def __init__(self, rate: float = 6.0) -> None:
        self.gap = 1.0 / rate
        self.next = {MAINNET: 0.0, PUBLICNODE: 0.0}
        self.lock = threading.Lock()
        self.errors = 0
        self.pn_fails = 0
        self.pn_down_until = 0.0
        # Spätestens hier keine neuen Anfragen mehr (Abschnittsende + Puffer). Sonst kann eine Runde mit vielen
        # Zeitüberschreitungen den Abschnitt weit über --minuten hinaus verlängern (15.12.: >2 h, dann abgebrochen).
        self.deadline: Optional[float] = None
        # Wartezeit und Versuche für MAINNET. Im laufenden Betrieb kürzer (siehe main): eine fehlgeschlagene Abfrage
        # holt die nächste Runde nach, langes Warten bremst dagegen alle übrigen Wallets (15.12.: Runde 38 min).
        self.main_timeout = 60.0
        self.tries = 5
        # Im laufenden Betrieb auch die Signaturen bevorzugt über PUBLICNODE holen (dessen ~1,5 Tage Historie reichen
        # dort, Nachholen braucht MAINNET). Abends ist MAINNET oft überlastet (15.12.: Runden bis 38 min).
        self.sig_via_pn = False
        # "until"-Signaturen, die PUBLICNODE nicht kennt (Fehler -32020 "not found", ältere Historie): diese Abfragen
        # gleich über MAINNET stellen, statt jede Runde erst PUBLICNODE scheitern zu lassen
        self.pn_unknown_until: set = set()

    def past_deadline(self) -> bool:
        return self.deadline is not None and time.time() > self.deadline

    def _pn_result(self, ok: bool) -> None:
        with self.lock:
            if ok:
                self.pn_fails = 0
                return
            self.pn_fails += 1
            if self.pn_fails >= self.PN_MAX_FAILS and time.time() >= self.pn_down_until:
                self.pn_down_until = time.time() + self.PN_PAUSE_S
                self.pn_fails = 0
                print(f"PUBLICNODE antwortet nicht, {self.PN_PAUSE_S // 60} min nur MAINNET",
                      file=sys.stderr, flush=True)

    def call(self, method: str, params: list, url: Optional[str] = None, tries: Optional[int] = None) -> Any:
        tries = tries or self.tries
        until = (params[1] or {}).get("until") if method == "getSignaturesForAddress" and len(params) > 1 \
            and isinstance(params[1], dict) else None
        pn_ok = until not in self.pn_unknown_until if until else True
        for k in range(tries):
            if self.past_deadline():
                return None
            if url:
                target = url
            elif method == "getTransaction" or (method == "getSignaturesForAddress" and self.sig_via_pn):
                target = PUBLICNODE if k % 2 == 0 and pn_ok and time.time() >= self.pn_down_until else MAINNET
            else:
                target = MAINNET
            with self.lock:
                now = time.time()
                slot = max(now, self.next[target])
                self.next[target] = slot + self.gap
            if slot > now:
                time.sleep(slot - now)
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
            req = urllib.request.Request(target, data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=self.PN_TIMEOUT_S if target == PUBLICNODE
                                            else self.main_timeout) as resp:
                    data = json.load(resp)
                if target == PUBLICNODE:
                    self._pn_result(True)
                if "error" in data:
                    raise RuntimeError(str(data["error"])[:200])
                if data.get("result") is None and target == PUBLICNODE and method == "getTransaction" and not url:
                    continue   # PUBLICNODE kennt ältere Transaktionen nicht (liefert null) → beim nächsten Versuch MAINNET
                return data.get("result")
            except (urllib.error.URLError, OSError, ValueError, RuntimeError, http.client.HTTPException) as exc:
                # HTTPException: z. B. IncompleteRead, wenn eine Antwort mitten im Lesen abbricht (16.12. 18:41 UTC
                # beendete das den KOL-Watcher vorzeitig)
                self.errors += 1
                if target == PUBLICNODE and not isinstance(exc, RuntimeError):
                    self._pn_result(False)
                if target == PUBLICNODE and isinstance(exc, RuntimeError) and "-32020" in str(exc):
                    pn_ok = False                      # PUBLICNODE kennt die Signatur nicht → nur noch MAINNET
                    if until:
                        with self.lock:
                            self.pn_unknown_until.add(until)
                if k == tries - 1:
                    print(f"RPC {method} fehlgeschlagen: {exc}", file=sys.stderr, flush=True)
                    return None
                if target != PUBLICNODE:   # nach einem PUBLICNODE-Fehlschlag gleich MAINNET versuchen
                    time.sleep(2 * (k + 1))
        return None


def parse_trades(tx: Dict[str, Any], wallet: str, sig: str) -> List[Dict[str, Any]]:
    """Saldenänderungen der Wallet in einer Transaktion → Käufe/Verkäufe/Übertragungen (nur wenn sie unterschreibt)."""
    meta = tx.get("meta") or {}
    if meta.get("err"):
        return []
    acc = tx["transaction"]["message"]["accountKeys"]
    keys = [k["pubkey"] if isinstance(k, dict) else k for k in acc]
    if wallet not in keys:
        return []
    i = keys.index(wallet)
    # Keine Unterschrift nötig: Fomo-Wallets lässt ein Dienst von Fomo unterschreiben. Fremde Transaktionen (Spam,
    # Copy-Bots) fallen trotzdem heraus, weil sich dort kein Bestand der Wallet ändert.
    sol = (meta["postBalances"][i] - meta["preBalances"][i]) / 1e9
    if i == 0:   # Netzwerkgebühr zählt nicht zum Handel
        sol += (meta.get("fee") or 0) / 1e9

    def bal(rows):
        out: Dict[str, float] = {}
        for b in rows or []:
            if b.get("owner") == wallet:
                amt = b.get("uiTokenAmount") or {}
                out[b["mint"]] = out.get(b["mint"], 0.0) + float(amt.get("uiAmount") or 0.0)
        return out

    pre, post = bal(meta.get("preTokenBalances")), bal(meta.get("postTokenBalances"))
    delta = {m: post.get(m, 0.0) - pre.get(m, 0.0) for m in set(pre) | set(post)}
    sol += delta.pop(WSOL, 0.0)
    stable = sum(delta.pop(m, 0.0) for m in list(delta) if m in STABLE)
    moved = {m: d for m, d in delta.items() if abs(d) > 0}
    out = []
    quote_usd = stable + sol * sol_usd()   # Gegenwert in USD (Fomo handelt in USDC, die meisten anderen in SOL)
    for mint, d in moved.items():
        kind = "transfer"
        if len(moved) == 1:   # nur eindeutige Swaps (ein Token gegen SOL/USDC) als Handel werten
            if d > 0 and (sol <= -MIN_BUY_SOL or stable <= -MIN_STABLE):
                kind = "buy"
            elif d < 0 and (sol >= MIN_SELL_SOL or stable >= MIN_STABLE):
                kind = "sell"
        out.append({"ts": tx.get("blockTime"), "sig": sig, "wallet": wallet, "mint": mint, "kind": kind,
                    "tokens": d, "sol": round(sol, 6), "usd_stable": round(stable, 2) if stable else 0.0,
                    "quote_usd": round(quote_usd, 2),
                    "price_sol": abs(sol / d) if kind in ("buy", "sell") and d and sol else None,
                    "price_usd": abs(quote_usd / d) if kind in ("buy", "sell") and d else None})
    return out


_SOL = {"usd": 0.0, "ts": 0.0}


def sol_usd() -> float:
    """SOL-Kurs in USD (CoinGecko, stündlich aufgefrischt; bei Fehler der letzte Wert bzw. 0)."""
    if time.time() - _SOL["ts"] > 3600:
        try:
            req = urllib.request.Request("https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd",
                                         headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                _SOL["usd"] = float(json.load(resp)["solana"]["usd"])
        except Exception:  # noqa: BLE001
            pass
        _SOL["ts"] = time.time()
    return _SOL["usd"]


def load_json(path: str, default: Any) -> Any:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def save_json(path: str, data: Any) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def signatures(rpc: Rpc, wallet: str, until: Optional[str], limit: int, since_ts: float) -> List[Dict[str, Any]]:
    """Signaturen seit `until` (bzw. bis `limit`/`since_ts`), älteste zuerst. Immer über den Knoten mit Historie."""
    sigs, before = [], None
    while len(sigs) < limit:
        opts: Dict[str, Any] = {"limit": min(1000, limit - len(sigs))}
        if until:
            opts["until"] = until
        if before:
            opts["before"] = before
        page = rpc.call("getSignaturesForAddress", [wallet, opts], url=None if rpc.sig_via_pn else MAINNET) or []
        if not page:
            break
        stop = False
        for s in page:
            if (s.get("blockTime") or 0) < since_ts:
                stop = True
                break
            sigs.append(s)
        if stop or len(page) < opts["limit"]:
            break
        before = page[-1]["signature"]
    return list(reversed(sigs))


class Watcher:
    def __init__(self, folder: str, rpc: Rpc) -> None:
        self.folder, self.rpc = folder, rpc
        self.wallets = load_json(os.path.join(folder, "wallets.json"), {})
        self.state_f = os.path.join(folder, "state.json")
        self.state = load_json(self.state_f, {})
        self.lock = threading.Lock()
        self.trades_fh = open(os.path.join(folder, "trades.jsonl"), "a", encoding="utf-8")
        self.hold_fh = open(os.path.join(folder, "holdings.jsonl"), "a", encoding="utf-8")

    def st(self, w: str) -> Dict[str, Any]:
        with self.lock:
            return self.state.setdefault(w, {})

    def write(self, fh, row: Dict[str, Any]) -> None:
        with self.lock:
            fh.write(json.dumps(row) + "\n")

    def is_spam(self, w: str) -> bool:
        st = self.st(w)
        if "spam" not in st:
            page = self.rpc.call("getSignaturesForAddress", [w, {"limit": 1000}], url=MAINNET) or []
            st["spam"] = len(page) == 1000 and (page[0]["blockTime"] - page[-1]["blockTime"]) < SPAM_SPAN_S
        return st["spam"]

    def start_now(self, w: str) -> None:
        """Laufende Beobachtung beginnt jetzt (die Vergangenheit holt `backfill` in einem eigenen Ordner)."""
        st = self.st(w)
        if not st.get("last"):
            page = self.rpc.call("getSignaturesForAddress", [w, {"limit": 1}], url=MAINNET) or []
            if page:
                st["last"], st["last_ts"] = page[0]["signature"], page[0].get("blockTime")

    def exact(self, w: str, limit: int, since_ts: float) -> int:
        """Weg 1: neue Signaturen der Wallet lesen und Trades schreiben."""
        st = self.st(w)
        n = 0
        for s in signatures(self.rpc, w, st.get("last"), limit, since_ts):
            if not s.get("err"):
                tx = self.rpc.call("getTransaction", [s["signature"], {"encoding": "jsonParsed",
                                                                       "maxSupportedTransactionVersion": 1}])
                if tx is None and self.rpc.past_deadline():
                    break          # Abschnittsende: diese und spätere Signaturen holt der nächste Abschnitt
                if tx:
                    for t in parse_trades(tx, w, s["signature"]):
                        t["name"] = self.wallets[w].get("name")
                        self.write(self.trades_fh, t)
                        n += t["kind"] in ("buy", "sell")
            st["last"], st["last_ts"] = s["signature"], s.get("blockTime")
        return n

    def holdings(self, w: str) -> Optional[Dict[str, float]]:
        out: Dict[str, float] = {}
        for prog in TOKEN_PROGRAMS:
            res = self.rpc.call("getTokenAccountsByOwner", [w, {"programId": prog}, {"encoding": "jsonParsed"}])
            if res is None:
                return None
            for v in res.get("value") or []:
                info = v["account"]["data"]["parsed"]["info"]
                amt = float(info["tokenAmount"].get("uiAmount") or 0.0)
                if amt > 0 and info["mint"] not in STABLE and info["mint"] != WSOL:
                    out[info["mint"]] = out.get(info["mint"], 0.0) + amt
        return out

    def poll_holdings(self, w: str) -> int:
        """Weg 2: Bestände vergleichen. Erster Abruf legt nur den Stand fest."""
        now = time.time()
        cur = self.holdings(w)
        if cur is None:
            return 0
        st = self.st(w)
        prev = st.get("hold")
        n = 0
        if prev is not None:
            for mint in set(prev) | set(cur):
                a, b = prev.get(mint, 0.0), cur.get(mint, 0.0)
                if abs(b - a) > max(1e-9, 0.001 * max(a, b)):   # Rundung ignorieren
                    self.write(self.hold_fh, {"ts": round(now), "wallet": w, "name": self.wallets[w].get("name"),
                                              "mint": mint, "prev": a, "now": b,
                                              "kind": "up" if b > a else "down", "new": a == 0, "gone": b == 0,
                                              "since": st.get("hold_ts")})
                    n += 1
        st["hold"], st["hold_ts"] = cur, round(now)
        return n

    def flush(self) -> None:
        with self.lock:
            self.trades_fh.flush()
            self.hold_fh.flush()
            save_json(self.state_f, self.state)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["backfill", "watch"])
    ap.add_argument("folder")
    ap.add_argument("--sigs", type=int, default=400)
    ap.add_argument("--tage", type=float, default=7)
    ap.add_argument("--minuten", type=float, default=115)
    ap.add_argument("--intervall", type=float, default=120)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--rate", type=float, default=6.0)
    ap.add_argument("--nur-genau", action="store_true",
                    help="nur genaue Käufe/Verkäufe, keine Bestände (schnelle Runde für wenige Wallets)")
    a = ap.parse_args()
    rpc = Rpc(a.rate)
    wt = Watcher(a.folder, rpc)
    ws = list(wt.wallets)
    stamp = lambda: time.strftime("%d.%m. %H:%M:%S", time.gmtime())
    if a.mode == "backfill":
        with ThreadPoolExecutor(a.threads) as ex:
            spam = dict(zip(ws, ex.map(wt.is_spam, ws)))
        todo = [w for w in ws if not spam[w] and not wt.st(w).get("done")]   # angefangene setzen bei "last" fort
        print(f"{stamp()} Spam-Wallets (nur Bestände): {sum(spam.values())}; genaue Trades nachholen für {len(todo)}",
              flush=True)
        wt.flush()
        done = [0]

        def one(w):
            n = wt.exact(w, a.sigs, time.time() - a.tage * 86400)
            wt.st(w)["done"] = True
            done[0] += 1
            print(f"{stamp()} {done[0]}/{len(todo)} {wt.wallets[w].get('name')}: {n} Käufe/Verkäufe", flush=True)
            wt.flush()

        with ThreadPoolExecutor(a.threads) as ex:
            list(ex.map(one, todo))
        return
    end = time.time() + a.minuten * 60
    with ThreadPoolExecutor(a.threads) as ex:
        spam = dict(zip(ws, ex.map(wt.is_spam, ws)))
        list(ex.map(wt.start_now, [w for w in ws if not spam[w]]))
        wt.flush()
        rpc.deadline = end + DEADLINE_GRACE_S
        rpc.main_timeout, rpc.tries = WATCH_MAIN_TIMEOUT_S, WATCH_TRIES
        rpc.sig_via_pn = True
        while time.time() < end:
            t0 = time.time()
            n_hold = 0 if a.nur_genau else sum(ex.map(wt.poll_holdings, ws))
            n_ex = sum(ex.map(lambda w: wt.exact(w, 300, time.time() - 6 * 3600), [w for w in ws if not spam[w]]))
            wt.flush()
            print(f"{stamp()} UTC: {n_hold} Bestandsänderungen, {n_ex} genaue Käufe/Verkäufe, "
                  f"Runde {time.time() - t0:.0f} s, RPC-Fehler bisher {rpc.errors}", flush=True)
            rest = a.intervall - (time.time() - t0)
            if rest > 0 and time.time() + rest < end:
                time.sleep(rest)
            elif rest > 0:
                break


if __name__ == "__main__":
    main()
