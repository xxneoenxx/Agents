# Meme-Coins: Worauf du achten musst

Dieser Leitfaden erklärt, woran man erkennt, ob ein Meme-Coin **technisch sicher** ist und ob er eine
**gute Bewegung** hat. Der Tracker prüft fast alles davon automatisch, dazu die **Aufmerksamkeit** (Abschnitt 6). Ein paar Punkte musst du aber
selbst anschauen (siehe Abschnitt 4).

> **Die wichtigste Regel zuerst:** Ein sicherer Contract schützt dich nur vor Betrug im Code. Er schützt
> dich nicht davor, dass der Kurs fällt. Die meisten Meme-Coins verlieren langfristig fast ihren ganzen
> Wert, auch die „sicheren“.

---

## 1. Die K.-o.-Kriterien: hier niemals kaufen

Ist einer dieser Punkte erfüllt, zeigt der Tracker **🔴 MEIDEN**, egal wie gut der Chart aussieht.

| Prüfpunkt | Chain | Warum gefährlich |
|---|---|---|
| **Mint-Authority aktiv** | Solana | Der Entwickler kann jederzeit neue Tokens drucken und auf den Markt werfen. Dein Anteil wird wertlos. |
| **Freeze-Authority aktiv** | Solana | Der Entwickler kann dein Token-Konto einfrieren. Du siehst den Kurs, kannst aber nie verkaufen (Honeypot). |
| **Honeypot** | EVM (Base, BNB) | Kaufen geht, Verkaufen nicht. Honeypot.is simuliert Kauf und Verkauf, GoPlus prüft den Code. |
| **Steuer ≥ 10 %** | alle | Hohe Kauf- oder Verkaufssteuern fressen jeden Gewinn. Oft wird die Steuer nach dem Kauf noch erhöht. |
| **Closed Source** | EVM | Der Code ist nicht verifiziert. Niemand kann sehen, was der Contract wirklich tut. |
| **Permanent Delegate / nicht übertragbar** | Solana (Token-2022) | Dritte können Tokens aus deiner Wallet bewegen, oder du kannst sie gar nicht bewegen. |
| **Transfergebühr** | Solana (Token-2022) | Bei jeder Übertragung geht ein fester Anteil ab, also beim Kauf und beim Verkauf. RugCheck meldet die Gebühr im Feld „transferFee“ manchmal mit 0 %, obwohl die Token-Erweiterung z. B. 5 % festlegt (BURN, 5.12.); der Bot liest deshalb auch die Erweiterung und zählt den höheren Satz als Steuer. |
| **Owner kann Kontostände ändern** | EVM | Der Owner kann dein Guthaben auf null setzen. |
| **Als „rugged“ markiert** | Solana | RugCheck hat bereits einen Rug Pull erkannt. |

## 2. Starke Warnsignale (⛔): kein Kaufsignal, höchstens „Beobachten“

| Prüfpunkt | Schwelle im Tracker | Warum |
|---|---|---|
| **Liquidität nicht gesperrt** | unter 50 % gesperrt/verbrannt | Der Entwickler kann die Liquidität abziehen (klassischer Rug Pull). Ab 90 % gilt sie als sicher. Bei pump.fun-Tokens wird die LP beim Wechsel auf PumpSwap automatisch verbrannt. |
| **Ein Wallet hält zu viel** | über 20 % (ohne Pool und Locker) | Ein einziger Verkauf kann den Kurs crashen. Ab 10 % gibt es eine Warnung. |
| **Top-10-Wallets halten zu viel** | über 45 % | Die Kontrolle liegt bei wenigen. Unter 30 % gilt die Verteilung als gesund. |
| **Insider- und Bundle-Netzwerke** | über 20 % der Tokens | Viele Wallets, die aus derselben Quelle finanziert wurden, meist das Team oder Sniper-Bots. Sie verkaufen oft gleichzeitig. RugCheck erkennt solche Netzwerke. |
| **Ersteller hat schon gerugged** | jeder Treffer | Der Entwickler hat früher schon Tokens abgezogen. Wiederholungstäter sind sehr häufig. |
| **Ersteller hat schon Honeypots gebaut** | jeder Treffer (GoPlus) | Wie oben, nur auf EVM-Chains. |
| **Versteckter Owner, Fake-Renounce, Proxy** | EVM | Der Contract kann nachträglich verändert werden. |
| **Steuer veränderbar, Blacklist, pausierbar** | EVM, Owner nicht renounced | Der Owner kann das Verkaufen später unmöglich machen. |
| **Kurs schon um 60 % oder mehr gefallen** | 6h oder 24h | Häufig ein laufender Rug oder Dev-Dump. |
| **Verdächtig gleichmäßige Verteilung (FLAT)** | Solana, größter Wallet < 2 % und Top-10 < 15 %, Market Cap < 1 Mio. $ | Natürlich gewachsene Coins haben ein paar größere Wallets. Fast gleich große Top-Wallets heißen meist: ein Betreiber hat seinen Bestand auf viele Wallets verteilt. Im Papiertest folgte dann in rund jedem fünften Fall binnen 30 min ein Rug. |
| **Token-Steuer über 2 % (Kauf + Verkauf)** | alle | Kein Kaufsignal: Die Steuer kommt zur Fomo-Gebühr dazu. Bei 4 % + 4 % kostet ein Trade mit Fomo rund 12 %, mehr als er im Schnitt bringt. Viele BNB- und Base-Coins haben eine. |
| **Verkauf nicht simulierbar** | EVM | Weder Honeypot.is noch GoPlus konnten einen Verkauf durchführen. Honeypot.is kennt keine Pools von Uniswap V4 und Pancake Infinity (in den Papiertests jeder BNB-Coin und rund ein Drittel der Base-Coins); dann reicht die Simulation von GoPlus, und die App zählt das nicht als Ausfall der Quelle. |

## 3. Kleinere Warnungen (⚠️): Punktabzug

- **Sehr jung (unter 60 min):** In der ersten Stunde passieren die meisten Rugs. Ein Token in dem Alter
  bekommt höchstens ein normales Kaufsignal, nie ein starkes.
- **Dünne Liquidität (unter $15k):** Hohe Slippage, schon kleine Verkäufe bewegen den Kurs stark.
- **Liquidität unter 3 % der Market Cap:** Die Market Cap ist „auf dem Papier“. Wollen viele gleichzeitig
  raus, bricht der Kurs ein.
- **Owner nicht renounced (EVM):** Jemand hat noch Kontrolle über den Contract.
- **Metadaten änderbar:** Name und Bild können noch geändert werden. Das ist nur eine kleine Warnung.
- **Keine Socials auf DexScreener:** Kein Ausschlussgrund, denn viele pump.fun-Coins haben nur Socials in
  den Metadaten. Echte Projekte zahlen aber meist für ein DexScreener-Profil.
- **Wash-Trading-Verdacht:** Das 24h-Volumen ist mehr als 60-mal so groß wie die Liquidität. Dann
  handeln Bots, um Aktivität vorzutäuschen.
- **Wenige Holder (unter 150).**

## 4. Was du selbst prüfen solltest (kann kein Tool zuverlässig)

1. **X/Twitter-Account:** Gibt es ihn wirklich? Wie alt ist er? Echte Follower oder gekaufte? Wurde der
   Account kürzlich umbenannt? Ein frisch umbenannter Account mit vielen Followern ist ein Warnzeichen.
2. **Bubblemaps** (bubblemaps.io): Hängen die großen Wallets zusammen? Das ist der beste visuelle Check
   für Bundles.
3. **Dev-Wallet:** Hat der Entwickler schon verkauft? Auf Solscan oder in RugCheck unter „Creator“
   nachsehen.
4. **Narrativ:** Warum sollte jemand nach dir kaufen? Gibt es ein aktuelles Thema, eine Community, ein Meme?
   Ohne Story keine Käufer.
5. **Copycats:** Gibt es denselben Namen mehrfach? Immer die **Adresse** vergleichen, nie nur den Namen.
   Der Tracker gibt dir die Adresse, die kopierst du in Fomo.
6. **Wer pusht?** Wird der Coin von bezahlten Influencern (KOLs) gleichzeitig beworben? Oft verkaufen die
   genau dann, wenn ihre Follower kaufen.

## 5. Woran man eine gute Bewegung erkennt

Der **Momentum-Score (0–100)** setzt sich aus fünf Teilen zusammen:

| Teil | Gewicht | Was gut ist |
|---|---|---|
| **Trend** | 25 | Kurs steigt über 1h **und** 6h, die letzten 5 Minuten fallen nicht stark. Bei mehr als +300 % in 1h gibt es wieder weniger Punkte, dann ist der Coin überhitzt. |
| **Kaufdruck** | 25 | Mehr **einzigartige Käufer** als Verkäufer (in den letzten 5 min und 1h). Einzigartige Wallets sind aussagekräftiger als reine Trade-Anzahl, weil Bots ihre Trades aufsplitten. |
| **Volumen-Beschleunigung** | 20 | Das Volumen der letzten Stunde liegt über dem Schnitt der Stunden davor. Es kommt also neues Interesse dazu. |
| **Aktivität** | 15 | Viele Trades und hoher Umschlag der Liquidität. |
| **Luft nach oben** | 15 | Niedrige Market Cap ($50k–$3M). Aus $100k werden leichter $1M als aus $50M dann $500M, dafür ist das Risiko höher. |

Volumen, Aktivität und Luft nach oben zählen **nur voll, wenn Trend und Kaufdruck positiv sind**. Viel
Volumen während eines Crashs ist Abverkauf, kein Momentum.

**Typische Fallen:**
- **Dem Top hinterherrennen:** +500 % in einer Stunde fühlt sich nach Chance an, ist aber oft das Ende.
  Der Tracker stuft solche Coins auf „Beobachten“ zurück. Besser auf einen Rücksetzer warten.
- **Fallendes Messer:** −15 % in 5 Minuten bedeutet, dass gerade jemand verkauft. Erst abwarten.
- **Gekauftes Volumen:** Ein hohes Volumen bei kaum Holdern ist meist Bot-Handel.

## 6. Woran man echte Aufmerksamkeit erkennt

Ein Coin steigt nur, wenn **nach dir** noch Leute kaufen. Deshalb bekommt kein Coin ein Kaufsignal, der
nur von ein paar Wallets oder von Bots gehandelt wird.

| Kennzahl | Warum | Kaufsignal ab |
|---|---|---|
| **Holder** | Viele Holder heißt, viele Leute sind schon drin und erzählen davon. Mit 1–2 Holdern ist es meist nur der Entwickler selbst. Unter 150 Holdern taucht ein Coin gar nicht als Signal auf. | 500 (stark: 1.500) |
| **Verschiedene Käufer (1h)** | Zählt Wallets, nicht Trades. Ein Bot kann 5.000 Trades machen, ist aber nur ein Käufer. | 100 (stark: 300) |
| **Volumen (24h)** | Echtes Geld, das geflossen ist. Ohne Volumen gibt es keinen Markt. | 100.000 $ (stark: 300.000 $) |
| **Dollar pro Käufer** | Kauft jeder „Käufer“ nur für 5–15 $, sind das meist Bots, die viele Wallets füttern, um Aktivität vorzutäuschen. | 25 $ |
| **Präsenz** | Website, X/Twitter, Telegram. Ein Team, das sich zeigt, ist schwerer zu verstecken. | fließt in den Score ein |
| **Buzz** | Trending oder beworben auf DexScreener, GeckoTerminal oder RugCheck. | fließt in den Score ein |

**Typische Fälle:**
- **Tausende Trades, aber wenig Volumen.** Beispiel aus einem echten Scan: 5.000 Käufe in einer Stunde,
  aber nur 49.000 $ Volumen, also etwa 4 $ pro Trade. Das sind Bots, keine Aufmerksamkeit.
- **Viele Holder, aber überhitzt.** Echte Aufmerksamkeit, aber +600 % in einer Stunde. Hier lieber auf
  einen Rücksetzer warten.
- **Holderzahl unbekannt.** Wenn RugCheck oder GoPlus den Coin noch nicht erfasst haben, gibt es kein
  Kaufsignal, bis die Zahl bekannt ist.

## 7. Risiko-Management: der Teil, der dich wirklich schützt

- **Positionsgröße:** Pro Meme-Coin nur einen kleinen Teil deines Spielgelds einsetzen (viele nutzen
  1–5 %). Rechne bei jedem Trade mit einem Totalverlust.
- **Exit-Plan vor dem Kauf:** zum Beispiel bei +100 % die Hälfte verkaufen (dann ist der Einsatz zurück),
  den Rest laufen lassen. Bei −30 bis −40 % raus. Und dann dabei bleiben.
- **Gebühren und Slippage:** Fomo nimmt laut Reviews etwa 0,5 % pro Trade, dazu kommt die Slippage.
  Bei dünner Liquidität kann das schnell 5–10 % ausmachen. Viele kleine Trades fressen den Gewinn.
- **Nicht nachkaufen, um zu „verbilligen“:** Bei Meme-Coins geht das selten gut.
- **Die Bilanz prüfen:** `python -m memetracker bilanz` zeigt, wie sich die Signale entwickelt haben.
  Vertraue den Signalen erst, wenn sie sich über Wochen bewährt haben.

---

### Datenquellen

| Quelle | Wofür |
|---|---|
| [DexScreener API](https://docs.dexscreener.com/api/reference) | Kurse, Volumen, Trades, Liquidität, Boosts, Socials |
| [GeckoTerminal API](https://www.geckoterminal.com/dex-api) | Trending- und neue Pools, einzigartige Käufer/Verkäufer |
| [RugCheck](https://rugcheck.xyz) | Solana: Authorities, LP-Lock, Holder, Insider-Netzwerke, Rug-Historie |
| [GoPlus Security](https://gopluslabs.io) | EVM- und Solana-Contract-Checks |
| [Honeypot.is](https://honeypot.is) | EVM: echte Kauf/Verkauf-Simulation, tatsächliche Steuern |

Hintergrund-Artikel, aus denen die Checkliste mit abgeleitet ist:
[DEXTools: How to Vet Memecoin Contracts](https://www.dextools.io/tutorials/how-to-vet-memecoin-contracts-holders-risk-flags),
[DEXTools: Memecoin Checklist 2026](https://www.dextools.io/tutorials/memecoin-checklist-2026-entry-guide),
[BloFin: Solana Memecoin Rug Pull Safety](https://blofin.com/academy/education/solana-memecoin-rug-pull-safety).
Viele dieser Seiten stammen von Tool-Anbietern. Die Schwellenwerte sind Erfahrungswerte, keine Garantie.
