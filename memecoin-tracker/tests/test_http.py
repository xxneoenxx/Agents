"""HTTP-Client und Honeypot.is: Netzfehler werden zu HttpError, unbekannte Pools werden gemerkt."""
from __future__ import annotations

import http.client
import unittest
import urllib.error
from unittest import mock

from memetracker.http import HttpClient, HttpError
from memetracker.sources import Honeypot, PoolUnknown


class HttpClientErrorTest(unittest.TestCase):
    def test_broken_connection_becomes_http_error_after_retries(self):
        """Eine mitten in der Antwort abgebrochene Verbindung (IncompleteRead) darf nicht an ``except HttpError``
        vorbeirutschen."""
        client = HttpClient(retries=2)
        with mock.patch("urllib.request.urlopen", side_effect=http.client.IncompleteRead(b"")) as urlopen, \
                mock.patch("memetracker.http.time.sleep"):
            with self.assertRaises(HttpError) as ctx:
                client.get_json("https://example.invalid/kurse")
        self.assertEqual(urlopen.call_count, 3)
        self.assertIsNone(ctx.exception.status)
        self.assertIn("IncompleteRead", str(ctx.exception))

    def test_not_found_keeps_status_and_is_not_retried(self):
        client = HttpClient(retries=2)
        err = urllib.error.HTTPError("https://example.invalid/x", 404, "Not Found", hdrs=None, fp=None)
        with mock.patch("urllib.request.urlopen", side_effect=err) as urlopen, \
                mock.patch("memetracker.http.time.sleep"):
            with self.assertRaises(HttpError) as ctx:
                client.get_json("https://example.invalid/x")
        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(ctx.exception.status, 404)


class FakeHttp:
    def __init__(self, status=404):
        self.calls = []
        self.status = status

    def get_json(self, url, params=None, ttl=0):
        self.calls.append(dict(params or {}))
        raise HttpError("GET IsHoneypot fehlgeschlagen: HTTP Error 404: Not Found", status=self.status)


class HoneypotUnknownPoolTest(unittest.TestCase):
    def test_unknown_pool_is_remembered(self):
        http = FakeHttp()
        hp = Honeypot(http)
        token, pair = "0xB9e0d9386Fc63a6a0a8e292b0955F4122bCf4444", "0xd12DE7f5D07517e18a814BbE560410488b94D908"
        with self.assertRaises(PoolUnknown):
            hp.check("bsc", token, pair, now=1000)
        self.assertEqual(len(http.calls), 2)              # mit und ohne Pool gefragt
        with self.assertRaises(PoolUnknown):
            hp.check("bsc", token.lower(), pair, now=1000 + 600)
        self.assertEqual(len(http.calls), 2)              # 30 min lang nicht erneut gefragt
        with self.assertRaises(PoolUnknown):
            hp.check("bsc", token, pair, now=1000 + Honeypot.UNKNOWN_TTL + 1)
        self.assertEqual(len(http.calls), 4)

    def test_v4_pool_id_is_not_sent_as_pair(self):
        http = FakeHttp()
        pool_id = "0x" + "d7" * 32                         # 32-Byte-Pool-ID (Uniswap V4 / Pancake Infinity)
        with self.assertRaises(PoolUnknown):
            Honeypot(http).check("base", "0xCC0a1C06BA0Ced2526c8919769CA166575D7CCC0", pool_id, now=0)
        self.assertEqual(len(http.calls), 1)
        self.assertNotIn("pair", http.calls[0])

    def test_outage_is_not_mistaken_for_unknown_pool(self):
        http = FakeHttp(status=None)
        with self.assertRaises(HttpError) as ctx:
            Honeypot(http).check("bsc", "0xB9e0d9386Fc63a6a0a8e292b0955F4122bCf4444", now=0)
        self.assertNotIsInstance(ctx.exception, PoolUnknown)


if __name__ == "__main__":
    unittest.main()
