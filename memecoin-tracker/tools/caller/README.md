# Caller-Check: Telegram-Call-Kanäle nachrechnen

Werkzeuge aus der Kanal-Analyse vom 6.12. (Ergebnisse in `ERKENNTNISSE.md`, Abschnitt 11). Sie lesen die öffentliche
Web-Ansicht eines Kanals (`https://t.me/s/KANAL`), ziehen Calls mit Solana-Vertragsadresse heraus und bewerten jeden mit
Minutenkursen von GeckoTerminal: Kauf 60 s nach dem Post zum echten Kurs, dann Plan (Ziel +50 %, Notbremse −25 %,
10 min), 1 h und 24 h halten, Kosten wie bei Fomo mit 15 €. Nur der erste Post je Adresse zählt als Call.

- `scrape.py KANAL STUNDEN > calls.jsonl` – Verlauf lesen
- `evaluate.py calls.jsonl [--kerzen] > eval.jsonl` – Calls bewerten (unter 25 GeckoTerminal-Abfragen pro Minute)
- `summary.py KANAL …` – Kennzahlen je Kanal (erwartet `eval_KANAL.jsonl`)
- `exits.py paths.jsonl` – Verkaufsregeln auf dem 24-h-Verlauf testen (braucht `evaluate.py --kerzen`)
- `observe.py run | report` – mehrtägige Beobachtung mit Erkennung gelöschter Posts (Zustand in `obs/state.json`)

Die Skripte erwarten das Paket `memetracker` unter `/home/user/Agents/memecoin-tracker` (Pfad in `evaluate.py` anpassen).
Keine Anlageberatung.
