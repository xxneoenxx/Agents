# Meme-Coin-Tracker (für die Fomo-App)

Der Tracker sucht laufend Meme-Coins auf **Solana, Base, BNB Chain und Monad**, also den Chains, die
Fomo unterstützt. Er prüft jeden Kandidaten auf **Sicherheit** (Rug Pull, Honeypot, Holder-Verteilung)
und auf **Momentum** (Trend, Kaufdruck, Volumen). Für die besten Treffer gibt er ein **Kaufsignal** mit
Begründung aus. Ob du kaufst, entscheidest du: Die Contract-Adresse kopieren und in Fomo suchen.

> **Keine Anlageberatung.** Die Signale messen, was *jetzt gerade* passiert. Sie sagen keine Kurse voraus.
> Meme-Coins können jederzeit 90 % und mehr verlieren. Lies vorher [SICHERHEIT.md](SICHERHEIT.md).

## Installation

Du brauchst nur **Python 3.9 oder neuer**. Es gibt keine weiteren Abhängigkeiten und keine API-Keys.

- **Windows:** Python von [python.org](https://www.python.org/downloads/) installieren und beim
  Installieren „Add Python to PATH“ anhaken.
- **Mac:** `brew install python` oder ebenfalls über python.org.

Dann im Ordner `memecoin-tracker` ein Terminal öffnen (Windows: `py` statt `python3`):

```bash
python3 -m memetracker scan
```

## Befehle

| Befehl | Was passiert |
|---|---|
| `python3 -m memetracker scan` | Einmal scannen. Zeigt Kauf- und Beobachtungssignale und speichert das Dashboard `signale.html`. |
| `python3 -m memetracker scan --details` | Wie oben, plus ausführlicher Bericht für jedes Kaufsignal. |
| `python3 -m memetracker scan --alle` | Zeigt auch neutrale und gemiedene Tokens. |
| `python3 -m memetracker watch` | Scannt dauerhaft (Standard: alle 90 s), aktualisiert das Dashboard und schickt neue Kaufsignale an Telegram. Beenden mit Strg+C. |
| `python3 -m memetracker check <ADRESSE>` | Prüft einen bestimmten Token komplett, zum Beispiel einen, den du in Fomo gesehen hast. Bei EVM-Adressen wird die Chain automatisch gesucht, sonst `--chain base`. |
| `python3 -m memetracker bilanz` | Zeigt, wie sich alle bisherigen Kaufsignale seitdem entwickelt haben, mit Trefferquote. |
| `python3 -m memetracker telegram-test` | Schickt eine Test-Nachricht an Telegram. |

## So nutzt du es mit Fomo

1. `watch` laufen lassen (oder `scan` ausführen) und `signale.html` im Browser öffnen. Die Seite lädt
   sich im Watch-Modus selbst neu.
2. Bei einem 🟢 Signal auf **„Kopieren“** tippen. Damit hast du die Contract-Adresse.
3. In Fomo die Suche öffnen, die Adresse einfügen und prüfen, dass **Name, Chain und Market Cap**
   übereinstimmen. So erwischst du keine Kopie mit gleichem Namen.
4. Die Begründung und die Sicherheits-Checks lesen. Die Punkte aus Abschnitt 4 in
   [SICHERHEIT.md](SICHERHEIT.md) selbst prüfen und dann entscheiden.

Mit Telegram kommt jedes neue Kaufsignal direkt aufs Handy. Auf die Adresse tippen, dann ist sie
kopiert, und du kannst sie in Fomo einfügen.

## Die Signale

| Signal | Bedeutung |
|---|---|
| 🟢🟢 **STARKES KAUFSIGNAL** | Momentum ≥ 72 und Sicherheit ≥ 80, kein ⛔-Punkt, älter als 60 min |
| 🟢 **KAUFSIGNAL** | Momentum ≥ 60 und Sicherheit ≥ 65, kein ⛔-Punkt, Kurs (1h) im Plus, mehr Käufer als Verkäufer |
| 🟡 **BEOBACHTEN** | Interessant, aber etwas fehlt noch. Der Grund steht dabei (z. B. „überhitzt“ oder ein ⛔-Punkt). |
| ⚪ **NEUTRAL** | Zu wenig Momentum |
| 🔴 **MEIDEN** | K.-o.-Kriterium (Honeypot, Mint/Freeze aktiv, Steuer ≥ 10 % …) oder Sicherheit unter 40 |
| ⚫ **UNGEPRÜFT** | Sicherheitsdaten waren nicht abrufbar, deshalb nie ein Kaufsignal |

- **Sicherheit (0–100):** 100 minus Punktabzüge für jede Warnung. Alle Prüfpunkte sind in
  [SICHERHEIT.md](SICHERHEIT.md) erklärt.
- **Momentum (0–100):** Trend, Kaufdruck, Volumen-Beschleunigung, Aktivität und Luft nach oben.
- **Chance (0–100):** 60 % Momentum + 40 % Sicherheit. Das ist der Rohwert. Das Signal wendet
  zusätzlich die Regeln an (z. B. wird ein überhitzter Coin mit hoher Chance trotzdem nur „Beobachten“).

**Ablauf eines Scans:** Kandidaten sammeln (DexScreener-Boosts, Profile und Community-Takeovers,
GeckoTerminal-Trending und neue Pools, RugCheck meistgesehen) → Marktdaten laden → Vorfilter
(Liquidität, Market Cap, Alter, Volumen, Stablecoins und Aktien-Token raus) → Momentum berechnen → die
Top 30 tief prüfen (RugCheck bzw. GoPlus + Honeypot.is) → Signal.

## Telegram-Alarme einrichten (optional, 3 Minuten)

1. In Telegram **@BotFather** öffnen, `/newbot` schicken und einen Namen vergeben. Du bekommst einen
   **Token** wie `123456:ABC...`.
2. Deinem neuen Bot einmal „Hallo“ schreiben.
3. Im Browser `https://api.telegram.org/bot<TOKEN>/getUpdates` öffnen. Bei `"chat":{"id": ...}` steht
   deine **Chat-ID**.
4. Beides als Umgebungsvariablen setzen (oder in `config.json` unter `telegram` eintragen):

   ```bash
   # Mac/Linux
   export TELEGRAM_BOT_TOKEN="123456:ABC..."
   export TELEGRAM_CHAT_ID="987654321"
   # Windows (PowerShell)
   $env:TELEGRAM_BOT_TOKEN="123456:ABC..."; $env:TELEGRAM_CHAT_ID="987654321"
   ```

5. `python3 -m memetracker telegram-test`, danach `python3 -m memetracker watch`.

Pro Token wird höchstens alle 6 Stunden alarmiert. Ausnahme: Das Signal wird hochgestuft.

> Den Bot-Token nie in ein öffentliches Repository committen. `config.json` steht deshalb in `.gitignore`.

## Einstellungen anpassen

`config.example.json` nach `config.json` kopieren und die Werte ändern. Alles, was du nicht einträgst,
behält den Standardwert. Häufige Anpassungen:

- `"chains": ["solana"]`: nur Solana scannen (dort ist am meisten los, und der Scan ist schneller).
- `filters.min_liquidity_usd` / `max_mcap_usd`: wie riskant oder groß die Coins sein dürfen.
- `filters.include_bonding_curve: true`: auch Coins, die noch auf der pump.fun-Bonding-Curve sind.
  Das ist extrem früh und extrem riskant.
- `signals.buy` / `signals.strong`: Schwellen für die Kaufsignale.
- `alert_min_signal: "STRONG_BUY"`: Telegram nur bei starken Signalen.

## Dateien, die der Tracker anlegt

| Datei | Inhalt |
|---|---|
| `signale.html` | Dashboard mit allen geprüften Tokens (Filter: Kaufsignale / Beobachten / Alle) |
| `signal_log.csv` | Logbuch aller Kaufsignale (Zeit, Preis, Scores). Grundlage für `bilanz`, lässt sich in Excel öffnen. |
| `.memetracker_state.json` | Merkt sich, welche Signale schon gemeldet wurden |

## Grenzen (ehrlich)

- **Keine Vorhersage.** Der Tracker erkennt Momentum, also Coins, die gerade laufen. Ob sie weiterlaufen,
  weiß niemand.
- **Base, BNB und Monad:** Die freien Datenquellen liefern dort weniger Meme-Kandidaten als auf Solana.
  Coins, die du in Fomo entdeckst, kannst du mit `check <ADRESSE>` trotzdem voll prüfen.
- **Kostenlose APIs:** Die Quellen haben Rate-Limits. Fällt eine aus, wird der Token als „ungeprüft“
  markiert und bekommt kein Kaufsignal. Ein Scan dauert etwa 30–60 Sekunden.
- **Momentaufnahme:** Contracts können sich ändern (EVM-Proxy, Owner-Rechte). Kurz vor dem Kauf lohnt sich
  ein frisches `check`.
- **Auch ein grüner Sicherheits-Check ist keine Garantie.** Ein Team kann seine Tokens auch ganz legal
  verkaufen (Slow Rug).

## Entwicklung

```bash
python3 -m unittest -v      # Offline-Tests mit echten API-Antworten in tests/fixtures
```

Aufbau: `sources.py` (APIs) → `scanner.py` (Ablauf) → `safety.py` (Sicherheit) + `scoring.py`
(Momentum/Signal) → `output.py` (Terminal/HTML) und `alerts.py` (Telegram/Logbuch).
