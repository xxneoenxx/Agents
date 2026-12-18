"""News-Radar: erkennt Themen mit Meme-Coin-Potenzial in den Nachrichten und gleicht sie mit Coins ab.

Quellen (ohne Anmeldung): Google News (Top-Meldungen und Suche), CoinTelegraph, Decrypt, die meistgelesenen
Wikipedia-Artikel des Vortags, die CoinGecko-Trends und die Namen der Coins, die der Radar gerade sieht.

Ablauf:
1. Schlagzeilen sammeln und in Begriffe zerlegen (ohne Füllwörter).
2. Begriffe bewerten: in wie vielen Schlagzeilen und Quellen, Meme-Nähe (Tiere, Promis, Hype-Technik …),
   Wikipedia- und CoinGecko-Trend, wie viele neue Coins den Begriff schon im Namen tragen.
3. Für die besten Kandidaten per Google-News-Suche prüfen, ob das Thema gerade hochkocht: Schlagzeilen der
   letzten 24 h im Vergleich zum Tagesschnitt der Woche davor.
4. Coins mit passendem Namen bekommen einen News-Indikator. Wird ein Thema neu heiß, kommt eine Meldung.

Der Indikator ändert das Kaufsignal nicht. Rückwirkend über 5 Papiertest-Phasen (3.12., fast nur das Thema
"Quantum") schwankten Coins mit News-Thema stärker (Ø Hoch in 10 min +11,8 % statt +7,9 %), wurden aber dreimal so
oft ausgeräumt (7,1 % statt 2,3 %) und lagen im Schnitt nicht besser. Er wird mitgeloggt, damit spätere
Papiertests mit mehr Themen zeigen können, ob Coins mit News-Thema anders laufen.
"""
from __future__ import annotations

import email.utils
import html
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from typing import Any, Callable, Deque, Dict, Iterable, List, Optional, Set, Tuple

from .http import HttpClient, HttpError

FEEDS: Tuple[Tuple[str, str, str], ...] = (
    ("Google News", "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en", "allgemein"),
    ("CoinTelegraph", "https://cointelegraph.com/rss", "krypto"),
    ("Decrypt", "https://decrypt.co/feed", "krypto"),
)
GNEWS_SEARCH = "https://news.google.com/rss/search?q={q}+when:7d&hl=en-US&gl=US&ceid=US:en"
WIKI_TOP = "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/{date}"
COINGECKO_TRENDING = "https://api.coingecko.com/api/v3/search/trending"

# Füllwörter und Nachrichten-Allerweltswörter (englisch, dazu ein paar deutsche)
STOPWORDS: Set[str] = set("""
a about above after again against ago all almost also amid among an and another any are around as at away back
be became because been before being below between beyond big both but by can cannot could did does doing done down
during each early either else even ever every few for from further get gets getting give given gives go goes going
got had has have having he her here hers him his how however if in inside into is it its itself just last late
later least less let like likely made make makes making many may me might more most much must my near nearly need
needs never new news next no nor not now of off often on once one only onto or other others our out over own part
per perhaps put rather really said same say says see seen set several shall she should show shows since so some
soon still such take takes taking than that the their them then there these they thing things this those though
through thus to today too toward towards under until up upon us use used uses using very via want wants was way
we well went were what when where whether which while who whom whose why will with within without would yet you
your yours year years week weeks day days month months time times first second third top latest live update updates
report reports reported according says said told tells amid after against hit hits set sets back amid call calls
called plan plans move moves deal deals talk talks look looks keep keeps come comes came gets got help helps start
starts end ends high higher low lower record million billion trillion percent price prices market markets stock
stocks share shares people man woman men women world state states city country government official officials
president former chief group company companies firm firms industry business data video photos watch opinion
analysis review best worst need here's what's it's don't can't won't isn't new york
crypto cryptocurrency bitcoin btc ethereum eth token tokens coin coins blockchain trading traders trader investors
investor investment fund funds etf etfs exchange exchanges onchain defi web3 sec rally drops drop surges surge falls
fall rises rise gains gain loses loss jumps jump slides slide soars soar plunges plunge today’s here’s
der die das und oder aber mit von für auf ist sind ein eine einer eines dem den des im am zum zur nach bei aus wie
fear fears fearing concern concerns worry worries warn warns warned warning warnings urge urges urged push pushes
pushed join joins joined unveil unveils unveiled declare declares declared reveal reveals revealed announce announces
announced launch launches launched sign signs signed bill bills law laws rule rules ruled ruling court judge case cases
hearing hearings takeaways despite security secure risk risks threat threats attack attacks crash crashes breaks break
broke below above under higher lower again ahead amid among across major minor key huge massive biggest largest
post pre anti pro plus vs versus could should would might really still even ever never always become becomes officials
says say think thinks expect expects expected expert experts analyst analysts sources source claims claim claimed
report reporting reporter series season episode film movie show shows star stars game games team teams player players
win wins won lose lost loses vote votes voters senate house congress democrats republicans party parties minister
orders order ordered rumor rumors rumours futures meeting meetings federal block blocks blocked permit permits
permitting infrastructure material materials
police killed dies died death deaths dead attack war wars army military troops strike strikes shooting fire fires
storm weather health care school schools students family families life lives home homes work workers jobs job
money cash pay pays paid cost costs tax taxes billions millions trillions value worth funding raises raise raised
upgrade upgrades plan plans protections protection quantum-safe resistant safe cyber encryption cryptography crypto's
digital assets asset network networks protocol protocols wallet wallets miner miners mining treasury reserve
coinbase binance kraken bybit okx bitget kucoin wrapped bridged stablecoin stablecoins usdc usdt tether circle
immediate immediately sudden suddenly rapid quick quickly fast faster slow slower full fully final finally early
""".split())
# Kurze Begriffe, die trotzdem zählen
SHORT_OK: Set[str] = {"ai", "agi", "ufo", "uap", "nft", "cat", "dog", "ape", "elon", "x"}

# Nähe zu Meme-Coins: Tiere, Internet-Kultur, Promis, Hype-Technik, Großereignisse
MEME_WORDS: Set[str] = set("""
cat cats kitten dog dogs puppy doge shiba inu frog pepe penguin pengu monkey ape apes gorilla chimp bear bull bulls
hamster goat fish duck pig cow horse tiger lion panda owl bird seal otter whale shark hippo capybara raccoon fox wolf
moo deng meme memes viral tiktok trend trending internet mascot cartoon anime emoji
trump musk elon biden vance kamala harris obama kanye ye drake swift taylor beyonce rihanna putin zelensky xi pope
mrbeast pewdiepie snoop ronaldo messi lebron
ai agi robot robots robotics optimus grok chatgpt openai claude gemini anthropic nvidia tesla spacex starship mars moon
alien aliens ufo uap quantum superintelligence humanoid neuralink
christmas santa halloween thanksgiving olympics worldcup superbowl election coronation
""".split())
ARTICLE_SKIP = ("Main_Page", "Special:", "Wikipedia:", "Portal:", "File:", "Help:", "Deaths_in_", "List_of_",
                "Template:", "Category:", "User:", ".xxx", "XXX", "Pornhub", "Bible")

_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")


@dataclass
class Headline:
    title: str
    source: str
    kind: str
    link: str = ""
    ts: Optional[float] = None


def words(text: str) -> List[str]:
    """Begriffe einer Schlagzeile: klein, ohne Füllwörter, Bindestriche getrennt (post-quantum -> post, quantum)."""
    out = []
    for w in _WORD.findall(text.lower().replace("’", "'")):
        w = w.split("'")[0]
        if w in STOPWORDS or w.isdigit():
            continue
        if len(w) < 4 and w not in SHORT_OK:
            continue
        out.append(w)
    return out


def coin_tokens(symbol: str, name: str = "") -> Set[str]:
    """Bestandteile von Symbol und Name eines Coins (klein geschrieben, nur Buchstaben/Ziffern)."""
    toks = set(re.findall(r"[a-z0-9]+", f"{symbol} {name}".lower()))
    joined = re.sub(r"[^a-z0-9]", "", (symbol or "").lower())
    if joined:
        toks.add(joined)
    return {t for t in toks if len(t) >= 2}


# Wortanfänge, die in vielen Coin-Namen stecken: Hier zählt nur das ganze Wort, kein gemeinsamer Anfang
GENERIC_PREFIXES = {"crypt", "token", "block", "chain", "excha", "trade", "price", "marke", "secur", "digit", "finan",
                    "money", "inves", "walle", "bitco", "ether", "solan", "binan", "coinb", "doges", "memec", "super",
                    "inter", "world", "globa", "natio", "unite", "power", "smart", "first", "golde", "inter"}


def term_matches(term: str, tokens: Iterable[str]) -> bool:
    """Passt ein Thema zu einem Coin? Gleiches Wort oder gemeinsamer Anfang von mindestens 5 Buchstaben
    (quantum ~ QUANTITTY). Kurze Begriffe wie "ai" und allgemeine Wortanfänge nur als ganzes Wort."""
    prefix = len(term) >= 5 and term[:5] not in GENERIC_PREFIXES
    for tok in tokens:
        if tok == term:
            return True
        if prefix and len(tok) >= 5 and tok[:5] == term[:5]:
            return True
    return False


def parse_rss(text: str, source: str, kind: str) -> List[Headline]:
    """RSS 2.0 (Google News, CoinTelegraph, Decrypt). Bei Google News steht die Quelle hinter " - " im Titel."""
    out: List[Headline] = []
    if not text:
        return out
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return out
    for item in root.iter("item"):
        title = html.unescape((item.findtext("title") or "").strip())
        if not title:
            continue
        src = (item.findtext("source") or "").strip()
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3]
        ts = None
        pub = item.findtext("pubDate")
        if pub:
            try:
                ts = email.utils.parsedate_to_datetime(pub).timestamp()
            except (TypeError, ValueError):
                ts = None
        out.append(Headline(title=title, source=f"{source} · {src}" if src else source, kind=kind,
                            link=(item.findtext("link") or "").strip(), ts=ts))
    return out


def spike_from_search(headlines: List[Headline], now: Optional[float] = None) -> Tuple[int, float]:
    """(Schlagzeilen der letzten 24 h, Verhältnis zum Tagesschnitt der 6 Tage davor).

    Google News liefert höchstens 100 Treffer. Liegen (fast) alle in den letzten 24 h, ist der Begriff ein Dauerthema
    wie "AI" oder ein riesiges Ereignis – der Wochenschnitt ist dann nicht messbar, das Verhältnis zählt als 0.
    """
    now = time.time() if now is None else now
    recent = sum(1 for h in headlines if h.ts and now - h.ts <= 86400)
    before = sum(1 for h in headlines if h.ts and 86400 < now - h.ts <= 7 * 86400)
    if len(headlines) >= 95 and before <= 2:
        return recent, 0.0
    per_day = before / 6
    return recent, recent / max(per_day, 1.0)


class NewsTracker:
    """Sammelt Schlagzeilen, bewertet Themen und gleicht sie mit Coins ab."""

    def __init__(self, cfg: Dict[str, Any], http: Optional[HttpClient] = None) -> None:
        self.cfg = dict(cfg.get("news") or {})
        self.http = http or HttpClient()
        self.enabled = bool(self.cfg.get("enabled", True))
        self.topics: List[Dict[str, Any]] = []
        self.updated = 0.0
        self.errors: Dict[str, str] = {}
        self.source_counts: Dict[str, int] = {}
        self._coin_names: Deque[Tuple[float, str, Set[str]]] = deque(maxlen=5000)
        self._search_cache: Dict[str, Tuple[float, int, float]] = {}
        self.state_path = cfg.get("news_state_file") or ""
        self.alerted: Dict[str, float] = self._load_state()
        self._recent_alerts: Deque[float] = deque(maxlen=50)

    # ------------------------------------------------------------------ Zustand
    def _load_state(self) -> Dict[str, float]:
        if self.state_path and os.path.exists(self.state_path):
            try:
                with open(self.state_path, "r", encoding="utf-8") as fh:
                    return {k: float(v) for k, v in (json.load(fh) or {}).items()}
            except (OSError, ValueError, TypeError):
                return {}
        return {}

    def _save_state(self) -> None:
        if not self.state_path:
            return
        # relativ zum jüngsten Alarm (nicht zur Uhr): sonst würde ein Zustand mit festen Zeitstempeln (Tests, Uhr
        # verstellt) beim Speichern komplett verworfen
        cutoff = min(time.time(), max(self.alerted.values(), default=time.time())) - 3 * 86400
        data = {k: v for k, v in self.alerted.items() if v > cutoff}
        tmp = self.state_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.replace(tmp, self.state_path)
        except OSError:
            pass

    # ------------------------------------------------------------------ Eingänge
    def observe_coins(self, markets: Iterable[Any], now: Optional[float] = None) -> None:
        """Namen der Coins merken, die der Radar sieht (für "Meme-Thema am Markt": viele neue Coins mit Begriff X)."""
        now = time.time() if now is None else now
        seen = {key for _, key, _ in self._coin_names}
        for m in markets:
            m = getattr(m, "market", m)
            key = getattr(m, "key", None)
            if not key or key in seen:
                continue
            seen.add(key)
            self._coin_names.append((now, key, coin_tokens(getattr(m, "symbol", "") or "", getattr(m, "name", "") or "")))

    def due(self, now: Optional[float] = None) -> bool:
        now = time.time() if now is None else now
        return self.enabled and now - self.updated >= float(self.cfg.get("refresh_minutes", 15)) * 60

    def _fetch_feeds(self, now: float) -> List[Headline]:
        max_age = float(self.cfg.get("max_age_hours", 36)) * 3600
        out: List[Headline] = []
        for name, url, kind in FEEDS:
            try:
                items = parse_rss(self.http.get_text(url, ttl=300), name, kind)
            except HttpError as exc:
                self.errors[name] = str(exc)[:200]
                continue
            items = [h for h in items if not h.ts or now - h.ts <= max_age]
            self.source_counts[name] = len(items)
            out.extend(items)
        return out

    def _fetch_wiki(self, now: float) -> Dict[str, int]:
        date = time.strftime("%Y/%m/%d", time.gmtime(now - 86400))
        try:
            data = self.http.get_json(WIKI_TOP.format(date=date), ttl=3600) or {}
        except HttpError as exc:
            self.errors["Wikipedia"] = str(exc)[:200]
            return {}
        arts = ((data.get("items") or [{}])[0].get("articles") or [])
        terms: Dict[str, int] = {}
        kept = 0
        for a in arts:
            title = a.get("article") or ""
            if any(title.startswith(p) or p in title for p in ARTICLE_SKIP):
                continue
            kept += 1
            for w in words(title.replace("_", " ")):
                terms[w] = max(terms.get(w, 0), int(a.get("views") or 0))
            if kept >= int(self.cfg.get("wiki_top", 40)):
                break
        self.source_counts["Wikipedia"] = kept
        return terms

    def _fetch_coingecko(self) -> Set[str]:
        try:
            data = self.http.get_json(COINGECKO_TRENDING, ttl=600) or {}
        except HttpError as exc:
            self.errors["CoinGecko"] = str(exc)[:200]
            return set()
        terms: Set[str] = set()
        coins = data.get("coins") or []
        for c in coins:
            item = c.get("item") or {}
            terms.update(words(f"{item.get('name', '')} {item.get('symbol', '')}"))
        for cat in data.get("categories") or []:
            terms.update(words(cat.get("name") or ""))
        self.source_counts["CoinGecko"] = len(coins)
        return terms

    def _search_spike(self, term: str, now: float) -> Tuple[int, float]:
        hit = self._search_cache.get(term)
        if hit and hit[0] > now:
            return hit[1], hit[2]
        try:
            text = self.http.get_text(GNEWS_SEARCH.format(q=urllib.parse.quote(term)), ttl=1800)
            recent, ratio = spike_from_search(parse_rss(text, "Google News", "suche"), now)
        except HttpError as exc:
            self.errors["Google-News-Suche"] = str(exc)[:200]
            recent, ratio = 0, 0.0
        self._search_cache[term] = (now + 1800, recent, ratio)
        return recent, ratio

    # ------------------------------------------------------------------ Bewertung
    def refresh(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        now = time.time() if now is None else now
        self.errors = {}
        headlines = self._fetch_feeds(now)
        wiki = self._fetch_wiki(now)
        trending = self._fetch_coingecko()
        self.topics = self.score_topics(headlines, wiki, trending, now)
        self.updated = now
        return self.topics

    def _meta_counts(self, now: float) -> Counter:
        """Wie viele verschiedene Coins der letzten 3 h tragen einen Begriff im Namen?"""
        horizon = now - float(self.cfg.get("meta_hours", 3)) * 3600
        cnt: Counter = Counter()
        for ts, _key, toks in self._coin_names:
            if ts < horizon:
                continue
            for t in {t for t in toks if (len(t) >= 4 or t in SHORT_OK) and t not in STOPWORDS}:
                cnt[t] += 1
        return cnt

    def score_topics(self, headlines: List[Headline], wiki: Dict[str, int], trending: Set[str],
                     now: Optional[float] = None, check_spikes: bool = True) -> List[Dict[str, Any]]:
        now = time.time() if now is None else now
        df: Counter = Counter()
        sources: Dict[str, Set[str]] = defaultdict(set)
        kinds: Dict[str, Set[str]] = defaultdict(set)
        examples: Dict[str, List[Headline]] = defaultdict(list)
        forms: Dict[str, Counter] = defaultdict(Counter)
        for h in headlines:
            for w in set(words(h.title)):
                df[w] += 1
                sources[w].add(h.source.split(" · ")[0])
                kinds[w].add(h.kind)
                if len(examples[w]) < 3:
                    examples[w].append(h)
            for raw in re.findall(r"[A-Za-z0-9]+", h.title):
                forms[raw.lower()][raw] += 1
        meta = self._meta_counts(now)
        cands = set(t for t, n in df.items() if n >= 2)
        cands |= {t for t in df if t in wiki or t in trending or meta.get(t, 0) >= 2}
        cands |= {t for t, n in meta.items() if n >= int(self.cfg.get("meta_min_coins", 3))}

        def base(t: str) -> float:
            s = 10 * min(df.get(t, 0), 5)
            s += 8 * max(0, len(kinds.get(t, ())) - 1)
            s += 15 if t in MEME_WORDS else 0
            s += 10 if t in wiki else 0
            s += 10 if t in trending else 0
            s += min(25, 6 * meta.get(t, 0))
            return s

        def memeish(t: str) -> bool:
            return t in MEME_WORDS or meta.get(t, 0) >= 1 or t in trending or t in wiki

        def weighted(t: str) -> float:
            return base(t) * (1.0 if memeish(t) else 0.6)

        ranked = sorted(cands, key=lambda t: (-weighted(t), t))[: int(self.cfg.get("max_candidates", 25))]
        n_spike = int(self.cfg.get("spike_checks", 8))
        topics: List[Dict[str, Any]] = []
        for i, t in enumerate(ranked):
            recent, ratio = (self._search_spike(t, now) if check_spikes and i < n_spike else (0, 0.0))
            score = (base(t) + min(20.0, 4 * ratio)) * (1.0 if memeish(t) else 0.6)
            label = forms[t].most_common(1)[0][0] if forms.get(t) else t.capitalize()
            if label.islower():
                label = label.capitalize()
            topics.append({
                "term": t, "label": label, "score": int(min(100, round(score))),
                "headlines": df.get(t, 0), "sources": sorted(sources.get(t, ())),
                "kinds": sorted(kinds.get(t, ())), "wiki": t in wiki, "coingecko": t in trending,
                "meme_word": t in MEME_WORDS, "meme_coins": meta.get(t, 0),
                "search_24h": recent, "spike": round(ratio, 1), "fresh": ratio >= float(self.cfg.get("fresh_ratio", 2.5)),
                "examples": [{"title": h.title, "source": h.source, "link": h.link, "ts": h.ts} for h in examples.get(t, [])],
                "coins": [],
            })
        min_score = int(self.cfg.get("min_topic_score", 35))
        topics = [tp for tp in topics if tp["score"] >= min_score]
        topics.sort(key=lambda tp: (-tp["score"], tp["term"]))
        return topics[: int(self.cfg.get("max_topics", 12))]

    # ------------------------------------------------------------------ Coins
    def match(self, symbol: str, name: str = "") -> Optional[Dict[str, Any]]:
        toks = coin_tokens(symbol, name)
        min_score = int(self.cfg.get("min_match_score", 40))
        for tp in self.topics:  # schon nach Punkten sortiert
            if tp["score"] >= min_score and term_matches(tp["term"], toks):
                return tp
        return None

    def annotate(self, evaluations: Iterable[Any]) -> None:
        """Setzt ``ev.news`` für Coins, deren Name zu einem heißen Thema passt, und merkt sie beim Thema."""
        for tp in self.topics:
            tp["coins"] = []
        for ev in evaluations:
            m = ev.market
            tp = self.match(m.symbol or "", m.name or "")
            if tp is None:
                ev.news = None
                continue
            ex = tp["examples"][0] if tp["examples"] else None
            ev.news = {"term": tp["term"], "label": tp["label"], "score": tp["score"], "headlines": tp["headlines"],
                       "sources": tp["sources"], "fresh": tp["fresh"], "meme_coins": tp["meme_coins"], "example": ex}
            if len(tp["coins"]) < 8:
                tp["coins"].append({"symbol": m.symbol, "chain": m.chain, "address": m.address, "signal": ev.signal})

    def due_alerts(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Themen, die gerade neu heiß sind: genug Punkte UND frisch hochkochend oder schon als Meme-Coins am Markt.
        Je Thema höchstens alle 12 h, insgesamt höchstens 3 Meldungen pro Stunde."""
        now = time.time() if now is None else now
        if not self.enabled:
            return []
        min_score = int(self.cfg.get("alert_score", 70))
        repeat = float(self.cfg.get("alert_repeat_hours", 12)) * 3600
        per_hour = int(self.cfg.get("alerts_per_hour", 3))
        out = []
        for tp in self.topics:
            if tp["score"] < min_score:
                continue
            if not (tp["fresh"] or tp["meme_coins"] >= int(self.cfg.get("meta_min_coins", 3))):
                continue
            last = self.alerted.get(tp["term"], 0)
            if now - last < repeat:
                continue
            # Dauerbrenner (z. B. "AI", "Trump"): in den letzten 3 Tagen schon gemeldet -> erneut nur bei einem echten
            # Sprung in der Suche und höchstens einmal am Tag, sonst kämen dieselben Themen jeden halben Tag wieder.
            if last and now - last < 3 * 86400 and (not tp["fresh"] or now - last < 24 * 3600):
                continue
            if sum(1 for t in self._recent_alerts if now - t < 3600) >= per_hour:
                break
            self.alerted[tp["term"]] = now
            self._recent_alerts.append(now)
            out.append(tp)
        if out:
            self._save_state()
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {"enabled": self.enabled, "updated": self.updated, "topics": self.topics,
                "sources": self.source_counts, "errors": self.errors}


def topic_line(tp: Dict[str, Any]) -> str:
    """Kurzbeschreibung eines Themas für Konsole, Telegram und Push."""
    bits = [f"{tp['headlines']} Schlagzeilen" if tp.get("headlines") else None,
            f"{len(tp['sources'])} Quellen" if len(tp.get("sources") or []) > 1 else None,
            f"Suche {tp['spike']:g}× über Wochenschnitt" if tp.get("fresh") else None,
            "Wikipedia-Trend" if tp.get("wiki") else None, "CoinGecko-Trend" if tp.get("coingecko") else None,
            f"{tp['meme_coins']} neue Coins mit dem Namen" if tp.get("meme_coins", 0) >= 2 else None]
    return " · ".join(b for b in bits if b)


def news_push_payload(tp: Dict[str, Any]) -> Dict[str, Any]:
    coins = ", ".join(f"${c['symbol']}" for c in tp.get("coins", [])[:4])
    body = topic_line(tp)
    body += f"\nCoins dazu im Radar: {coins}" if coins else "\nNoch kein passender Coin im Radar – achte auf neue Coins."
    body += "\nKein Kaufsignal: Zu heißen Themen starten auch viele Nachahmer-Coins."
    return {"title": f"📰 Meme-Thema in den News: {tp['label']}", "body": body,
            "url": "/#/signale", "tag": f"news:{tp['term']}", "signal": "WATCH"}


def news_telegram_text(tp: Dict[str, Any]) -> str:
    e = html.escape
    lines = [f"📰 <b>Meme-Thema in den News: {e(tp['label'])}</b>", e(topic_line(tp))]
    for ex in tp.get("examples", [])[:2]:
        link = ex.get("link") or ""
        title = e(ex.get("title", ""))
        lines.append(f'• <a href="{e(link)}">{title}</a> ({e(ex.get("source", ""))})' if link else f"• {title}")
    coins = ", ".join(f"${e(c['symbol'])}" for c in tp.get("coins", [])[:6])
    lines.append(f"Coins dazu im Radar: {coins}" if coins else "Noch kein passender Coin im Radar.")
    lines.append("<i>Kein Kaufsignal: Zu heißen Themen starten auch viele Nachahmer- und Betrugs-Coins.</i>")
    return "\n".join(lines)


def update_news(news: "NewsTracker", result: Any, say: Callable[[str, bool], None]) -> None:
    """Coin-Namen merken, News bei Bedarf neu laden und Coins mit passendem Thema markieren."""
    if not news.enabled:
        return
    news.observe_coins(list(result.evaluations) + [m for m, _reason in result.rejected])
    if news.due():
        try:
            news.refresh()
            if news.topics:
                say("📰 News-Themen: " + ", ".join(f"{t['label']} ({t['score']})" for t in news.topics[:5]), False)
        except Exception as exc:  # News dürfen den Radar nie aufhalten
            news.updated = time.time()
            say(f"News-Abruf fehlgeschlagen: {exc}", True)
    news.annotate(result.evaluations)


def dispatch_news(news: "NewsTracker", cfg: Dict[str, Any], http: Any, telegram: bool = False, push: Any = None,
                  say: Callable[[str, bool], None] = lambda msg, err: None) -> List[Dict[str, Any]]:
    """Neu heiße Meme-Themen per Telegram und Push melden (an alle angemeldeten Geräte)."""
    hits = news.due_alerts()
    tg = cfg["telegram"]
    for tp in hits:
        say(f"📰 Meme-Thema in den News: {tp['label']} ({tp['score']} Punkte)", False)
        if telegram:
            from .alerts import send_telegram
            err = send_telegram(http, tg["bot_token"], tg["chat_id"], news_telegram_text(tp))
            if err:
                say(f"Telegram-Fehler: {err}", True)
        if push is not None:
            # STRONG_BUY als Stufe, damit die Meldung jedes angemeldete Gerät erreicht (News sind kein Kaufsignal)
            reached = push.notify_payload(news_push_payload(tp), "STRONG_BUY")
            if reached:
                say(f"→ Push an {reached} Gerät(e) gesendet: Thema {tp['label']}", False)
    return hits
