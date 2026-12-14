#!/usr/bin/env python3
"""Echter Kleinst-Test (Nutzerwunsch 14.12.2026): Fomo-Käufe mit echtem Geld aus einem eigenen Test-Wallet handeln.

Nur mit ausdrücklicher Zustimmung des Nutzers, nur mit dem Guthaben, das er selbst auf das Test-Wallet geschickt hat.
Der Schlüssel liegt außerhalb des Repos (Datei im Format von solana-keygen) und wird nie ausgegeben.

Regeln (wie Papier-Quelle fomo/fomo-konsens/fomo-neu/fomo-schnell, Ausstieg "nachziehen"):
  - Kandidaten: dieselben wie im Papier-Auto-Trader (Trader.candidates), nur Fomo-Quellen
  - Filter wie Papier: Kauf der Wallet ≥ 50 $, Pool ≥ 3.000 $ (Jupiter), Preis-Auswirkung ≤ 5 %
  - Einsatz 15 € (bzw. was nach der Reserve übrig ist, mindestens 5 €), höchstens 2 Positionen, je Coin 1× in 2 h
  - Kein neuer Kauf, wenn das Konto (SOL + offene Positionen) unter --stopp € liegt oder nach --kauf-bis
  - Ab --bis: alles verkaufen
Kurs für den Ausstieg: DexScreener (Jupiter als Ersatz). Kauf/Verkauf: Jupiter-Swap, signiert hier, gesendet über RPC.

  python3 echt.py ORDNER handeln --wallet KEY.json --kol K --papiertest P --schnell F --bis TS --kauf-bis TS [--trocken]
  python3 echt.py ORDNER status --wallet KEY.json
  python3 echt.py ORDNER testtausch --wallet KEY.json        (0,002 SOL → USDC → SOL, prüft Signieren/Senden)
  python3 echt.py ORDNER verkaufen --wallet KEY.json         (alle Token-Bestände in SOL tauschen)
  python3 echt.py ORDNER aufraeumen --wallet KEY.json        (leere Token-Konten schließen, Hinterlegung zurück)
  python3 echt.py ORDNER zurueck --wallet KEY.json --an ADRESSE   (restliches SOL an den Nutzer)
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from autotrader import EUR_USD, MAX_IMPACT, MIN_LIQ, MIN_USD, POLICIES, SOL, Trader, decide  # noqa: E402

RPC = "https://api.mainnet-beta.solana.com"
JUP = "https://lite-api.jup.ag"
DEX = "https://api.dexscreener.com/tokens/v1/solana/"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
TOKEN_PROGS = ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
ATA_PROG = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
FOMO_SRC = {"fomo", "fomo-konsens", "fomo-neu", "fomo-schnell"}
STAKE_EUR, MIN_STAKE_EUR, MAX_OPEN = 15.0, 5.0, 2
RESERVE_SOL = 0.012            # für Gebühren und Token-Konto-Hinterlegung
SLIP_BUY, SLIP_SELL, SLIP_SELL_MAX = 1000, 2500, 5000
PRIO_MAX_LAMPORTS = 300_000
POLICY = POLICIES["nachziehen"]
LOCK_S = 7200


def http_json(url: str, body: Optional[Dict[str, Any]] = None, timeout: float = 20) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "Accept": "application/json",
                                                         "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


class Chain:
    """Solana-RPC (nur die paar Aufrufe, die der Test braucht)."""

    def __init__(self, url: str = RPC) -> None:
        self.url = url
        self.prog_cache: Dict[str, str] = {}

    def call(self, method: str, params: list, tries: int = 4) -> Any:
        for k in range(tries):
            try:
                d = http_json(self.url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
                if "error" in d:
                    raise RuntimeError(str(d["error"]))
                return d.get("result")
            except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
                if k == tries - 1:
                    raise
                print(f"RPC {method}: {exc}", file=sys.stderr)
                time.sleep(1.5 * (k + 1))

    def balance(self, owner: str) -> int:
        return int(self.call("getBalance", [owner, {"commitment": "confirmed"}])["value"])

    def token_accounts(self, owner: str) -> List[Dict[str, Any]]:
        out = []
        for prog in ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"):
            res = self.call("getTokenAccountsByOwner", [owner, {"programId": prog},
                                                        {"encoding": "jsonParsed", "commitment": "confirmed"}])
            for v in res.get("value") or []:
                info = v["account"]["data"]["parsed"]["info"]
                out.append({"account": v["pubkey"], "program": prog, "mint": info["mint"],
                            "raw": int(info["tokenAmount"]["amount"]), "decimals": info["tokenAmount"]["decimals"]})
        return out

    def token_raw(self, owner: str, mint: str) -> int:
        return self.token_balance(owner, mint)[0]

    def token_balance(self, owner: str, mint: str) -> Tuple[int, Optional[int]]:
        """Bestand des zugehörigen Token-Kontos (ATA) über getTokenAccountBalance – diese Abfrage nutzen die
        Wallet-Beobachter nicht, daher kaum Rate-Limits. Rückgabe (Rohmenge, Nachkommastellen)."""
        from solders.pubkey import Pubkey
        progs = [self.prog_cache[mint]] if mint in self.prog_cache else list(TOKEN_PROGS)
        for prog in progs:
            ata = Pubkey.find_program_address([bytes(Pubkey.from_string(owner)), bytes(Pubkey.from_string(prog)),
                                               bytes(Pubkey.from_string(mint))], Pubkey.from_string(ATA_PROG))[0]
            for k in range(4):
                try:
                    d = http_json(self.url, {"jsonrpc": "2.0", "id": 1, "method": "getTokenAccountBalance",
                                             "params": [str(ata), {"commitment": "confirmed"}]})
                except (urllib.error.URLError, OSError, ValueError) as exc:
                    print(f"RPC getTokenAccountBalance: {exc}", file=sys.stderr)
                    time.sleep(1.5 * (k + 1))
                    continue
                if "error" in d:
                    break                                   # Konto gibt es (unter diesem Programm) nicht
                self.prog_cache[mint] = prog
                v = d["result"]["value"]
                return int(v["amount"]), int(v["decimals"])
            else:
                raise RuntimeError("getTokenAccountBalance nicht erreichbar")
        return 0, None

    def send(self, tx_bytes: bytes) -> str:
        return self.call("sendTransaction", [base64.b64encode(tx_bytes).decode(),
                                             {"encoding": "base64", "skipPreflight": True, "maxRetries": 3}])

    def confirm(self, sig: str, timeout: float = 45) -> Tuple[bool, Any]:
        end = time.time() + timeout
        while time.time() < end:
            st = (self.call("getSignatureStatuses", [[sig], {"searchTransactionHistory": False}]) or {}).get("value")
            s = st[0] if st else None
            if s and s.get("confirmationStatus") in ("confirmed", "finalized"):
                return s.get("err") is None, s.get("err")
            time.sleep(1.0)
        return False, "nicht bestätigt (Zeit abgelaufen)"

    def blockhash(self) -> str:
        return self.call("getLatestBlockhash", [{"commitment": "confirmed"}])["value"]["blockhash"]


class Wallet:
    def __init__(self, path: str) -> None:
        from solders.keypair import Keypair
        self.kp = Keypair.from_bytes(bytes(json.load(open(path))))
        self.pubkey = str(self.kp.pubkey())

    def sign_versioned(self, raw: bytes) -> bytes:
        from solders.transaction import VersionedTransaction
        tx = VersionedTransaction.from_bytes(raw)
        return bytes(VersionedTransaction(tx.message, [self.kp]))

    def legacy_tx(self, ixs: list, blockhash: str) -> bytes:
        from solders.hash import Hash
        from solders.transaction import Transaction
        return bytes(Transaction.new_signed_with_payer(ixs, self.kp.pubkey(), [self.kp], Hash.from_string(blockhash)))

    def sign_partial(self, raw: bytes) -> bytes:
        """Nur die eigene Unterschrift setzen (z. B. Jupiter Ultra, wo ein anderer die Gebühren zahlt)."""
        from solders.message import to_bytes_versioned
        from solders.transaction import VersionedTransaction
        tx = VersionedTransaction.from_bytes(raw)
        keys = tx.message.account_keys[:tx.message.header.num_required_signatures]
        sigs = list(tx.signatures)
        sigs[list(keys).index(self.kp.pubkey())] = self.kp.sign_message(to_bytes_versioned(tx.message))
        return bytes(VersionedTransaction.populate(tx.message, sigs))


def ultra_swap(wallet: Wallet, in_mint: str, out_mint: str, amount: int, log=print) -> Dict[str, Any]:
    """Tausch über Jupiter Ultra (zahlt bei wenig SOL die Gebühren selbst, „gasless“). Jupiter sendet selbst."""
    o = http_json(f"{JUP}/ultra/v1/order?inputMint={in_mint}&outputMint={out_mint}&amount={amount}"
                  f"&taker={wallet.pubkey}")
    if not o.get("transaction"):
        return {"ok": False, "err": o.get("errorMessage") or o.get("error") or "keine Transaktion", "order": o}
    signed = wallet.sign_partial(base64.b64decode(o["transaction"]))
    r = http_json(f"{JUP}/ultra/v1/execute", {"signedTransaction": base64.b64encode(signed).decode(),
                                               "requestId": o["requestId"]}, timeout=60)
    log(f"Ultra {in_mint[:6]}→{out_mint[:6]}: {r.get('status')} {r.get('signature')} {r.get('error') or ''}")
    return {"ok": r.get("status") == "Success", "sig": r.get("signature"), "err": r.get("error"), "order": o,
            "result": r}


def swap(chain: Chain, wallet: Wallet, in_mint: str, out_mint: str, amount: int, slip: int,
         log=print) -> Optional[Dict[str, Any]]:
    """Echter Tausch über Jupiter. Ergebnis: Quote, Signatur, Erfolg – oder None, wenn es keine Route gab."""
    try:
        q = http_json(f"{JUP}/swap/v1/quote?inputMint={in_mint}&outputMint={out_mint}&amount={amount}"
                      f"&slippageBps={slip}")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log(f"Quote fehlgeschlagen: {exc}")
        return None
    if not q or not q.get("outAmount"):
        return None
    try:
        s = http_json(f"{JUP}/swap/v1/swap", {
            "quoteResponse": q, "userPublicKey": wallet.pubkey, "wrapAndUnwrapSol": True,
            "dynamicComputeUnitLimit": True,
            "prioritizationFeeLamports": {"priorityLevelWithMaxLamports": {"maxLamports": PRIO_MAX_LAMPORTS,
                                                                           "priorityLevel": "veryHigh"}}})
        raw = base64.b64decode(s["swapTransaction"])
        sig = chain.send(wallet.sign_versioned(raw))
    except (urllib.error.URLError, OSError, ValueError, KeyError, RuntimeError) as exc:
        log(f"Swap fehlgeschlagen: {exc}")
        return {"quote": q, "sig": None, "ok": False, "err": str(exc)}
    ok, err = chain.confirm(sig)
    return {"quote": q, "sig": sig, "ok": ok, "err": err}


def dex_prices(mints: List[str]) -> Dict[str, float]:
    if not mints:
        return {}
    try:
        pairs = http_json(DEX + ",".join(mints[:30]), timeout=10) or []
    except (urllib.error.URLError, OSError, ValueError):
        return {}
    best: Dict[str, Tuple[float, float]] = {}
    for p in pairs:
        m = (p.get("baseToken") or {}).get("address")
        liq = float((p.get("liquidity") or {}).get("usd") or 0)
        if m in mints and p.get("priceUsd") and liq >= best.get(m, (-1, 0))[0]:
            best[m] = (liq, float(p["priceUsd"]))
    return {m: v[1] for m, v in best.items()}


class Echt:
    def __init__(self, a: argparse.Namespace, chain: Optional[Chain] = None, wallet: Optional[Wallet] = None) -> None:
        self.a = a
        self.chain = chain or Chain()
        self.wallet = wallet or Wallet(a.wallet)
        self.state_f = os.path.join(a.folder, "state.json")
        try:
            self.state = json.load(open(self.state_f))
        except (OSError, ValueError):
            self.state = {}
        self.state.setdefault("open", {})
        self.state.setdefault("lock", {})
        self.log_f = open(os.path.join(a.folder, "log.jsonl"), "a", encoding="utf-8")
        self.trades_f = open(os.path.join(a.folder, "trades.jsonl"), "a", encoding="utf-8")
        os.makedirs(os.path.join(a.folder, "kandidaten"), exist_ok=True)
        ta = argparse.Namespace(folder=os.path.join(a.folder, "kandidaten"), kol=a.kol, papiertest=a.papiertest,
                                vorauswahl=None, alle=False, schnell=a.schnell)
        self.cands = Trader(ta)
        self.sol_usd = 0.0
        self.sol_ts = 0.0

    # ------------------------------------------------------------ Hilfen
    def save(self) -> None:
        tmp = self.state_f + ".tmp"
        json.dump(self.state, open(tmp, "w"))
        os.replace(tmp, self.state_f)
        self.log_f.flush()
        self.trades_f.flush()

    def log(self, msg: str, **kw: Any) -> None:
        print(f"{time.strftime('%d.%m. %H:%M:%S', time.gmtime())} UTC: {msg}", flush=True)
        self.log_f.write(json.dumps({"ts": time.time(), "msg": msg, **kw}) + "\n")
        self.log_f.flush()

    def sol_price(self) -> float:
        if time.time() - self.sol_ts > 300 or not self.sol_usd:
            p = self.cands.jup.prices([SOL]).get(SOL)
            if p:
                self.sol_usd, self.sol_ts = p["usd"], time.time()
        return self.sol_usd

    def equity_eur(self, prices: Dict[str, float]) -> float:
        sol = self.chain.balance(self.wallet.pubkey) / 1e9
        usd = sol * self.sol_price()
        for pos in self.state["open"].values():
            px = prices.get(pos["mint"])
            if px and pos.get("decimals") is not None:
                usd += pos["raw"] / 10 ** pos["decimals"] * px
            else:
                usd += pos["sol_spent"] * self.sol_price()
        return usd / EUR_USD

    # ------------------------------------------------------------ Einstieg
    def mint_danger(self, mint: str) -> Optional[str]:
        """Honeypot-Schutz (nach dem Verlust am 14.12.): Coins, deren Ersteller Bestände einfrieren kann, nie kaufen.
        Ebenso Coins, die noch nachgedruckt werden können, und Token-2022-Coins mit Sonderfunktionen."""
        try:
            v = self.chain.call("getAccountInfo", [mint, {"encoding": "jsonParsed"}])["value"]
        except Exception as exc:  # noqa: BLE001
            return f"Coin-Prüfung nicht möglich ({exc})"
        if not v:
            return "Coin-Konto nicht gefunden"
        info = (v.get("data") or {}).get("parsed", {}).get("info", {})
        if info.get("freezeAuthority"):
            return "Ersteller kann Bestände einfrieren (Honeypot-Gefahr)"
        if info.get("mintAuthority"):
            return "Coin kann nachgedruckt werden"
        bad = {"permanentDelegate", "transferHook", "pausableConfig", "defaultAccountState", "nonTransferable",
               "transferFeeConfig", "confidentialTransferMint"}         # Gebühr beim Verkauf / verdeckte Überweisungen
        ext = {e.get("extension") for e in info.get("extensions") or []}
        if ext & bad:
            return f"Token-2022-Sonderfunktion {sorted(ext & bad)}"
        return None

    def maybe_buy(self, c: Dict[str, Any], now: float, prices: Dict[str, float]) -> None:
        if c["src"] not in FOMO_SRC or len(self.state["open"]) >= MAX_OPEN or now >= self.a.kauf_bis:
            return
        m = c["mint"]
        if self.state["lock"].get(m, 0) > now or any(p["mint"] == m for p in self.state["open"].values()):
            return
        self.state["lock"][m] = now + LOCK_S
        pr = self.cands.jup.prices([m]).get(m)
        why = None
        if not pr:
            why = "kein Jupiter-Preis"
        elif pr["liq"] < MIN_LIQ:
            why = f"Liquidität {pr['liq']:.0f} $"
        elif c.get("tokens") is not None and c["tokens"] * pr["usd"] < MIN_USD:
            why = f"Kauf der Wallet nur {c['tokens'] * pr['usd']:.0f} $"
        if not why:
            why = self.mint_danger(m)
        eq = self.equity_eur(prices)
        if not why and eq < self.a.stopp:
            why = f"Konto {eq:.2f} € unter {self.a.stopp:.0f} € (Abbruchgrenze)"
        bal = self.chain.balance(self.wallet.pubkey) / 1e9
        sol_usd = self.sol_price()
        stake = min(STAKE_EUR * EUR_USD / sol_usd if sol_usd else 0, bal - RESERVE_SOL)
        if not why and stake * sol_usd / EUR_USD < MIN_STAKE_EUR:
            why = f"zu wenig Guthaben ({bal:.4f} SOL)"
        if why:
            self.log(f"übersprungen {c['src']} {m[:8]}: {why}", mint=m, src=c["src"], why=why)
            return
        mid = dex_prices([m]).get(m) or pr["usd"]
        if self.a.trocken:
            self.log(f"[trocken] würde kaufen {c['src']} {m[:8]} für {stake:.4f} SOL", mint=m)
            return
        lam = int(stake * 1e9)
        before = self.chain.balance(self.wallet.pubkey)
        res = swap(self.chain, self.wallet, SOL, m, lam, SLIP_BUY, log=self.log)
        if not res or not res["ok"]:
            self.log(f"Kauf {m[:8]} nicht ausgeführt: {res and res.get('err')}", mint=m, sig=res and res.get("sig"))
            return
        impact = float(res["quote"].get("priceImpactPct") or 0)
        time.sleep(2)
        raw, dec = self.chain.token_balance(self.wallet.pubkey, m)
        spent = (before - self.chain.balance(self.wallet.pubkey)) / 1e9
        pid = f"{int(now)}-{m[:8]}"
        self.state["open"][pid] = {"id": pid, "mint": m, "src": c["src"], "wallet": c.get("wallet"),
                                   "name": c.get("name"), "signal_ts": c["ts"], "entry_ts": time.time(),
                                   "mid_at_entry": mid, "raw": raw, "raw_start": raw, "decimals": dec,
                                   "sol_spent": spent, "sol_back": 0.0, "impact": impact, "buy_sig": res["sig"],
                                   "st": {}, "sells": []}
        self.save()
        self.log(f"GEKAUFT {c['src']} {c.get('name')} {m[:8]}: {spent:.4f} SOL (inkl. Gebühren), "
                 f"Signal vor {time.time() - c['ts']:.0f} s", mint=m, sig=res["sig"], sol=spent)
        if impact > MAX_IMPACT:
            self.log(f"Hinweis: Preis-Auswirkung {impact:.1%} über 5 %", mint=m)

    # ------------------------------------------------------------ Ausstieg
    def sell(self, pid: str, pos: Dict[str, Any], frac: float, why: str) -> None:
        if pos.get("next_try", 0) > time.time():
            return
        raw_now = self.chain.token_raw(self.wallet.pubkey, pos["mint"])
        qty = raw_now if frac >= 1 else int(raw_now * frac)
        if qty <= 0:
            self.close(pid, pos, "kein Bestand mehr")
            return
        if self.a.trocken:
            self.log(f"[trocken] würde verkaufen {pos['mint'][:8]} ({why})")
            return
        fails = pos.get("sell_fail", 0)
        slip = SLIP_SELL if fails < 3 else SLIP_SELL_MAX
        before = self.chain.balance(self.wallet.pubkey)
        res = swap(self.chain, self.wallet, pos["mint"], SOL, qty, slip, log=self.log)
        if not res or not res["ok"]:
            pos["sell_fail"] = fails + 1
            pos["next_try"] = time.time() + min(60, 5 * pos["sell_fail"])
            self.log(f"Verkauf {pos['mint'][:8]} fehlgeschlagen ({pos['sell_fail']}.): {res and res.get('err')}",
                     mint=pos["mint"], sig=res and res.get("sig"))
            self.save()
            return
        time.sleep(2)
        got = (self.chain.balance(self.wallet.pubkey) - before) / 1e9
        pos["sol_back"] += got
        pos["sell_fail"] = 0
        pos["sells"].append({"ts": time.time(), "qty": qty, "sol": got, "why": why, "sig": res["sig"]})
        pos["raw"] = self.chain.token_raw(self.wallet.pubkey, pos["mint"])
        self.log(f"VERKAUFT {pos['mint'][:8]} ({why}): {got:.4f} SOL", mint=pos["mint"], sig=res["sig"], sol=got)
        if pos["raw"] <= 0 or frac >= 1:
            self.close(pid, pos, why)
        self.save()

    def close(self, pid: str, pos: Dict[str, Any], why: str) -> None:
        ret = pos["sol_back"] / pos["sol_spent"] - 1 if pos["sol_spent"] else None
        rec = {k: pos.get(k) for k in ("id", "mint", "src", "wallet", "name", "signal_ts", "entry_ts", "sol_spent",
                                       "sol_back", "impact", "buy_sig", "sells")}
        rec.update({"close_ts": time.time(), "ret": ret, "why": why, "peak_r": pos["st"].get("peak")})
        self.trades_f.write(json.dumps(rec) + "\n")
        del self.state["open"][pid]
        self.save()
        self.log(f"ZU {pos['mint'][:8]}: {pos['sol_spent']:.4f} → {pos['sol_back']:.4f} SOL "
                 f"({100 * ret:+.1f} %)" if ret is not None else f"ZU {pos['mint'][:8]}", mint=pos["mint"], ret=ret)

    def step(self, now: float, prices: Dict[str, float]) -> None:
        for pid, pos in list(self.state["open"].items()):
            age = now - pos["entry_ts"]
            if now >= self.a.bis:
                self.sell(pid, pos, 1.0, "Tagesende")
                continue
            px = prices.get(pos["mint"])
            if not px:
                if age > 600:
                    self.sell(pid, pos, 1.0, "kein Kurs")
                continue
            r = px / pos["mid_at_entry"] - 1
            frac = decide(POLICY, pos["st"], r, age)
            if frac > 0:
                self.sell(pid, pos, frac, f"Regel bei {100 * r:+.0f} %")

    # ------------------------------------------------------------ Schleife
    def loop_once(self, n: int) -> None:
        mints = [p["mint"] for p in self.state["open"].values()]
        prices = dex_prices(mints)
        missing = [m for m in mints if m not in prices]
        if missing:
            prices.update({m: v["usd"] for m, v in self.cands.jup.prices(missing).items()})
        self.step(time.time(), prices)
        for c in self.cands.candidates(time.time()):
            self.maybe_buy(c, time.time(), prices)
        self.cands.save()
        if n % 20 == 0:
            self.save()
            print(f"{time.strftime('%d.%m. %H:%M:%S', time.gmtime())} UTC: offen {len(self.state['open'])}, "
                  f"SOL {self.chain.balance(self.wallet.pubkey) / 1e9:.4f}", flush=True)
        if n % 100 == 50:
            known = {p["mint"] for p in self.state["open"].values()} | {USDC}
            fremd = [t["mint"][:8] for t in self.chain.token_accounts(self.wallet.pubkey)
                     if t["raw"] > 0 and t["mint"] not in known]
            if fremd:
                self.log(f"WARNUNG: Bestand ohne offene Position (spät bestätigter Kauf?): {fremd}")

    def lock(self) -> bool:
        """Nur ein Händler pro Wallet-Ordner: zwei gleichzeitig könnten doppelt kaufen."""
        lf = os.path.join(self.a.folder, "lock.pid")
        try:
            pid = int(open(lf).read().strip())
            if pid != os.getpid():
                os.kill(pid, 0)                       # läuft der andere noch?
                self.log(f"Abbruch: ein anderer Händler (PID {pid}) läuft schon für diesen Ordner")
                return False
        except (OSError, ValueError):
            pass
        with open(lf, "w") as fh:
            fh.write(str(os.getpid()))
        return True

    def run(self) -> None:
        if not self.lock():
            return
        end = min(self.a.bis + 900, time.time() + self.a.minuten * 60)
        self.log(f"Start: Wallet {self.wallet.pubkey}, {self.chain.balance(self.wallet.pubkey) / 1e9:.4f} SOL, "
                 f"{len(self.state['open'])} offen{' (TROCKEN)' if self.a.trocken else ''}")
        n = 0
        while time.time() < end:
            t0 = time.time()
            try:
                self.loop_once(n)
            except Exception as exc:  # noqa: BLE001 – ein Fehler darf den Handel nie stoppen
                self.log(f"Fehler in der Runde (weiter): {type(exc).__name__}: {exc}")
                self.save()
                time.sleep(5)
            n += 1
            if time.time() >= self.a.bis and not self.state["open"]:
                break
            rest = 3 - (time.time() - t0)
            if rest > 0:
                time.sleep(rest)
        self.save()
        self.log("Ende des Abschnitts")


# ---------------------------------------------------------------- Werkzeuge
def status(a: argparse.Namespace) -> None:
    ch, w = Chain(), Wallet(a.wallet)
    print(f"Wallet {w.pubkey}: {ch.balance(w.pubkey) / 1e9:.6f} SOL")
    for t in ch.token_accounts(w.pubkey):
        print(f"  {t['mint']}: {t['raw'] / 10 ** t['decimals']:g} (Konto {t['account'][:8]})")


def testtausch(a: argparse.Namespace) -> None:
    ch, w = Chain(), Wallet(a.wallet)
    b0 = ch.balance(w.pubkey)
    print(f"vorher {b0 / 1e9:.6f} SOL")
    r1 = swap(ch, w, SOL, USDC, 2_000_000, 100)
    print("SOL → USDC:", r1 and (r1["ok"], r1["sig"], r1["err"]))
    if not r1 or not r1["ok"]:
        return
    time.sleep(3)
    raw = ch.token_raw(w.pubkey, USDC)
    r2 = swap(ch, w, USDC, SOL, raw, 100)
    print("USDC → SOL:", r2 and (r2["ok"], r2["sig"], r2["err"]))
    time.sleep(3)
    print(f"nachher {ch.balance(w.pubkey) / 1e9:.6f} SOL (Kosten {(b0 - ch.balance(w.pubkey)) / 1e9:.6f} SOL)")


def close_ix(account: str, owner: str, program: str):
    from solders.instruction import AccountMeta, Instruction
    from solders.pubkey import Pubkey
    o = Pubkey.from_string(owner)
    return Instruction(Pubkey.from_string(program), bytes([9]),
                       [AccountMeta(Pubkey.from_string(account), False, True), AccountMeta(o, False, True),
                        AccountMeta(o, True, False)])


def aufraeumen(a: argparse.Namespace) -> None:
    ch, w = Chain(), Wallet(a.wallet)
    leer = [t for t in ch.token_accounts(w.pubkey) if t["raw"] == 0]
    for i in range(0, len(leer), 8):
        ixs = [close_ix(t["account"], w.pubkey, t["program"]) for t in leer[i:i + 8]]
        sig = ch.send(w.legacy_tx(ixs, ch.blockhash()))
        print(f"{len(ixs)} leere Token-Konten schließen: {sig} {ch.confirm(sig)}")
    print(f"jetzt {ch.balance(w.pubkey) / 1e9:.6f} SOL")


def verkaufen(a: argparse.Namespace) -> None:
    """Alle Token-Bestände in SOL tauschen (z. B. vor dem Zurückschicken)."""
    ch, w = Chain(), Wallet(a.wallet)
    for t in ch.token_accounts(w.pubkey):
        if t["raw"] > 0:
            r = swap(ch, w, t["mint"], SOL, t["raw"], SLIP_SELL_MAX)
            print(f"{t['mint'][:8]} verkaufen:", r and (r["ok"], r["sig"], r["err"]))
    print(f"jetzt {ch.balance(w.pubkey) / 1e9:.6f} SOL")


def ata_of(owner: str, mint: str, prog: str = TOKEN_PROGS[0]) -> str:
    from solders.pubkey import Pubkey
    return str(Pubkey.find_program_address([bytes(Pubkey.from_string(owner)), bytes(Pubkey.from_string(prog)),
                                            bytes(Pubkey.from_string(mint))], Pubkey.from_string(ATA_PROG))[0])


def usdc_transfer_ixs(src_owner: str, dest_owner: str, amount: int, create_dest: bool) -> list:
    """USDC von unserem Token-Konto an das (ggf. neu angelegte) Token-Konto des Empfängers."""
    from solders.instruction import AccountMeta, Instruction
    from solders.pubkey import Pubkey
    P = Pubkey.from_string
    tok, mint = P(TOKEN_PROGS[0]), P(USDC)
    src, dest = P(ata_of(src_owner, USDC)), P(ata_of(dest_owner, USDC))
    ixs = []
    if create_dest:                                   # CreateIdempotent des ATA-Programms
        ixs.append(Instruction(P(ATA_PROG), bytes([1]), [
            AccountMeta(P(src_owner), True, True), AccountMeta(dest, False, True), AccountMeta(P(dest_owner), False, False),
            AccountMeta(mint, False, False), AccountMeta(P("11111111111111111111111111111111"), False, False),
            AccountMeta(tok, False, False)]))
    ixs.append(Instruction(tok, bytes([12]) + amount.to_bytes(8, "little") + bytes([6]), [
        AccountMeta(src, False, True), AccountMeta(mint, False, False), AccountMeta(dest, False, True),
        AccountMeta(P(src_owner), True, False)]))
    return ixs


def zurueck(a: argparse.Namespace) -> None:
    """Guthaben an den Nutzer zurück. --als usdc (Standard): SOL über Jupiter Ultra in USDC tauschen und die USDC
    schicken, danach das leere USDC-Konto schließen und den SOL-Rest hinterher. --simulieren: nur prüfen."""
    from solders.pubkey import Pubkey
    from solders.system_program import TransferParams, transfer
    ch, w = Chain(), Wallet(a.wallet)
    if a.als == "usdc":
        bal = ch.balance(w.pubkey)
        if not a.simulieren and bal > 3_000_000:
            r = ultra_swap(w, SOL, USDC, bal - 3_000_000)          # 0,003 SOL bleiben für Gebühren
            print("SOL → USDC:", r["ok"], r.get("sig"), r.get("err"))
            time.sleep(3)
        usdc = ch.token_raw(w.pubkey, USDC)
        dest_ata = ata_of(a.an, USDC)
        dest_exists = ch.token_balance(a.an, USDC)[1] is not None
        print(f"USDC {usdc / 1e6:.6f} an {a.an} (Token-Konto {dest_ata}, {'vorhanden' if dest_exists else 'wird angelegt'})")
        tx = w.legacy_tx(usdc_transfer_ixs(w.pubkey, a.an, usdc, not dest_exists), ch.blockhash())
        if a.simulieren:
            sim = ch.call("simulateTransaction", [base64.b64encode(tx).decode(), {"encoding": "base64", "sigVerify": True}])
            print("Simulation:", sim["value"].get("err"), (sim["value"].get("logs") or [])[-3:])
            return
        if usdc > 0:
            sig = ch.send(tx)
            print(f"USDC gesendet: {sig} {ch.confirm(sig)}")
            time.sleep(2)
        aufraeumen(a)
    bal = ch.balance(w.pubkey)
    lam = bal - 5_000                     # Netzgebühr bleibt zurück, danach ist das Wallet leer
    if lam <= 0 or a.simulieren:
        print(f"SOL-Rest {bal / 1e9:.6f}" + (" (Simulation, nichts gesendet)" if a.simulieren else ", nichts zu senden"))
        return
    ix = transfer(TransferParams(from_pubkey=w.kp.pubkey(), to_pubkey=Pubkey.from_string(a.an), lamports=lam))
    sig = ch.send(w.legacy_tx([ix], ch.blockhash()))
    print(f"{lam / 1e9:.6f} SOL an {a.an}: {sig} {ch.confirm(sig)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("modus", choices=["handeln", "status", "testtausch", "verkaufen", "aufraeumen", "zurueck"])
    ap.add_argument("--wallet", required=True)
    ap.add_argument("--kol")
    ap.add_argument("--papiertest")
    ap.add_argument("--schnell")
    ap.add_argument("--bis", type=float, default=0)
    ap.add_argument("--kauf-bis", dest="kauf_bis", type=float, default=0)
    ap.add_argument("--stopp", type=float, default=15.0)
    ap.add_argument("--minuten", type=float, default=115)
    ap.add_argument("--trocken", action="store_true")
    ap.add_argument("--an")
    ap.add_argument("--als", choices=["usdc", "sol"], default="usdc")
    ap.add_argument("--simulieren", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.folder, exist_ok=True)
    {"handeln": lambda: Echt(a).run(), "status": lambda: status(a), "testtausch": lambda: testtausch(a),
     "verkaufen": lambda: verkaufen(a), "aufraeumen": lambda: aufraeumen(a), "zurueck": lambda: zurueck(a)}[a.modus]()


if __name__ == "__main__":
    main()
