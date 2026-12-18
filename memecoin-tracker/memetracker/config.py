"""Einstellungen des Trackers.

Alle Werte lassen sich in einer ``config.json`` überschreiben (siehe
``config.example.json``). Nicht gesetzte Werte nehmen die Defaults von hier.
"""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict

# Chains, die die Fomo-App unterstützt (Stand Ende 2026: Solana, Base, BNB, Monad).
# - dexscreener / gecko: Chain-IDs der jeweiligen API
# - kind: "solana" -> RugCheck (+GoPlus als Fallback), "evm" -> GoPlus + Honeypot.is
CHAINS: Dict[str, Dict[str, Any]] = {
    "solana": {"label": "Solana", "dexscreener": "solana", "gecko": "solana", "kind": "solana"},
    "base": {"label": "Base", "dexscreener": "base", "gecko": "base", "kind": "evm",
             "evm_id": 8453, "honeypot": True},
    "bsc": {"label": "BNB Chain", "dexscreener": "bsc", "gecko": "bsc", "kind": "evm",
            "evm_id": 56, "honeypot": True},
    "monad": {"label": "Monad", "dexscreener": "monad", "gecko": "monad", "kind": "evm",
              "evm_id": 143, "honeypot": False},
    "ethereum": {"label": "Ethereum", "dexscreener": "ethereum", "gecko": "eth", "kind": "evm",
                 "evm_id": 1, "honeypot": True},
}

DEFAULTS: Dict[str, Any] = {
    # Welche Chains gescannt werden
    "chains": ["solana", "base", "bsc", "monad"],

    # --- Vorfilter (billig, vor den Sicherheits-Checks) ---
    "filters": {
        "min_liquidity_usd": 10_000,
        "min_mcap_usd": 20_000,
        "max_mcap_usd": 50_000_000,
        "min_age_minutes": 15,
        "max_age_hours": 168,          # 0 = keine Obergrenze
        "min_volume_h1_usd": 5_000,
        "min_txns_h1": 40,
        # Tokens, die noch auf der pump.fun-Bonding-Curve sind (keine echte LP)
        "include_bonding_curve": False,
    },

    # Für welche Chains GeckoTerminals „neue Pools“ abgefragt werden (kostet Zeit wegen Rate-Limit)
    "gecko_new_pool_chains": ["solana"],

    # Wie viele der vielversprechendsten Kandidaten pro Scan tief geprüft werden
    "max_safety_checks": 30,

    # --- Schwellen für die Sicherheitsbewertung ---
    "safety": {
        "max_tax_pct": 10,            # darüber: Ausschluss
        "warn_tax_pct": 5,
        "min_lp_locked_pct": 90,      # darunter: Warnung
        "danger_lp_locked_pct": 50,   # darunter: Gefahr
        "max_single_holder_pct": 10,  # größter Einzel-Wallet (ohne LP/Locker)
        "danger_single_holder_pct": 20,
        "max_top10_pct": 30,
        "danger_top10_pct": 45,
        "danger_insider_pct": 20,     # Insider-/Bundle-Netzwerke halten mehr als x %
        # Verdächtig gleichmäßige Verteilung (größter Wallet < 2 % UND Top-10 < 15 %) bei kleinen Solana-Coins: typisch für
        # Betreiber, die ihren Bestand auf viele Wallets verteilen, damit die Prüfungen grün sind. Papiertest
        # (5 Phasen): 21 % dieser Fälle wurden binnen 30 min ausgeräumt, sonst 1,6 %. None schaltet die Prüfung ab.
        "flat_max_top1_pct": 2.0,
        "flat_max_top10_pct": 15.0,
        "flat_max_mcap_usd": 1_000_000,
        # Rug-Warnzeichen (nur Hinweis in App, Push und Telegram, blockieren nicht). Papiertest: Rug-Rate 9-11 % statt 2 %.
        "warn_buys_per_buyer": 2.8,   # mehr Käufe pro Käufer in 1 h -> Bots
        "warn_buyer_share": 0.6,      # Käufer-Anteil an Käufern+Verkäufern in 1 h
        "warn_turnover_liq": 4.0,     # 1h-Volumen / Liquidität
        "warn_age_minutes": 120,
        "min_holders": 150,
        "young_minutes": 60,          # jünger: Warnung
        "thin_liquidity_usd": 15_000,
        "min_liq_mcap_ratio": 0.03,
        "wash_volume_liq_ratio": 60,  # 24h-Volumen / Liquidität
    },

    # --- Aufmerksamkeit: Kaufsignale nur für Coins, die echte Leute kaufen ---
    "attention": {
        "hard_min_holders": 150,          # darunter: taucht gar nicht als Signal auf (NEUTRAL)
        # Kaufsignal erst ab 1.000 Holdern (vorher 500): Unter 1.000 Holdern folgte im Papiertest in allen 4 Phasen mit
        # Rugs etwa dreimal so oft ein Rug (7,6 % statt 2,7 % binnen 30 min).
        "min_holders": 1000,
        "min_holders_strong": 1500,       # starkes Kaufsignal
        "min_buyers_h1": 100,             # verschiedene Käufer-Wallets in der letzten Stunde
        "min_buyers_h1_strong": 400,
        "min_volume_h24_usd": 100_000,    # echtes Geld, das geflossen ist
        "min_volume_h24_strong_usd": 300_000,
        "min_usd_per_buyer": 25,          # darunter: viele Mini-Käufe = meist Bots
        "min_score": 50,                  # Aufmerksamkeits-Score für Kaufsignal
        "min_score_strong": 70,
    },

    # --- Signal-Schwellen (Stand Papiertest 03.12.2026, siehe PAPIERTEST.md) ---
    "signals": {
        "strong": {"momentum": 75, "safety": 80},
        "buy": {"momentum": 70, "safety": 65},
        "watch": {"momentum": 45, "safety": 50},
        "overheated_h1_pct": 100,     # mehr als +100 % in 1h -> überhitzt, kein Kaufsignal
        "dumping_m5_pct": -5,         # fällt gerade (5 min) -> kein Kaufsignal
        # Jünger als das = Rug-Phase: im Papiertest wurden 2/3 der Coins unter 30 min gerugged,
        # ab 60 min fast keiner mehr
        "min_age_minutes": 60,
        "min_age_minutes_strong": 180,
        # Dünne Pools: im Papiertest die schlimmsten Abstürze, dazu mehr Slippage -> erst ab 25.000 $ Liquidität
        "min_liquidity_usd": 25_000,
        # Token-Steuer (Kauf + Verkauf) kommt zur Fomo-Gebühr dazu. Viele BNB- (40 %) und Base-Coins (17 %) haben
        # eine, z. B. NaiWa am 4.12.: 4 % + 4,1 % – zusammen mit Fomo rund 12 % Kosten pro Trade, mehr als ein Trade im
        # Schnitt bringt. Darüber kein Kaufsignal (None schaltet ab).
        "max_token_tax_pct": 2,
        # Marktampel: Median der 1h-Kursänderung aller etablierten Coins im Scan
        "market": {
            "red_below_h1_pct": -2,       # darunter: rot -> keine Kaufsignale (fallender Meme-Markt)
            "green_from_h1_pct": 0,       # ab hier: grün -> starke Signale möglich
            "min_age_minutes": 60,        # welche Coins zählen: älter als 60 min ...
            "min_liquidity_usd": 10_000,  # ... und genug Liquidität
            "min_markets": 15,            # weniger Coins -> Ampel unbekannt (kein Filter)
        },
    },

    # --- Handelsplan für Kaufsignale (Startbudget 100 €, siehe Papiertest) ---
    "trade_plan": {
        "budget_eur": 100,
        "stake_eur": 15,              # Einsatz pro Trade
        "max_positions": 4,           # höchstens so viele gleichzeitig offen
        # Papiertest: Das Momentum älterer Coins hält nur kurz. 10 min halten war besser als 30 min,
        # und enge Take-Profit/Stop-Loss (+20/+30 %) haben mehr gekostet als gebracht. Der Stop ist nur die Notbremse.
        # Kursziel +50 %: selten erreicht, sichert dann aber Spitzen, die sonst in 10 min wieder abbröckeln
        # (10 h Papiertest, v4: 100 € -> 69,29 € statt 64,32 €). Was darüber geht, entscheidest du selbst.
        "take_profit_pct": 50,        # Kursziel: bei +50 % verkaufen (None = kein Ziel)
        "stop_loss_pct": 25,          # Notbremse
        "max_hold_minutes": 10,       # dann verkaufen
        "max_entry_delay_seconds": 60,  # später als 60 s nach dem Signal nicht mehr einsteigen (Papiertest)
        # Fomo bietet für Memecoins offenbar nur Marktorders (kein automatisches Ziel, kein Stop-Loss). Deshalb meldet der Bot
        # jeden Ausstieg per Push/Telegram: Ziel, Notbremse, Rug-Alarm und "Zeit um". Auf den Regel-Trades verlor, wer
        # 60 s statt 30 s nach dem Auslöser verkaufte, deutlich mehr (v4: 47,65 € statt 67,78 € aus 100 €, wenige
        # Spitzen); über 211 Einstiege war der Unterschied nicht messbar.
        "exit_alerts": True,
        "rug_alert_liq_drop_pct": 40,   # Rug-Alarm, wenn die Liquidität seit dem Signal um so viel % fällt
    },

    # --- News-Radar: Themen mit Meme-Coin-Potenzial (Google News, CoinTelegraph, Decrypt, Wikipedia, CoinGecko) ---
    # Nur Indikator, ändert keine Kaufsignale. Meldung, wenn ein Thema neu heiß wird (je Thema höchstens alle 12 h).
    "news": {
        "enabled": True,
        "refresh_minutes": 15,
        "min_topic_score": 35,       # schwächere Themen nicht zeigen
        "min_match_score": 40,       # ab hier bekommt ein Coin mit passendem Namen den News-Indikator
        "alert_score": 70,           # ab hier Push/Telegram, wenn das Thema frisch hochkocht oder schon Meme-Coins hat
        "fresh_ratio": 2.5,          # "hochkochend": Schlagzeilen der letzten 24 h mind. 2,5× über dem Tagesschnitt
        "meta_min_coins": 3,         # so viele neue Coins mit dem Begriff im Namen = Thema ist am Markt angekommen
        "alert_repeat_hours": 12,
        "alerts_per_hour": 3,
    },
    "news_state_file": ".memetracker_news.json",
    # --- Wallet-Radar: lernt, welche Wallets früh in später steigende Coins kaufen (Smart Money) ---
    # Nur Indikator. Das Gedächtnis wächst mit jedem Tag (Datei wallets_file); anfangs kennt es kaum Wallets.
    "wallets": {
        "enabled": True,
        "fetch_per_scan": 2,          # Trades für so viele Kandidaten pro Scan holen (GeckoTerminal-Limit beachten)
        "refetch_minutes": 4,
        "min_liquidity_usd": 15_000,
        "min_buy_usd": 50,            # kleinere Käufe zählen nicht
        "horizon_minutes": 30,        # so lange nach dem Kauf wird bewertet
        "win_pct": 10,                # Treffer: Kurs nach 30 min mind. +10 % über dem Kaufkurs
        "min_buys": 3,                # so viele bewertete Käufe braucht eine Wallet
        "min_win_rate": 0.55,
        "signal_window_minutes": 10,
    },
    "wallets_file": ".memetracker_wallets.json",
    # --- Dauer-Lernen: Der Server schreibt kompakte Lerndaten (tief geprüfte Coins + Kurse) in Tagesordner ---
    # Auswertung jederzeit mit `python3 -m memetracker auswertung --ordner lerndaten`. Ca. 30 MB pro Tag.
    "learning": {
        "enabled": True,
        "dir": "lerndaten",
        "sample_seconds": 120,        # je Coin höchstens alle 2 min eine Zeile (Kaufsignale immer)
        "poll_seconds": 30,           # Kurse der gemerkten Coins
        "keep_days": 60,              # ältere Tagesordner werden gelöscht
    },
    # Tagesbilanz der Kaufsignale nach Handelsplan per Push/Telegram, einmal täglich ab dieser Uhrzeit (None = aus)
    "daily_report_hour": 21,

    # --- Ausgabe / Alarme ---
    # Papiertest: Einstieg bis 60 s nach dem Signal ist so getestet (auf den Regel-Trades war 90-120 s schlechter,
    # über 211 Einstiege bis 2 min kein messbarer Unterschied) -> alle 30 s scannen
    "watch_interval_seconds": 30,
    "html_report": "signale.html",
    "state_file": ".memetracker_state.json",
    # Trade-Tagebuch: deine echten Käufe/Verkäufe aus der App (Verzögerung zum Signal, echtes Ergebnis nach Gebühren)
    "journal_file": ".memetracker_journal.json",
    "signal_log": "signal_log.csv",
    "alert_min_signal": "BUY",        # STRONG_BUY oder BUY
    # Pro Coin höchstens ein Kauf-Alarm in 2 h (auch keine Extra-Push bei Hochstufung). Papiertest: Wiedereinstiege
    # kurz nach einem Trade verlieren, 1-2 h Sperre war am besten (v5: 101,76 € statt 85,13 € mit Wiedereinstieg und
    # 93,06 € mit 6 h Sperre, aus 100 € über 5 Phasen).
    "alert_cooldown_hours": 2,
    "telegram": {
        "bot_token": "",              # oder Umgebungsvariable TELEGRAM_BOT_TOKEN
        "chat_id": "",                # oder Umgebungsvariable TELEGRAM_CHAT_ID
    },

    # --- iPhone-App (Web-App + Push) ---
    "server": {
        "host": "127.0.0.1",          # 0.0.0.0 = auch im WLAN erreichbar
        "port": 8080,
        "public_url": "",             # z. B. https://mein-pc.tail1234.ts.net (nur für den Installations-Link)
        "push_contact": "mailto:memeradar@example.org",  # Kontakt im VAPID-Token; Platzhalter -> eigene HTTPS-Adresse
    },
    # --- Auto-Trader (Papier) in der App: KOL-/Fomo-Wallets beobachten und jeden Kauf mit echten Kursen nachrechnen ---
    "autotrader": {
        "enabled": True,              # startet mit dem Server: Wallet-Beobachtung + Auto-Trader, kein echtes Geld
        "folder": "autotrader_daten",  # Daten (Trades, Bestände, Logs)
    },
    "json_report": "signale.json",
    "push_subscriptions": "push_subscriptions.json",
    "server_secrets": ".memetracker_server.json",
}


def _merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if key.startswith("_"):
            continue  # Kommentare in der config.json
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: str | None = None) -> Dict[str, Any]:
    """Lädt Defaults + optionale config.json + Umgebungsvariablen."""
    cfg = copy.deepcopy(DEFAULTS)
    candidate = path or ("config.json" if os.path.exists("config.json") else None)
    if candidate:
        with open(candidate, "r", encoding="utf-8") as fh:
            cfg = _merge(cfg, json.load(fh))

    tg = cfg.setdefault("telegram", {})
    tg["bot_token"] = os.environ.get("TELEGRAM_BOT_TOKEN", tg.get("bot_token", ""))
    tg["chat_id"] = os.environ.get("TELEGRAM_CHAT_ID", tg.get("chat_id", ""))

    unknown = [c for c in cfg["chains"] if c not in CHAINS]
    if unknown:
        raise ValueError(f"Unbekannte Chain(s) in der Konfiguration: {', '.join(unknown)}. "
                         f"Möglich: {', '.join(CHAINS)}")
    return cfg
