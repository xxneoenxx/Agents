"""Kommandozeile.

  python -m memetracker scan                 einmal scannen, Signale anzeigen
  python -m memetracker watch                dauerhaft scannen (+ Telegram-Alarme, HTML-Dashboard)
  python -m memetracker check <ADRESSE>      einen bestimmten Token komplett prüfen
  python -m memetracker bilanz               wie haben sich frühere Signale entwickelt?
  python -m memetracker telegram-test        Test-Nachricht an Telegram schicken
  python -m memetracker server               iPhone-App + Push-Benachrichtigungen (siehe README)
  python -m memetracker link                 iPhone-Link + QR-Code anzeigen
"""
from __future__ import annotations

import argparse
import sys
import threading
import os
import time
from typing import Any, Dict, List

from . import __version__
from .alerts import AlertState, TargetWatch, compute_bilanz, dispatch_signals, dispatch_targets, send_telegram
from .news import NewsTracker, dispatch_news, topic_line, update_news
from .config import CHAINS, load_config
from .models import SIGNAL_LABELS, signal_rank
from .output import make_colors, pct, price, print_details, print_stats, print_table, write_html, write_json
from .scanner import Scanner, ScanResult

DISCLAIMER = ("Hinweis: Keine Anlageberatung. Signale bewerten Sicherheit, Momentum und Aufmerksamkeit, "
              "sie sagen keine Kurse voraus. Meme-Coins können jederzeit 90 %+ verlieren.")


def _progress(c):
    return lambda msg: print(c(f"… {msg}", "90"), flush=True)


def _handle_signals(result: ScanResult, cfg: Dict[str, Any], state: AlertState, scanner: Scanner,
                    telegram: bool, c, watch: "TargetWatch | None" = None, news: "NewsTracker | None" = None) -> None:
    """Neue Kaufsignale ins Logbuch schreiben und optional per Telegram melden; Ausstiege und News-Themen melden."""
    say = lambda msg, err: print(c(msg, "91" if err else "92"))  # noqa: E731
    sent = dispatch_signals(result.evaluations, cfg, state, scanner.http, telegram=telegram, say=say)
    if watch is not None:
        dispatch_targets(watch, scanner.dex, cfg, scanner.http, telegram=telegram, say=say)
        watch.add(sent)
    if news is not None:
        dispatch_news(news, cfg, scanner.http, telegram=telegram, say=say)


def _news_for(cfg: Dict[str, Any], scanner: Scanner, result: ScanResult, c, quiet: bool = False) -> "NewsTracker":
    news = NewsTracker(cfg, scanner.http)
    if news.enabled:
        update_news(news, result, (lambda msg, err: None) if quiet else (lambda msg, err: print(c(msg, "91" if err else "90"))))
    return news


def cmd_scan(args, cfg) -> int:
    c = make_colors()
    scanner = Scanner(cfg)
    result = scanner.scan(progress=None if args.leise else _progress(c))
    news = None if args.ohne_news else _news_for(cfg, scanner, result, c, quiet=args.leise)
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
    _handle_signals(result, cfg, AlertState(cfg["state_file"]), scanner, args.telegram and tg_ready, c, news=news)
    print(c("\n" + DISCLAIMER, "90"))
    return 0


def cmd_watch(args, cfg) -> int:
    c = make_colors()
    scanner = Scanner(cfg)
    state = AlertState(cfg["state_file"])
    watch = TargetWatch(cfg.get("trade_plan"))
    news = NewsTracker(cfg, scanner.http)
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
            update_news(news, result, lambda msg, err: print(c(msg, "91" if err else "90")))
            print(c(f"\n━━━ {time.strftime('%d.%m.%Y %H:%M:%S')} ━━━", "1"))
            print_stats(result.stats, c)
            print_table(result.evaluations, c, show_all=False, limit=args.limit)
            if cfg["html_report"]:
                write_html(cfg["html_report"], result.evaluations, result.stats, refresh_seconds=interval)
            _handle_signals(result, cfg, state, scanner, telegram, c, watch, news)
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


PLAN_EXIT_LABELS = {"ziel": "Ziel", "notbremse": "Notbremse", "zeit": "Zeit um", "rug": "Rug"}


def plan_label(plan) -> str:
    if not plan:
        return "–"
    if plan.get("exit") == "laeuft":
        return "läuft noch"
    if plan.get("net_pct") is None:
        return "keine Kurse"
    return f"{PLAN_EXIT_LABELS.get(plan['exit'], plan['exit'])} {pct(plan['net_pct'])}"


def cmd_news(args, cfg) -> int:
    """Aktuelle Meme-Themen in den News; mit --coins zusätzlich ein Scan und passende Coins."""
    c = make_colors()
    scanner = Scanner(cfg)
    news = NewsTracker({**cfg, "news": {**cfg.get("news", {}), "enabled": True}}, scanner.http)
    if args.coins:
        print(c("Scanne Coins für den Abgleich …", "90"))
        result = scanner.scan(progress=None)
        news.observe_coins(list(result.evaluations) + [m for m, _r in result.rejected])
        news.refresh()
        news.annotate(result.evaluations)
    else:
        news.refresh()
    if news.errors:
        print(c("Nicht erreichbar: " + ", ".join(news.errors), "91"))
    print(c("Quellen: " + ", ".join(f"{k} {v}" for k, v in news.source_counts.items()), "90"))
    if not news.topics:
        print(c("Gerade kein Thema mit Meme-Potenzial.", "93"))
        return 0
    for tp in news.topics:
        flag = c(" 🔥 hochkochend", "93") if tp["fresh"] else ""
        print(c(f"\n{tp['score']:3d}  {tp['label']}", "1") + flag)
        print(c(f"     {topic_line(tp)}", "90"))
        for ex in tp["examples"][:2]:
            print(f"     • {ex['title'][:110]} ({ex['source']})")
        if tp["coins"]:
            print(c("     Coins: " + ", ".join(f"${x['symbol']} ({SIGNAL_LABELS.get(x['signal'], x['signal'])})"
                                         for x in tp["coins"]), "92"))
    print(c("\nKein Kaufsignal: Zu heißen Themen starten auch viele Nachahmer- und Betrugs-Coins.", "90"))
    return 0


def cmd_wallets(args, cfg) -> int:
    """Was der Wallet-Radar bisher gelernt hat."""
    from .wallets import WalletBook, wallet_stats_text
    c = make_colors()
    book = WalletBook(cfg, cfg.get("wallets_file") or "")
    print(c(wallet_stats_text(book), "1"))
    scored = [book.score(w) for w in book.stats]
    smart = sorted((s for s in scored if s and book.is_smart(s["wallet"])), key=lambda s: (-s["win_rate"], -s["n"]))
    if not smart:
        print(c("Noch keine Smart-Money-Wallets: Der Radar lernt, solange der Server oder ein Papiertest läuft.", "93"))
        return 0
    print(c(f"\n{'WALLET':<14} {'KÄUFE':>6} {'TREFFER':>8} {'Ø 30 MIN':>9}", "1"))
    for s_ in smart[: args.limit]:
        print(f"{s_['wallet'][:6]}…{s_['wallet'][-4:]:<7} {s_['n']:>6} {s_['win_rate'] * 100:>7.0f}% {s_['avg'] * 100:>+8.1f}%")
    return 0


def cmd_lerncheck(args, cfg) -> int:
    """Aktuelle Regel gegen Kandidaten auf den Lerndaten (oder einem Papiertest-Ordner) vergleichen."""
    from .analysis import rule_check, rule_check_text
    c = make_colors()
    root = args.ordner or (cfg.get("learning") or {}).get("dir") or "lerndaten"
    if not os.path.isdir(root):
        print(c(f"Keine Lerndaten in {root}. Der Server sammelt sie, solange er läuft.", "93"))
        return 0
    print(rule_check_text(rule_check(root, days=args.tage)))
    from .analysis import read_learning_log
    log = [r for r in read_learning_log(os.path.join(root, "lernprotokoll.csv")) if r.get("art") in ("regel", "nachweis")]
    if log:
        print()
        print(c("Verlauf (Lernprotokoll, je Abend):", "1"))
        for d in sorted({r["datum"] for r in log})[-14:]:
            bits = [f"{r['name']} {r['anzahl']} Trades" + (f", Ø {float(r['wert_pct']):+.1f} %" if r["wert_pct"] else "")
                    for r in log if r["datum"] == d]
            print(f"  {d}: " + " · ".join(bits).replace(".", ","))
    return 0


def cmd_bilanz(args, cfg) -> int:
    c = make_colors()
    scanner = Scanner(cfg)
    data = compute_bilanz(cfg, scanner.dex, limit=args.limit, gecko=scanner.gecko, max_new=args.limit)
    if not data["rows"]:
        print(c(f"Noch keine Kaufsignale im Logbuch ({cfg['signal_log']}). Erst `scan` oder `watch` laufen lassen.", "93"))
        return 0
    print(c(f"{'ZEIT':<17} {'TOKEN':<12} {'CHAIN':<9} {'SIGNAL':<19} {'PREIS DAMALS':>14} {'JETZT':>14} {'ÄNDERUNG':>9}"
            f"  {'NACH PLAN (netto)':<22}", "1"))
    for row in data["rows"]:
        change = row["change_pct"]
        shown = c(f"{pct(change) if change is not None else 'keine Daten':>9}", "92" if (change or 0) > 0 else "91")
        print(f"{row['time'][:16]:<17} {('$' + row['symbol'])[:12]:<12} {row['chain_label'][:9]:<9} "
              f"{SIGNAL_LABELS.get(row['signal'], row['signal']):<19} {price(row['price_then']):>14} "
              f"{price(row['price_now']):>14} {shown}  {plan_label(row.get('plan'))}")
    s = data["summary"]
    if s:
        print()
        print(c(f"{s['count']} Signale · Trefferquote {s['win_rate']:.0f} % im Plus · Ø {s['avg']:+.1f} % · "
                f"Median {s['median']:+.1f} % · ≥ +50 %: {s['big_wins']} · ≤ −50 %: {s['big_losses']}", "1"))
        print(c("Gemessen: Preis beim Signal vs. jetzt (ohne Gebühren/Slippage, ohne Zwischenhochs).", "90"))
    p = data.get("plan_summary")
    if p:
        print(c(f"Nach Handelsplan (Kauf 60 s nach dem Signal, Ziel/Notbremse/Zeit, mit Fomo-Gebühr): {p['count']} Trades · "
                f"Ø {p['avg_net']:+.1f} % · {p['win_rate']:.0f} % im Plus · Ziel {p['targets']} · Notbremse {p['stops']} · "
                f"Rug {p['rugs']} · Zeit {p['timeouts']} · mit {p['stake_eur']:g} € je Trade: {p['eur']:+.2f} €", "1"))
    total = data.get("plan_all")
    if total and total["count"] != (p or {}).get("count"):
        print(c(f"Seit Beginn nach Plan: {total['count']} Trades · Ø {total['avg_net']:+.1f} % · "
                f"{total['win_rate']:.0f} % im Plus · mit {total['stake_eur']:g} € je Trade: {total['eur']:+.2f} €", "1"))
    if total:
        print(c(f"Nachweis: {total['count']} von rund 370 Trades, die einen Vorteil von +3 % je Trade sicher zeigen würden.",
                "90"))
    return 0


def cmd_server(args, cfg) -> int:
    from . import webpush
    from .server import AppContext, PushManager, create_server, load_secrets, scan_loop
    from .tunnel import print_qr, setup_funnel, tailscale_url

    c = make_colors()
    srv = cfg["server"]
    host = args.host or srv["host"]
    port = args.port or srv["port"]
    interval = max(30, args.intervall or cfg["watch_interval_seconds"])
    tg = cfg["telegram"]
    telegram = bool(tg["bot_token"] and tg["chat_id"]) and not args.ohne_telegram

    secret = load_secrets(cfg["server_secrets"])
    scanner = Scanner(cfg)
    push = PushManager(cfg, secret)
    ctx = AppContext(cfg, scanner, push, secret["access_key"], interval)
    from .papertrader import PaperTrader
    ctx.paper = PaperTrader(cfg)
    try:
        httpd = create_server(ctx, host, port)
    except OSError as exc:
        print(c(f"Server konnte nicht starten ({host}:{port}): {exc}", "91"))
        return 1

    key = secret["access_key"]
    say = lambda msg, err: print(c(msg, "91" if err else "92"))  # noqa: E731
    public = (args.public_url or srv.get("public_url") or "").rstrip("/")
    if args.tailscale and not public:
        public = setup_funnel(port, say) or ""
    if not public:
        public = tailscale_url() or ""  # Funnel läuft evtl. schon dauerhaft (z. B. als Dienst eingerichtet)
    push.public_url = public  # Absender für Apple, falls server.push_contact nur der Platzhalter ist
    print(c("Meme Radar – Server läuft", "1;92"))
    print(f"  Zugangsschlüssel:  {c(key, '1;36')}")
    print(f"  Lokal öffnen:      http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}/?key={key}")
    if public:
        link = f"{public}/?key={key}"
        print(f"  iPhone-Link:       {c(link, '1;36')}")
        print(c("\n  Mit der iPhone-Kamera scannen, in Safari öffnen, dann Teilen → „Zum Home-Bildschirm“:", "1"))
        if not print_qr(link):
            print(c("  (QR-Code: `pip install qrcode` – oder den Link oben aufs iPhone schicken)", "90"))
        print()
    else:
        print(c("  Für das iPhone brauchst du eine HTTPS-Adresse (README: „iPhone-App“, z. B. Tailscale Funnel).", "93"))
    if push.available:
        print(f"  Push:              aktiv · {len(push.subs)} Gerät(e) angemeldet")
    else:
        print(c(f"  Push:              nicht verfügbar – {webpush.IMPORT_ERROR}", "91"))
    print(f"  Scan alle {interval} s · Telegram: {'an' if telegram else 'aus'} · Beenden mit Strg+C")
    print(c(DISCLAIMER, "90"))

    def on_result(result: ScanResult) -> None:
        print(c(f"\n━━━ {time.strftime('%d.%m.%Y %H:%M:%S')} ━━━", "1"))
        print_stats(result.stats, c)
        print_table(result.evaluations, c, show_all=False, limit=args.limit)

    if ctx.paper.start():
        print(f"  Auto-Trader:       läuft (Papier, kein echtes Geld) · Daten in {ctx.paper.folder}")
    loop = threading.Thread(target=scan_loop, daemon=True, args=(ctx, telegram, on_result, say))
    loop.start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print(c("\nBeendet.", "90"))
    finally:
        ctx.stop.set()
        ctx.paper.stop()
        httpd.server_close()
    return 0


def cmd_link(args, cfg) -> int:
    """Zeigt Zugangsschlüssel, iPhone-Link und QR-Code – praktisch, wenn der Server im Hintergrund läuft."""
    from .server import load_secrets
    from .tunnel import print_qr, tailscale_url

    c = make_colors()
    key = load_secrets(cfg["server_secrets"])["access_key"]
    port = cfg["server"]["port"]
    public = (cfg["server"].get("public_url") or "").rstrip("/") or tailscale_url()
    print(f"Zugangsschlüssel:  {c(key, '1;36')}")
    print(f"Am Laptop:         http://localhost:{port}/?key={key}")
    if not public:
        print(c("Keine HTTPS-Adresse gefunden. Läuft Tailscale (angemeldet) bzw. ist server.public_url gesetzt?", "93"))
        return 1
    link = f"{public}/?key={key}"
    print(f"iPhone-Link:       {c(link, '1;36')}")
    print(c("\nMit der iPhone-Kamera scannen, in Safari öffnen, dann Teilen → „Zum Home-Bildschirm“:", "1"))
    if not print_qr(link):
        print(c("(QR-Code: `pip install qrcode`)", "90"))
    return 0


def cmd_papiertest(args, cfg) -> int:
    from .forwardtest import Collector

    if args.breit:  # für die Suche nach dem frühesten Einstieg: auch sehr junge/kleine Coins erfassen
        cfg["filters"].update({"min_liquidity_usd": 5000, "min_mcap_usd": 10000, "min_age_minutes": 3,
                               "min_volume_h1_usd": 2000, "min_txns_h1": 20})
        cfg["max_safety_checks"] = 40
    print(f"Papiertest: {args.minuten} min · Scan alle {args.intervall} s · Kurse alle 30 s · Ordner {args.ordner}")
    Collector(cfg, args.ordner, scan_interval=args.intervall, say=lambda m: print(m, flush=True)).run(args.minuten * 60)
    return 0


def cmd_auswertung(args, cfg) -> int:
    import json as _json
    from .analysis import report

    split = None
    if args.split:
        import datetime as _dt
        hh, mm = (int(x) for x in args.split.split(":"))
        today = _dt.datetime.now().replace(hour=hh, minute=mm, second=0, microsecond=0)
        split = today.timestamp()
    text, result = report(args.ordner, cost=args.kosten / 100, delay=args.verzoegerung, train_until=split,
                          rule_file=args.regel, budget=args.budget,
                          fee=args.gebuehr / 100 if args.gebuehr is not None else None, days=args.tage or None)
    print(text)
    if args.bericht:
        with open(args.bericht, "w", encoding="utf-8") as fh:
            fh.write(text)
        with open(args.bericht.rsplit(".", 1)[0] + ".json", "w", encoding="utf-8") as fh:
            _json.dump(result, fh, ensure_ascii=False, indent=1, default=str)
        print(f"\nBericht gespeichert: {args.bericht}")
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
    s.add_argument("--ohne-news", action="store_true", help="ohne News-Radar (etwas schneller)")

    w = sub.add_parser("watch", help="dauerhaft scannen")
    w.add_argument("--intervall", type=int, help="Sekunden zwischen Scans (min. 30)")
    w.add_argument("--limit", type=int, default=10)
    w.add_argument("--ohne-telegram", action="store_true")

    ch = sub.add_parser("check", help="einen Token prüfen")
    ch.add_argument("adresse")
    ch.add_argument("--chain", choices=sorted(CHAINS))

    nw = sub.add_parser("news", help="Meme-Themen in den News (Google News, Krypto-News, Wikipedia, CoinGecko)")
    nw.add_argument("--coins", action="store_true", help="zusätzlich scannen und passende Coins zeigen")

    wl = sub.add_parser("wallets", help="Was der Wallet-Radar gelernt hat (Smart-Money-Wallets)")
    wl.add_argument("--limit", type=int, default=20)

    lc = sub.add_parser("lerncheck", help="Aktuelle Regel gegen Kandidaten auf den Lerndaten prüfen")
    lc.add_argument("--ordner", help="Lerndaten- oder Papiertest-Ordner (Standard: lerndaten)")
    lc.add_argument("--tage", type=int, default=14)

    b = sub.add_parser("bilanz", help="Entwicklung früherer Signale")
    b.add_argument("--limit", type=int, default=50)

    sub.add_parser("telegram-test", help="Telegram-Verbindung testen")
    sub.add_parser("link", help="iPhone-Link + QR-Code anzeigen (z. B. wenn der Server im Hintergrund läuft)")

    pt = sub.add_parser("papiertest", help="Live-Papiertest: Signale sammeln und Kurse danach verfolgen")
    pt.add_argument("--minuten", type=int, default=120)
    pt.add_argument("--intervall", type=int, default=30, help="Sekunden zwischen Scans")
    pt.add_argument("--ordner", default="papiertest")
    pt.add_argument("--breit", action="store_true", help="auch sehr junge/kleine Coins erfassen")

    aw = sub.add_parser("auswertung", help="Papiertest auswerten und bessere Regeln suchen")
    aw.add_argument("--ordner", default="papiertest")
    aw.add_argument("--kosten", type=float, default=5.2,
                    help="Kosten pro Trade in %% (Fomo-Gebühr + Pool-Gebühr + Slippage; 5,2 = bei 15 € Einsatz)")
    aw.add_argument("--verzoegerung", type=float, default=60, help="Sekunden zwischen Signal und Einstieg")
    aw.add_argument("--split", help="Uhrzeit HH:MM: Regel-Suche nur davor, danach wird getestet")
    aw.add_argument("--regel", help="JSON mit Start-Regel (z. B. aus einer früheren Auswertung)")
    aw.add_argument("--bericht", help="Bericht als Markdown speichern")
    aw.add_argument("--budget", type=float, default=100.0, help="Startbudget in Euro")
    aw.add_argument("--gebuehr", type=float, default=None,
                    help="fester Gebührensatz pro Kauf/Verkauf in %% (Standard: Fomo-Staffel nach Ordergröße)")
    aw.add_argument("--tage", type=int, default=7,
                    help="bei Lerndaten (Ordner mit Tagesordnern): nur die letzten N Tage (0 = alle, braucht viel "
                         "Arbeitsspeicher)")

    sv = sub.add_parser("server", help="iPhone-App + Push-Benachrichtigungen")
    sv.add_argument("--host", help="Standard: 127.0.0.1 (0.0.0.0 = im WLAN erreichbar)")
    sv.add_argument("--port", type=int, help="Standard: 8080")
    sv.add_argument("--public-url", help="HTTPS-Adresse, unter der die App erreichbar ist (für den Link)")
    sv.add_argument("--tailscale", action="store_true",
                    help="HTTPS-Adresse automatisch per Tailscale Funnel einrichten und QR-Code anzeigen")
    sv.add_argument("--intervall", type=int, help="Sekunden zwischen Scans (min. 30)")
    sv.add_argument("--limit", type=int, default=10)
    sv.add_argument("--ohne-telegram", action="store_true")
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
    handlers = {"scan": cmd_scan, "watch": cmd_watch, "check": cmd_check, "bilanz": cmd_bilanz, "news": cmd_news, "wallets": cmd_wallets, "lerncheck": cmd_lerncheck,
                "telegram-test": cmd_telegram_test, "server": cmd_server, "link": cmd_link,
                "papiertest": cmd_papiertest, "auswertung": cmd_auswertung}
    return handlers[args.cmd](args, cfg)


if __name__ == "__main__":
    sys.exit(main())
