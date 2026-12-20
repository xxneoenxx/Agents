#!/usr/bin/env python3
"""Second Brain (Obsidian-Vault) für Meme Radar pflegen.

Der Vault liegt im Repo unter second-brain/ (neben memecoin-tracker/). Dieses Skript schreibt nach jedem Einblick die
Zahlen automatisch hinein; die Einschätzung (was neu ist, was sich geändert hat, was man ändern könnte) kommt über
--neu/--geaendert/--idee/--offen dazu. Automatische Teile stehen zwischen Markierungen
<!-- AUTO:NAME START --> … <!-- AUTO:NAME END --> und werden bei jedem Lauf ersetzt; alles andere bleibt unberührt.

  python3 vault.py einblick --tag 20-12_09 --ordner $S/einblick --auto $S/auto [--neu "..."] [--geaendert "..."] …
  python3 vault.py pruefen          # sucht nach Dingen, die nie in den Vault gehören (E-Mail, Schlüssel)

Nur Standardbibliothek. Schreibt nie Wallet-Adressen, Schlüssel oder persönliche Daten.
"""
import argparse
import json
import os
import re
import sys
import time
from typing import Dict, List, Optional

HIER = os.path.dirname(os.path.abspath(__file__))
VAULT = os.path.normpath(os.path.join(HIER, "..", "..", "..", "second-brain"))
sys.path.insert(0, os.path.join(HIER, "..", "autotrader"))

TZ_S = 3600  # deutsche Zeit im Winter = UTC+1


def block_ersetzen(text: str, name: str, inhalt: str) -> str:
    """Ersetzt den Inhalt zwischen den AUTO-Markierungen; fehlen sie, wird der Block am Ende angehängt."""
    a, e = f"<!-- AUTO:{name} START -->", f"<!-- AUTO:{name} END -->"
    neu = f"{a}\n{inhalt.rstrip()}\n{e}"
    i, j = text.find(a), text.find(e)
    if i >= 0 and j > i:
        return text[:i] + neu + text[j + len(e):]
    return text.rstrip() + "\n\n" + neu + "\n"


def abschnitt_setzen(text: str, ueberschrift: str, inhalt: str) -> str:
    """Setzt den Abschnitt '## ueberschrift' (bis zur nächsten '## '-Überschrift) neu oder hängt ihn an."""
    kopf = f"## {ueberschrift}"
    zeilen = text.split("\n")
    start = next((i for i, z in enumerate(zeilen) if z.strip() == kopf), None)
    neu = [kopf, ""] + inhalt.rstrip().split("\n") + [""]
    if start is None:
        return text.rstrip() + "\n\n" + "\n".join(neu)
    ende = next((i for i in range(start + 1, len(zeilen)) if zeilen[i].startswith("## ")), len(zeilen))
    return "\n".join(zeilen[:start] + neu + zeilen[ende:]).rstrip() + "\n"


VAR_RE = re.compile(r"Zusatzvariante (?P<name>.*?): (?P<n>\d+) Tr\. Ø (?P<avg>[+-]?\d+\.\d) % \((?P<ci>[^)]*)\), "
                    r"Summe (?P<sum>[+-]?\d+) €, mit Fomo-Gebühr (?P<fee>[+-]?\d+) €, Bedingungen (?P<bed>\S+)")
LEER_RE = re.compile(r"Zusatzvariante (?P<name>.*?): noch keine Trades")


def varianten_tabelle(holder_txt: str) -> str:
    """Macht aus der Ausgabe von holderlog.py auswerten eine Tabelle aller Großhalter-Zusatzvarianten."""
    zeilen, info, letzte = [], [], ""
    for z in holder_txt.splitlines():
        m = VAR_RE.search(z) or LEER_RE.search(z)
        if m:
            letzte = re.sub(r" \(ab .*$", "", m.group("name"))
        m = VAR_RE.search(z)
        if m:
            d = m.groupdict()
            zeilen.append(f"| {d['name']} | {d['n']} | {d['avg']} % ({d['ci']}) | {int(d['sum']):+d} € | "
                          f"{int(d['fee']):+d} € | {d['bed']} |")
            continue
        m = LEER_RE.search(z)
        if m:
            zeilen.append(f"| {m.group('name')} | 0 | – | – | – | noch keine Trades |")
            continue
        if z.startswith("    ") and zeilen and not z.strip().startswith(("bis ", "20–", "50–", "über ")):
            t = z.strip()
            info.append(f"- {t}" if t.startswith("Rug-Muster") or not letzte else f"- *{letzte}*: {t}")
    kopf = ("| Variante | Trades | Ø (Spanne) | Summe | mit Fomo-Gebühr | Bedingungen |\n"
            "|---|---|---|---|---|---|")
    out = kopf + "\n" + "\n".join(zeilen) if zeilen else "_keine Zusatzvarianten gefunden_"
    if info:
        out += "\n\nInfozeilen:\n" + "\n".join(info)
    return out


def tag_aus(tag: str) -> time.struct_time:
    """'20-12_09' → Zeitpunkt (deutsche Zeit, als struct_time ohne Zone)."""
    jahr = time.gmtime(time.time() + TZ_S).tm_year
    return time.strptime(f"{jahr}-{tag[3:5]}-{tag[0:2]} {tag[6:8]}", "%Y-%m-%d %H")


def gross_tage(auto: str, tage: int = 10) -> str:
    """Großhalter 20–90 % (fest50) je deutschem Tag: Trades, Summe in €, Totalverluste."""
    import holderlog as hl
    trades = [json.loads(l) for l in open(os.path.join(auto, "trades.jsonl"))]
    holder: Dict[str, List[dict]] = {}
    for l in open(os.path.join(auto, "holder.jsonl")):
        r = json.loads(l)
        holder.setdefault(r["mint"], []).append(r)
    lo, hi = hl.VARIANTE_BEREICH
    je: Dict[str, List[float]] = {}
    for r, h in hl.zuordnen_trades(trades, holder, hl.VARIANTE_START_TS):
        x = (r["pol"].get("fest50") or {}).get("ret")
        if h is not None and lo < h["top1_pct"] <= hi and x is not None:
            je.setdefault(hl._tag(r["entry_ts"]), []).append(x)
    wt = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    zeilen = ["| Tag | Trades | Summe | Totalverluste | im Plus |", "|---|---|---|---|---|"]
    for t in sorted(je)[-tage:]:
        xs = je[t]
        d = time.strptime(t, "%Y-%m-%d")
        zeilen.append(f"| {wt[d.tm_wday]} {d.tm_mday:02d}.{d.tm_mon:02d}. | {len(xs)} | {15 * sum(xs):+.0f} € | "
                      f"{sum(x <= -0.99 for x in xs)} | {sum(x > 0 for x in xs)} |")
    return "\n".join(zeilen) + "\n\n_fest50, 15 € je Trade, ohne Fomo-Gebühr; der laufende Tag ist unvollständig._"


def lesen(pfad: str) -> str:
    return open(pfad, encoding="utf-8").read() if os.path.exists(pfad) else ""


def schreiben(pfad: str, text: str) -> None:
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text if text.endswith("\n") else text + "\n")


def stand_block(data: dict, alle_zeile: Optional[str], tag_link: str, stunde: str) -> str:
    z = [f"_Automatisch geschrieben beim Einblick {stunde} – [[{tag_link}|zum Einblick]]_", ""]
    if data:
        z.append(f"- **{data.get('mode', 'Hauptstrategie')}** (Widget-Strategie, seit {data.get('since', '?')}): "
                 f"{data.get('total', 0):+} € aus {data.get('trades', 0)} Trades, mit Fomo-Gebühr "
                 f"{data.get('fee', 0):+} €, offen {data.get('open', 0)}")
        zw = data.get("zweite") or {}
        if zw:
            z.append(f"- **{zw.get('name')}** (seit {zw.get('since')}): {zw.get('total', 0):+} € aus "
                     f"{zw.get('trades', 0)} Trades, mit Fomo-Gebühr {zw.get('fee', 0):+} €")
        if data.get("neu"):
            z.append(f"- {data['neu']}")
        if data.get("note"):
            z.append(f"- Meldung im Widget: {data['note']}")
        if not data.get("running", True):
            z.append("- ⚠️ Auto-Trader lief beim Einblick nicht")
    if alle_zeile:
        z.append(f"- Alle Quellen (jeder Coin einmal, ehrlich): {alle_zeile}")
    return "\n".join(z)


def einblick(args) -> None:
    vault = args.vault
    t = tag_aus(args.tag)
    datum = time.strftime("%Y-%m-%d", t)
    stunde = f"{t.tm_hour} Uhr"
    data = json.loads(lesen(os.path.join(args.ordner, "data.json")) or "{}")
    holder_txt = lesen(os.path.join(args.ordner, f"holder_{args.tag}.txt"))
    ehrlich = lesen(os.path.join(args.ordner, f"ehrlich_{args.tag}.txt"))
    m = re.search(r"alle \(jeder Coin einmal\): (\d+) Tr\..*?korrigiert Ø ([+-]?\d+\.\d) %.*?= ([+-]?\d+) € \| "
                  r"mit Fomo-Gebühr ([+-]?\d+) €", ehrlich)
    alle = f"{m.group(1)} Trades, {int(m.group(3)):+d} €, mit Fomo-Gebühr {int(m.group(4)):+d} €" if m else None
    tag_link = f"Einblicke/{datum}#{stunde}"

    # 1) Startseite: aktueller Stand
    p = os.path.join(vault, "00 Start.md")
    schreiben(p, block_ersetzen(lesen(p), "STAND", stand_block(data, alle, tag_link, f"{datum} {stunde}")))

    # 2) Tabelle aller Großhalter-Varianten
    if holder_txt:
        p = os.path.join(vault, "Strategien", "Varianten.md")
        kopf = f"_Stand {datum} {stunde}, aus holderlog.py auswerten (15 € je Trade)_\n\n"
        schreiben(p, block_ersetzen(lesen(p), "VARIANTEN", kopf + varianten_tabelle(holder_txt)))

    # 3) Großhalter je Tag
    if args.auto and os.path.exists(os.path.join(args.auto, "trades.jsonl")):
        p = os.path.join(vault, "Strategien", "Großhalter.md")
        schreiben(p, block_ersetzen(lesen(p), "TAGE", gross_tage(args.auto)))

    # 4) Tagesnotiz mit Abschnitt für diesen Einblick
    p = os.path.join(vault, "Einblicke", f"{datum}.md")
    text = lesen(p) or (f"---\ndatum: {datum}\ntags: [einblick]\n---\n# Einblicke {t.tm_mday:02d}.{t.tm_mon:02d}.{t.tm_year}"
                        f"\n\nZurück zu [[00 Start]]\n")
    teile = [stand_block(data, alle, tag_link, f"{datum} {stunde}").split("\n", 2)[-1]]
    for titel, werte in (("Neu", args.neu), ("Geändert", args.geaendert), ("Könnte man ändern", args.idee),
                         ("Offen / wartet auf Nutzer", args.offen)):
        if werte:
            teile.append(f"\n**{titel}**\n" + "\n".join(f"- {w}" for w in werte))
    schreiben(p, abschnitt_setzen(text, stunde, "\n".join(teile)))

    fehler = geheim_pruefen(vault)
    if fehler:
        print("ACHTUNG, nicht committen:\n" + "\n".join(fehler))
        sys.exit(1)
    print(f"Vault aktualisiert: {datum} {stunde}")


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SCHLUESSEL_RE = re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{80,90}\b")          # Base58-Privatschlüssel
BYTES_RE = re.compile(r"\[\s*(\d{1,3}\s*,\s*){31,}\d{1,3}\s*\]")      # Schlüssel als Zahlenliste
ADRESSE_RE = re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{32,44}\b")


def geheim_pruefen(vault: str = VAULT) -> List[str]:
    """Findet E-Mail-Adressen, Schlüssel und Wallet-/Coin-Adressen in den Notizen."""
    fehler = []
    for wurzel, _, dateien in os.walk(vault):
        if ".obsidian" in wurzel or ".git" in wurzel:
            continue
        for d in dateien:
            if not d.endswith(".md"):
                continue
            pfad = os.path.join(wurzel, d)
            for nr, z in enumerate(open(pfad, encoding="utf-8"), 1):
                for name, rx in (("E-Mail", EMAIL_RE), ("Schlüssel", SCHLUESSEL_RE), ("Schlüssel-Bytes", BYTES_RE),
                                 ("Adresse", ADRESSE_RE)):
                    for treffer in rx.finditer(z):
                        s = treffer.group(0)
                        if name == "Adresse" and not (any(c.isdigit() for c in s) and any(c.isupper() for c in s)
                                                      and any(c.islower() for c in s)):
                            continue  # normale lange Wörter
                        fehler.append(f"{os.path.relpath(pfad, vault)}:{nr}: {name} gefunden")
    return fehler


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", default=VAULT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("einblick", help="Zahlen und Einschätzung eines Einblicks eintragen")
    e.add_argument("--tag", required=True, help="TT-MM_HH in deutscher Zeit, z. B. 20-12_09")
    e.add_argument("--ordner", required=True, help="Einblick-Ordner mit data.json, holder_TAG.txt, ehrlich_TAG.txt")
    e.add_argument("--auto", help="Auto-Trader-Ordner (für Großhalter je Tag)")
    for f in ("neu", "geaendert", "idee", "offen"):
        e.add_argument(f"--{f}", action="append", default=[])
    sub.add_parser("pruefen", help="Vault auf E-Mail, Schlüssel und Adressen prüfen")
    args = ap.parse_args(argv)
    if args.cmd == "einblick":
        einblick(args)
    else:
        fehler = geheim_pruefen(args.vault)
        print("\n".join(fehler) if fehler else "Vault sauber: keine E-Mail, keine Schlüssel, keine Adressen.")
        sys.exit(1 if fehler else 0)


if __name__ == "__main__":
    main()
