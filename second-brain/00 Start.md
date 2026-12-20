---
tags: [start]
---
# Second Brain – Meme Radar

> **Zuerst lesen.** Zu Beginn jeder Sitzung und nach jeder Kontext-Zusammenfassung: diese Seite, dann
> [[Offene Punkte]], bei Bedarf die verlinkten Notizen. Der Block „Aktueller Stand“ wird nach jedem Einblick
> automatisch neu geschrieben (Skript `memecoin-tracker/tools/vault/vault.py`).

## Worum es geht
Meme Radar (Python-Paket `memetracker`) ist ein Signal-Bot für Solana-Memecoins, gehandelt wird über die Fomo-App.
Seit 9.12.2026 läuft der Papiertest **Phase 11** (kein echtes Geld). Die Schlussauswertung ist am **23.12.**
Fokus des Nutzers seit 17./18.12.: die [[Strategien/Großhalter|Großhalter-Regel 20–90 %]].

## Aktueller Stand
<!-- AUTO:STAND START -->
_Automatisch geschrieben beim Einblick 2026-12-20 9 Uhr – [[Einblicke/2026-12-20#9 Uhr|zum Einblick]]_

- **Großhalter** (Widget-Strategie, seit 2026-12-16): -38 € aus 532 Trades, mit Fomo-Gebühr -358 €, offen 1
- **Allein + Wal** (seit 2026-12-17): +119 € aus 260 Trades, mit Fomo-Gebühr -37 €
- Neu: ohne Muster -15 € (83) · 60 s warten -148 € (89)
- Meldung im Widget: Bremse: Allein+Wal mit Gebühr -37 € – prüfen
- Alle Quellen (jeder Coin einmal, ehrlich): 8351 Trades, -9439 €, mit Fomo-Gebühr -14450 €
<!-- AUTO:STAND END -->

## Die wichtigsten Regeln (vollständig in [[Regeln]])
- Antworten immer auf **Deutsch**, Uhrzeiten in **deutscher Zeit (UTC+1)**, Ergebnisse immer auch in **€**.
- **Kein echtes Geld** ohne Einzahlung und ausdrückliches „Start“ des Nutzers. Der echte Händler ist aus.
- **Nie Geheimnisse** ins Repo, in den Chat oder in diesen Vault: Wallet-Schlüssel, Seed, E-Mail, `config.json`.
- **Neue Ideen nur als vorab eingetragene Zusatzvariante**: Nachtrag in `memecoin-tracker/VORAB_PHASE11.md` mit
  eigener Startzeit. Bestehende Regeln nicht ändern.
- **Hintergrundprogramme** immer mit `timeout: 7200000` und `run_in_background: true` neu starten.
- Nur auf Branch `claude/sharp-hawking-suv2ra` committen und pushen. Keine Pull Requests.

## Notizen
- [[Nutzer]]: Plan, Vorlieben, Wünsche
- [[Regeln]]: alle festen Regeln, auch die Pflege dieses Vaults
- [[Projekt]]: Bausteine, Ordner, Werkzeuge
- [[Betrieb]]: Hintergrundprogramme, geplante Aufträge, Neustart-Befehle
- [[Strategien/Großhalter]]: die Fokus-Strategie, Ergebnis je Tag
- [[Strategien/Varianten]]: alle Zusatzvarianten mit aktuellem Stand
- [[Erkenntnisse]]: was wir gelernt haben
- [[Entscheidungen]]: wer wann was entschieden hat
- [[Offene Punkte]]: was auf wen wartet
- `Einblicke/`: eine Tagesnotiz je Tag, ein Abschnitt je Einblick
