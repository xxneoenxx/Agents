---
tags: [projekt]
---
# Projekt

Zurück zu [[00 Start]]

## Repo
`xxneoenxx/Agents`, Branch `claude/sharp-hawking-suv2ra`. Das Projekt liegt in `memecoin-tracker/`, dieser Vault in
`second-brain/`.

| Teil | Wo | Was |
|---|---|---|
| Signal-Bot | `memetracker/` | Paket mit Papiertest (`python3 -m memetracker … papiertest`) |
| KOL-Wallets | `tools/kol/kolwatch.py`, `discover.py`, `earlybuyers.py` | Wallets beobachten, neue suchen |
| Auto-Trader (Papier) | `tools/autotrader/autotrader.py` | kauft auf Papier aus allen Quellen; Ausstiegsregeln fest50, nachziehen, fest50+wal, warte60 … |
| Großhalter-Messung | `tools/autotrader/holderlog.py` | misst den größten Halter je Migriert-Coin (Rugcheck, sonst RPC); `auswerten` zeigt alle Großhalter-Varianten |
| Ehrliche Zahlen | `tools/autotrader/ehrlich.py` | Auswertung mit Honeypot-Korrektur (gilt seit 15.12.) |
| Weitere Auswertungen | `autoeval.py`, `zeitfenster.py` | Verzögerungstest, Zeitfenster je Quelle |
| Echter Händler | `tools/autotrader/echt.py` | **aus**; nur mit „Start“ des Nutzers |
| Vault-Pflege | `tools/vault/vault.py` | schreibt Einblicke in diesen Vault, prüft auf Geheimnisse |
| Tests | `tests/` | `python3 -m pytest -q` (Stand 20.12.: 302 + Vault-Tests grün) |

## Dokumente im Repo
- `VORAB_PHASE11.md`: alle vorab festgelegten Regeln und Nachträge. Die verbindliche Quelle.
- `ERKENNTNISSE.md`: lange Sammlung aus der Recherche und den Phasen 1–10.
- `PAPIERTEST.md`, `SICHERHEIT.md`, `README.md`.

## Scratchpad (vergänglich, wird bei neuem Container gelöscht)
`S=/tmp/claude-0/-home-user-Agents/b7f07652-0152-5ffe-9c12-834862b736ae/scratchpad`
- `$S/papiertest` (P): Phase-11-Konfiguration `p11config.json`, Daten `daten11/`, `phase11.log`, `phase11_chunks.txt`
- `$S/kol` (K): `data/` (Wallets und Käufe), `fomo_schnell/`, `data_hist/` (Verlauf), `watch_chunks.txt`
- `$S/auto`: `trades.jsonl`, `holder.jsonl`, `skipped.jsonl`, `eval_since.txt`, `honeypot_cache.json`, Abschnitts-Dateien
- `$S/einblick`: Einblick-Dateien `*_TT-MM_HH.txt`, `data.json` (Widget), `widget_note.txt`, `bremse_alarm.txt`
- `$S/tmpscripts`: Hilfsskripte (`widget_data.py`, `gross_tag.py`, `gross_seg.py`, `gute_schlechte_tage.py`,
  `frozen_check.py`, `bremse.py`, `warum.py`)
- `$S/echt/wallet.json`: Schlüssel des Test-Wallets. **Nie anzeigen, nie kopieren.**

Weil das Scratchpad vergänglich ist, steht alles Wichtige im Repo und in diesem Vault.
