"""Kommandozeile.

  python -m memetracker scan                 einmal scannen, Signale anzeigen
  python -m memetracker watch                dauerhaft scannen (+ Telegram-Alarme, HTML-Dashboard)
  python -m memetracker check <ADRESSE>      einen bestimmten Token komplett prüfen
  python -m memetracker bilanz               wie haben sich frühere Signale entwickelt?
  python -m memetracker telegram-test        Test-Nachricht an Telegram schicken
"""
from __future__ import annotations

import argparse
import statistics
import sys
import time
from typing import Any, Dict, List

from . import __version__
from .alerts import AlertState, log_signal, read_log, send_telegram, telegram_text
from .config import CHAINS, load_config
from .models import SIGNAL_LABELS, signal_rank
from .output import make_colors, pct, price, print_details, print_stats, print_table, write_html, write_json
from .scanner import Scanner, ScanResult

DISCLAIMER = ("Hinweis: Keine Anlageberatung. Signale bewerten Momentum + technische Sicherheit, "
              "sie sagen keine Kurse voraus. Meme-Coins können jederzeit 90 %+ verlieren.")


def _progress(c):
    return lambda msg: print(c(f"… {msg}", "90"), flush=True)


def _handle_signals(result: ScanResult, cfg: Dict[str, Any], state: AlertState, scanner: Scanner,
                    telegram: bool, c) -> None:
    """Neue Kaufsignale ins Logbuch schreiben und optional per Telegram melden."""
    min_rank = signal_rank(cfg["alert_min_signal"])
    tg = cfg["telegram"]
    for ev in result.evaluations:
        if signal_rank(ev.signal) < min_rank:
            continue
        if not state.should_alert(ev.market.key, ev.signal, cfg["alert_cooldown_hours"]):
            continue
        log_signal(cfg["signal_log"], ev)
        if telegram:
            err = send_telegram(scanner.http, tg["bot_token"], tg["chat_id"], telegram_text(ev))
            if err:
                print(c(f"Telegram-Fehler: {err}", "91"))
            else:
                print(c(f"→ Telegram-Alarm gesendet: ${ev.market.symbol}", "92"))
        state.mark(ev.market.key, ev.signal)
    state.save()


def cmd_scan(args, cfg) -> int:
    c = make_colors()
    scanner = Scanner(cfg)
    result = scanner.scan(progress=None if args.leise else _progress(c))
    print()
    print_stats(result.stats, c)
    print()
    print_table(result.evaluations, c, show_all=args.alle, limit=args.limit)
    if args.details:
        for ev in [e for e in result.evaluations if signal_rank(e.signal) >= signal_rank("BUY")][:args.limit]:
            print_details(ev, c)
    html_path = args.html or cfg["html_report"]
    if html_path:
        write_html(html_path, result.evaluations, result.stats)
        print(c(f"\nDashboard gespeichert: {html_path}", "90"))
    if args.json:
        write_json(args.json, result.evaluations, result.stats)
        print(c(f"JSON gespeichert: {args.json}", "90"))
    tg_ready = bool(cfg["telegram"]["bot_token"] and cfg["telegram"]["chat_id"])
    _handle_signals(result, cfg, AlertState(cfg["state_file"]), scanner, args.telegram and tg_ready, c)
    print(c("\n" + DISCLAIMER, "90"))
    return 0


def cmd_watch(args, cfg) -> int:
    c = make_colors()
    scanner = Scanner(cfg)
    state = AlertState(cfg["state_file"])
    interval = max(30, args.intervall or cfg["watch_interval_seconds"])
    tg = cfg["telegram"]
    telegram = bool(tg["bot_token"] and tg["chat_id"]) and not args.ohne_telegram
    print(c(f"Watch-Modus: Scan alle {interval} s · Chains: "
            f"{', '.join(CHAINS[ch]['label'] for ch in cfg['chains'])} · "
            f"Telegram: {'an' if telegram else 'aus'} · Dashboard: {cfg['html_report']}", "1"))
    print(c("Beenden mit Strg+C.\n" + DISCLAIMER, "90"))
    try:
        while True:
            started = time.time()
            try:
                result = scanner.scan(progress=None)
            except Exception as exc:  # Netzwerkprobleme dürfen den Bot nicht beenden
                print(c(f"[{time.strftime('%H:%M:%S')}] Scan fehlgeschlagen: {exc}", "91"))
                time.sleep(interval)
                continue
            print(c(f"\n━━━ {time.strftime('%d.%m.%Y %H:%M:%S')} ━━━", "1"))
            print_stats(result.stats, c)
            print_table(result.evaluations, c, show_all=False, limit=args.limit)
            if cfg["html_report"]:
                write_html(cfg["html_report"], result.evaluations, result.stats, refresh_seconds=interval)
            _handle_signals(result, cfg, state, scanner, telegram, c)
            time.sleep(max(5, interval - (time.time() - started)))
    except KeyboardInterrupt:
        print(c("\nBeendet.", "90"))
    return 0


def cmd_check(args, cfg) -> int:
    c = make_colors()
    scanner = Scanner(cfg)
    print(c(f"… prüfe {args.adresse}", "90"))
    ev = scanner.check(args.adresse, args.chain)
    if ev is None:
        print(c("Kein Handelspaar für diese Adresse gefunden (DexScreener). "
                "Stimmt die Adresse? Bei EVM ggf. --chain base|bsc|monad angeben.", "91"))
        return 1
    print_details(ev, c)
    print(c("\n" + DISCLAIMER, "90"))
    return 0


def cmd_bilanz(args, cfg) -> int:
    c = make_colors()
    rows = read_log(cfg["signal_log"])
    first: Dict[str, Dict[str, str]] = {}
    for row in rows:
        if row.get("signal") in ("BUY", "STRONG_BUY"):
            first.setdefault(f"{row['chain']}:{row['adresse']}", row)
    if not first:
        print(c(f"Noch keine Kaufsignale im Logbuch ({cfg['signal_log']}). Erst `scan` oder `watch` laufen lassen.", "93"))
        return 0
    scanner = Scanner(cfg)
    by_chain: Dict[str, List[str]] = {}
    for row in first.values():
        by_chain.setdefault(row["chain"], []).append(row["adresse"])
    now: Dict[str, Any] = {}
    for chain, addrs in by_chain.items():
        if chain not in CHAINS:
            continue
        for market in scanner.dex.best_markets(chain, addrs).values():
            now[market.key.lower()] = market

    print(c(f"{'ZEIT':<17} {'TOKEN':<12} {'CHAIN':<9} {'SIGNAL':<19} {'PREIS DAMALS':>14} {'JETZT':>14} {'ÄNDERUNG':>9}", "1"))
    changes: List[float] = []
    for key, row in sorted(first.items(), key=lambda kv: kv[1]["zeit"], reverse=True)[: args.limit]:
        then = float(row["preis_usd"]) if row.get("preis_usd") else None
        market = now.get(key.lower())
        current = market.price_usd if market else None
        change = (current / then - 1) * 100 if then and current else None
        if market is not None and (market.liquidity_usd or 0) < 1000 and not market.is_bonding_curve:
            change = -100.0  # Liquidität weg -> praktisch Totalverlust
        if change is not None:
            changes.append(change)
        col = "92" if (change or 0) > 0 else "91"
        shown = c(f"{pct(change) if change is not None else 'keine Daten':>9}", col)
        label = SIGNAL_LABELS.get(row["signal"], row["signal"])
        print(f"{row['zeit'][:16]:<17} {('$' + row['symbol'])[:12]:<12} {CHAINS.get(row['chain'], {}).get('label', row['chain'])[:9]:<9} "
              f"{label:<19} {price(then):>14} {price(current):>14} {shown}")
    if changes:
        wins = sum(1 for x in changes if x > 0)
        print()
        print(c(f"{len(changes)} Signale · Trefferquote {wins / len(changes) * 100:.0f} % im Plus · "
                f"Ø {statistics.mean(changes):+.1f} % · Median {statistics.median(changes):+.1f} % · "
                f"≥ +50 %: {sum(1 for x in changes if x >= 50)} · ≤ −50 %: {sum(1 for x in changes if x <= -50)}", "1"))
        print(c("Gemessen: Preis beim Signal vs. jetzt (ohne Gebühren/Slippage, ohne Zwischenhochs).", "90"))
    return 0


def cmd_telegram_test(args, cfg) -> int:
    c = make_colors()
    tg = cfg["telegram"]
    if not (tg["bot_token"] and tg["chat_id"]):
        print(c("TELEGRAM_BOT_TOKEN und TELEGRAM_CHAT_ID sind nicht gesetzt (siehe README).", "91"))
        return 1
    err = send_telegram(Scanner(cfg).http, tg["bot_token"], tg["chat_id"],
                        "✅ Meme-Coin-Tracker ist verbunden. Hier kommen ab jetzt die Kaufsignale an.")
    print(c("Gesendet ✓" if not err else f"Fehler: {err}", "92" if not err else "91"))
    return 0 if not err else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="memetracker", description="Meme-Coin-Tracker mit Kaufsignalen (für Fomo).")
    p.add_argument("--config", help="Pfad zur config.json (Standard: ./config.json, falls vorhanden)")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("scan", help="einmal scannen")
    s.add_argument("--alle", action="store_true", help="auch neutrale/gemiedene Tokens zeigen")
    s.add_argument("--details", action="store_true", help="Detailbericht für jedes Kaufsignal")
    s.add_argument("--limit", type=int, default=25)
    s.add_argument("--html", help="Pfad für das HTML-Dashboard")
    s.add_argument("--json", help="Ergebnis zusätzlich als JSON speichern")
    s.add_argument("--telegram", action="store_true", help="neue Kaufsignale per Telegram senden")
    s.add_argument("--leise", action="store_true", help="keine Fortschrittsmeldungen")

    w = sub.add_parser("watch", help="dauerhaft scannen")
    w.add_argument("--intervall", type=int, help="Sekunden zwischen Scans (min. 30)")
    w.add_argument("--limit", type=int, default=10)
    w.add_argument("--ohne-telegram", action="store_true")

    ch = sub.add_parser("check", help="einen Token prüfen")
    ch.add_argument("adresse")
    ch.add_argument("--chain", choices=sorted(CHAINS))

    b = sub.add_parser("bilanz", help="Entwicklung früherer Signale")
    b.add_argument("--limit", type=int, default=50)

    sub.add_parser("telegram-test", help="Telegram-Verbindung testen")
    return p


def main(argv: List[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(errors="replace")  # Emojis auf alten Windows-Konsolen nicht crashen lassen
    except (AttributeError, ValueError):
        pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as exc:
        print(f"Konfigurationsfehler: {exc}")
        return 2
    if args.cmd is None:
        args = parser.parse_args(list(argv if argv is not None else sys.argv[1:]) + ["scan"])
    handlers = {"scan": cmd_scan, "watch": cmd_watch, "check": cmd_check, "bilanz": cmd_bilanz,
                "telegram-test": cmd_telegram_test}
    return handlers[args.cmd](args, cfg)


if __name__ == "__main__":
    sys.exit(main())
