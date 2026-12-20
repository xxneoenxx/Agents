---
tags: [betrieb]
---
# Betrieb

Zurück zu [[00 Start]] · Pfade in [[Projekt]]

## Fünf Hintergrundprogramme
Jedes läuft in Abschnitten von etwa 2 h. Wenn ein Abschnitt endet, kommt eine Meldung, und das Programm wird neu
gestartet: im Hintergrund, mit `timeout: 7200000`. Vorher `start <ts>` und danach `end <ts> rc=<rc>` in die
Abschnitts-Datei schreiben.

| Programm | Befehl (Kern) | Abschnitts-Datei |
|---|---|---|
| Papiertest | aus `memecoin-tracker`: `python3 -m memetracker --config $P/p11config.json papiertest --minuten 115 --intervall 30 --ordner $P/daten11 >> $P/phase11.log 2>> $P/err11.txt` | `$P/phase11_chunks.txt` |
| KOL-Beobachtung | in `$K`: `python3 …/tools/kol/kolwatch.py watch data --minuten 100 --intervall 120 --rate 6 >> watch.log 2>> watch.err` | `$K/watch_chunks.txt` |
| Schnelle Fomo-Beobachtung | in `$K/fomo_schnell`: `python3 …/kolwatch.py watch . --minuten 110 --intervall 15 --rate 3 --threads 4 >> watch.log 2>> watch.err` | `chunks.txt` |
| Auto-Trader (Papier) | in `$S`: `python3 $T/autotrader.py auto --kol kol/data --papiertest papiertest/daten11 --vorauswahl …/tools/kol/vorauswahl_10-12.json --schnell kol/fomo_schnell --minuten 115 --takt 5 --alle >> auto/run.log 2>> auto/err.log` | `auto/chunks.txt` |
| Großhalter-Messung | in `$S`: `python3 $T/holderlog.py auto messen --papiertest papiertest/daten11 --minuten 115 >> auto/holder.log 2>> auto/holder.err` | `auto/holder_chunks.txt` |

`T=/home/user/Agents/memecoin-tracker/tools/autotrader`. Normale Werte:
- KOL-Runde 240–300 s
- Fomo-schnell-Runde 30–40 s
- „kein Jupiter-Preis“ unter etwa 25 je Stunde

Gelegentliche Fehler sind normal: Rugcheck „HTTP 400“ und RPC „429“.

## Geplante Aufträge (nach der Schlussauswertung am 23.12. alle löschen)
| ID | Name | Wann | Was |
|---|---|---|---|
| `trig_01XgzgYGCVk5b7iRLeXbb4q8` | Wach-Check | alle 2 h um :31 UTC | prüft Programme, eingefrorene Token, Fehlerdateien und Platz; sucht neue Wallets; um 18:31 UTC zusätzlich `earlybuyers.py` |
| `trig_01Dy9iFF4Zx7AQi5wG3PoD8p` | Einblicke Auto-Trader | 5, 9, 12, 15, 17, 21 Uhr (jeweils um :50 der Stunde davor) | Einblick für den Nutzer, Widget, **Vault-Eintrag** |
| `trig_01S2gEDiREbYs41fBTsmftPg` | Widget stündlich | :42 | `widget_data.py`, dann nur `data.json` veröffentlichen |
| `trig_0147JKRW9gEVa3RZ7ze4mSqn` | Widget zweiter Takt | :12 | wie oben |

## Neue Wallets
- `discover.py` (kolscan, fomo, radar) läuft bei jedem Wach-Check. Neue Wallets kommen nach `data_hist/wallets.json`.
- Danach `wallets_seed.json` im Repo aktualisieren: nur Name und Gruppe, `indent=0`. Dann committen, pushen und den
  Backfill mit nohup starten.
- Stand 20.12.: 486 Wallets.

## Widget-Logik (`$S/tmpscripts/widget_data.py`)
- Hauptstrategie „Großhalter“ (20–90 %, fest50, seit 16.12.). Zweite Strategie „Allein + Wal“ (fest50+wal, seit 17.12.).
- Alarm, wenn Großhalter an einem Tag ≤ −275 € liegt oder Allein+Wal mit Gebühr ≤ 0 €. Der Alarm steht in der Meldung;
  das erste Auslösen wird in `bremse_alarm.txt` gespeichert.
- Feld `neu`: Zeile mit den Varianten A und B. Die Widget-Sitzung soll sie als kleine Zeile zeigen; bis zur
  Bestätigung steht sie in der Meldung. Nach der Bestätigung `$S/einblick/widget_neu_eigen.txt` anlegen.
- Reihenfolge der Meldung:
  1. gestoppt
  2. echt
  3. Alarm
  4. gespeicherte Meldung
  5. zweite
  6. „Besser“
  7. neu
  8. Status
