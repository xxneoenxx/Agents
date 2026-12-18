"""Tests für den News-Radar (ohne Netz: Feeds und APIs werden nachgebildet)."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from email.utils import format_datetime
from datetime import datetime, timezone

from memetracker.config import DEFAULTS
from memetracker.http import HttpError
from memetracker.news import (NewsTracker, coin_tokens, news_push_payload, news_telegram_text, parse_rss,
                              spike_from_search, term_matches, words)
from memetracker.scoring import evaluate

from tests.test_tracker import GREEN, clean_report, make_market

NOW = 1_796_400_000.0


def rss(items):
    """items: (Titel, Quelle oder "", Alter in Stunden)"""
    out = ['<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>']
    for title, source, hours in items:
        pub = format_datetime(datetime.fromtimestamp(NOW - hours * 3600, tz=timezone.utc))
        full = f"{title} - {source}" if source else title
        src = f'<source url="https://x.example">{source}</source>' if source else ""
        out.append(f"<item><title>{full}</title><link>https://news.example/{abs(hash(title))}</link>"
                   f"<pubDate>{pub}</pubDate>{src}</item>")
    out.append("</channel></rss>")
    return "".join(out)


class FakeHttp:
    def __init__(self, texts, jsons):
        self.texts, self.jsons, self.calls = texts, jsons, []

    def get_text(self, url, ttl=0):
        self.calls.append(url)
        for key, val in self.texts.items():
            if key in url:
                if isinstance(val, Exception):
                    raise val
                return val
        return ""

    def get_json(self, url, params=None, ttl=0):
        self.calls.append(url)
        for key, val in self.jsons.items():
            if key in url:
                return val
        return {}


FEED_GOOGLE = rss([("NSA urges post-quantum encryption upgrade", "Reuters", 2),
                   ("Tech giants race toward quantum-safe security", "CNBC", 3),
                   ("Trump signs energy bill into law", "AP News", 4),
                   ("Senate holds hearing on budget", "NPR", 5)])
FEED_CT = rss([("Coinbase declares Code Red as quantum fears grow", "", 1),
               ("Bitcoin falls below $56K after quantum warning", "", 2),
               ("Trump family token surges on new listing", "", 6)])
FEED_DECRYPT = rss([("Your coins are fine? AI firms haven't broken RSA", "", 3)])
SEARCH_QUANTUM = rss([("quantum story", "", h) for h in (1, 2, 3, 4, 5, 6, 8, 10, 12, 20, 30, 80)])
SEARCH_FLAT = rss([("story", "", h) for h in (5, 30, 50, 70, 90, 110, 130)])
WIKI = {"items": [{"articles": [{"article": "Main_Page", "views": 9_000_000},
                                {"article": "Quantum_computing", "views": 300_000},
                                {"article": "Warren_Buffett", "views": 200_000}]}]}
CG = {"coins": [{"item": {"name": "Quantum Resistant Ledger", "symbol": "QRL"}}], "categories": [{"name": "Solana Meme"}]}


def tracker(extra=None):
    texts = {"news.google.com/rss?": FEED_GOOGLE, "cointelegraph": FEED_CT, "decrypt": FEED_DECRYPT,
             "q=quantum": SEARCH_QUANTUM, "q=": SEARCH_FLAT}
    http = FakeHttp(texts, {"wikimedia": WIKI, "coingecko": CG})
    cfg = {**DEFAULTS, "news_state_file": "", **(extra or {})}
    return NewsTracker(cfg, http), http


class ParseTest(unittest.TestCase):
    def test_rss_strips_google_source_and_reads_dates(self):
        items = parse_rss(FEED_GOOGLE, "Google News", "allgemein")
        self.assertEqual(len(items), 4)
        self.assertEqual(items[0].title, "NSA urges post-quantum encryption upgrade")
        self.assertEqual(items[0].source, "Google News · Reuters")
        self.assertAlmostEqual(items[0].ts, NOW - 7200, delta=1)
        self.assertEqual(parse_rss("<kaputt", "x", "y"), [])

    def test_words_drop_filler_and_split_hyphens(self):
        self.assertEqual(words("NSA urges post-quantum encryption upgrade"), ["quantum"])
        self.assertIn("ai", words("AI firms haven't broken RSA"))
        self.assertNotIn("bitcoin", words("Bitcoin falls below $56K"))
        self.assertEqual(words("Coinbase Wrapped ZEC"), [])  # Börsen und Wrapped-Token sind kein Meme-Thema

    def test_spike_from_search(self):
        recent, ratio = spike_from_search(parse_rss(SEARCH_QUANTUM, "g", "s"), NOW)
        self.assertEqual(recent, 10)
        self.assertGreater(ratio, 2.5)
        recent, ratio = spike_from_search(parse_rss(SEARCH_FLAT, "g", "s"), NOW)
        self.assertLess(ratio, 2.5)
        saturated = rss([("ai story", "", 0.1 * i) for i in range(100)])  # Dauerthema: 100 Treffer in 10 h
        self.assertEqual(spike_from_search(parse_rss(saturated, "g", "s"), NOW), (100, 0.0))


class MatchTest(unittest.TestCase):
    def test_coin_matching(self):
        self.assertTrue(term_matches("quantum", coin_tokens("QUANTITTY", "Quantity")))
        self.assertTrue(term_matches("quantum", coin_tokens("QEPE", "Quantum Pepe")))
        self.assertTrue(term_matches("ai", coin_tokens("QAI", "Quantum AI")))
        self.assertFalse(term_matches("ai", coin_tokens("RAIN", "Rainbow")))
        self.assertFalse(term_matches("cryptography", coin_tokens("CRYPTOCAT", "Crypto Cat")))  # allgemeiner Anfang


class TrackerTest(unittest.TestCase):
    def test_refresh_ranks_quantum_and_filters_filler(self):
        tr, _http = tracker()
        topics = tr.refresh(now=NOW)
        terms = [t["term"] for t in topics]
        self.assertEqual(terms[0], "quantum")
        top = topics[0]
        self.assertTrue(top["fresh"])
        self.assertTrue(top["wiki"])
        self.assertTrue(top["coingecko"])
        self.assertGreaterEqual(top["headlines"], 4)
        for filler in ("senate", "hearing", "budget", "bill", "fears"):
            self.assertNotIn(filler, terms)
        self.assertEqual(tr.errors, {})

    def test_source_errors_do_not_break_refresh(self):
        tr, http = tracker()
        http.texts["cointelegraph"] = HttpError("weg")
        topics = tr.refresh(now=NOW)
        self.assertIn("CoinTelegraph", tr.errors)
        self.assertTrue(topics)

    def test_meme_coins_on_the_market_count(self):
        tr, _http = tracker()
        tr.observe_coins([make_market(address=f"Cat{i}", symbol=f"CAT{i}", name=f"Space Cat {i}") for i in range(4)], now=NOW)
        topics = tr.refresh(now=NOW)
        cat = next(t for t in topics if t["term"] == "cat")
        self.assertEqual(cat["meme_coins"], 4)

    def test_annotate_and_alerts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tr, _http = tracker({"news_state_file": os.path.join(tmp, "news.json")})
            tr.refresh(now=NOW)
            ev = evaluate(make_market(symbol="QPEPE", name="Quantum Pepe"), clean_report(holders=5000), DEFAULTS, GREEN)
            other = evaluate(make_market(address="Other", symbol="BONKO", name="Bonko"), clean_report(), DEFAULTS, GREEN)
            tr.annotate([ev, other])
            self.assertEqual(ev.news["term"], "quantum")
            self.assertIsNone(other.news)
            self.assertEqual(ev.to_dict()["news"]["label"], "Quantum")
            alerts = tr.due_alerts(now=NOW)
            self.assertIn("quantum", [a["term"] for a in alerts])
            self.assertEqual(alerts[0]["coins"][0]["symbol"], "QPEPE")
            self.assertEqual(tr.due_alerts(now=NOW + 60), [])  # nicht doppelt
            with open(os.path.join(tmp, "news.json"), encoding="utf-8") as fh:
                self.assertIn("quantum", json.load(fh))
            again, _ = tracker({"news_state_file": os.path.join(tmp, "news.json")})
            again.refresh(now=NOW + 120)
            self.assertNotIn("quantum", [a["term"] for a in again.due_alerts(now=NOW + 120)])  # übersteht Neustart

    def test_alert_needs_fresh_topic_or_meme_coins(self):
        tr, _http = tracker()
        tr.topics = [{"term": "senate", "label": "Senate", "score": 90, "fresh": False, "meme_coins": 0,
                      "headlines": 9, "sources": ["A"], "examples": [], "coins": []}]
        self.assertEqual(tr.due_alerts(now=NOW), [])

    def test_evergreen_topics_repeat_only_on_a_real_spike(self):
        tr, _http = tracker()
        ai = {"term": "ai", "label": "AI", "score": 80, "fresh": False, "meme_coins": 6, "headlines": 6,
              "sources": ["A", "B"], "examples": [], "coins": []}
        tr.topics = [ai]
        self.assertEqual([a["term"] for a in tr.due_alerts(now=NOW)], ["ai"])       # erstes Mal: ja
        self.assertEqual(tr.due_alerts(now=NOW + 13 * 3600), [])                     # nur Meme-Coins, kein Sprung
        tr.topics = [{**ai, "fresh": True}]
        self.assertEqual(tr.due_alerts(now=NOW + 20 * 3600), [])                     # Sprung, aber < 24 h
        self.assertEqual([a["term"] for a in tr.due_alerts(now=NOW + 25 * 3600)], ["ai"])  # Sprung nach 24 h
        tr.topics = [ai]
        self.assertEqual([a["term"] for a in tr.due_alerts(now=NOW + 25 * 3600 + 4 * 86400)], ["ai"])  # nach 3 Tagen neu

    def test_generic_news_words_are_no_topics(self):
        from memetracker.news import words
        found = set(words("Judge orders ICE to release student; iPhone material orders rise"))
        self.assertFalse(found & {"orders", "order", "material", "judge", "rise"})

    def test_disabled(self):
        tr, http = tracker({"news": {**DEFAULTS["news"], "enabled": False}})
        self.assertFalse(tr.due(now=NOW))
        self.assertEqual(tr.due_alerts(now=NOW), [])

    def test_texts(self):
        tp = {"term": "quantum", "label": "Quantum", "score": 92, "headlines": 15, "sources": ["Decrypt", "CoinTelegraph"],
              "fresh": True, "spike": 20.1, "wiki": False, "coingecko": True, "meme_coins": 7,
              "examples": [{"title": "NSA urges <post-quantum>", "source": "Reuters", "link": "https://n.example/1"}],
              "coins": [{"symbol": "QPEPE", "chain": "solana", "address": "A", "signal": "WATCH"}]}
        push = news_push_payload(tp)
        self.assertEqual(push["title"], "📰 Meme-Thema in den News: Quantum")
        self.assertIn("$QPEPE", push["body"])
        self.assertIn("Kein Kaufsignal", push["body"])
        tg = news_telegram_text(tp)
        self.assertIn("&lt;post-quantum&gt;", tg)
        self.assertIn("7 neue Coins", tg)


class ServerPayloadTest(unittest.TestCase):
    def test_payload_contains_topics(self):
        from memetracker.scanner import ScanResult
        from memetracker.server import build_payload
        tr, _http = tracker()
        tr.refresh(now=NOW)
        out = build_payload(ScanResult(), tr)
        self.assertEqual(out["news"]["topics"][0]["term"], "quantum")
        self.assertIn("example", out["news"]["topics"][0])
        self.assertNotIn("news", build_payload(ScanResult()))


if __name__ == "__main__":
    unittest.main()
