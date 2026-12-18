"""Tests für Web Push und den App-Server (offline). Start: python -m unittest -v"""
from __future__ import annotations

import copy
import json
import os
import stat
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from memetracker import webpush
from memetracker.alerts import AlertState, dispatch_signals
from memetracker.config import DEFAULTS
from memetracker.scoring import evaluate
from memetracker.server import AppContext, PushManager, create_server, load_secrets, normalize_key, push_payload

from tests.test_tracker import clean_report, make_market

APPLE = "https://web.push.apple.com/QGuQyavXutnMNwsK9gHPJBDUOHW1vPp8hOGpRYQq5mgJ"


def receiver():
    """Simuliert ein Gerät: Schlüsselpaar + auth-Secret, wie es der Browser erzeugt."""
    key = webpush.generate_private_key()
    auth = os.urandom(16)
    sub = {"endpoint": APPLE, "keys": {"p256dh": webpush.b64url_encode(webpush.public_key_bytes(key)),
                                       "auth": webpush.b64url_encode(auth)}}
    return key, sub


class FakeResponse:
    def __init__(self, status=201, body=b""):
        self.status = status
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class WebPushTest(unittest.TestCase):
    def test_rfc8291_vector(self):
        as_priv = webpush.private_key_from_raw(webpush.b64url_decode("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"))
        ua_pub = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
        body = webpush.encrypt(b"When I grow up, I want to be a watermelon", ua_pub, "BTBZMqHH6r4Tts7J_aSIgg",
                               salt=webpush.b64url_decode("DGv6ra1nlYgDCS1FRnbzlw"), sender_private=as_priv)
        self.assertEqual(webpush.b64url_encode(body),
                         "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6"
                         "TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Q"
                         "ulcy4a-fN")

    def test_vapid_header_is_valid_es256_jwt(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

        key = webpush.generate_private_key()
        header = webpush.vapid_header(APPLE, key, "mailto:test@example.org")
        token = header.split("t=")[1].split(",")[0]
        k = header.split("k=")[1]
        self.assertEqual(webpush.b64url_decode(k), webpush.public_key_bytes(key))
        head_b64, claims_b64, sig_b64 = token.split(".")
        claims = json.loads(webpush.b64url_decode(claims_b64))
        self.assertEqual(claims["aud"], "https://web.push.apple.com")
        self.assertEqual(claims["sub"], "mailto:test@example.org")
        self.assertLess(claims["exp"] - time.time(), 3600)
        sig = webpush.b64url_decode(sig_b64)
        der = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
        key.public_key().verify(der, f"{head_b64}.{claims_b64}".encode(), ec.ECDSA(hashes.SHA256()))  # wirft bei Fehler

    def test_send_encrypts_for_device(self):
        device_key, sub = receiver()
        server_key = webpush.generate_private_key()
        captured = {}

        def fake_urlopen(req, timeout=0):
            captured["req"] = req
            return FakeResponse(201)

        with mock.patch("memetracker.webpush.urllib.request.urlopen", fake_urlopen):
            status, _ = webpush.send(sub, {"title": "Hallo", "body": "Ä🚀"}, server_key, "mailto:a@b.de")
        self.assertEqual(status, 201)
        req = captured["req"]
        self.assertEqual(req.full_url, APPLE)
        self.assertEqual(req.get_header("Content-encoding"), "aes128gcm")
        self.assertTrue(req.get_header("Authorization").startswith("vapid t="))
        self.assertEqual(req.get_header("Ttl"), "3600")
        plain = webpush.decrypt(req.data, device_key, sub["keys"]["auth"])
        self.assertEqual(json.loads(plain), {"title": "Hallo", "body": "Ä🚀"})

    def test_send_refuses_plain_http(self):
        _, sub = receiver()
        sub["endpoint"] = "http://web.push.apple.com/x"
        self.assertEqual(webpush.send(sub, {}, webpush.generate_private_key(), "mailto:a@b.de")[0], 0)


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.cfg = copy.deepcopy(DEFAULTS)
        self.cfg.update({
            "json_report": os.path.join(d, "signale.json"),
            "push_subscriptions": os.path.join(d, "subs.json"),
            "server_secrets": os.path.join(d, "secret.json"),
            "state_file": os.path.join(d, "state.json"),
            "signal_log": os.path.join(d, "log.csv"),
            "journal_file": os.path.join(d, "journal.json"),
            "wallets_file": os.path.join(d, "wallets.json"),
            "news_state_file": os.path.join(d, "news.json"),
            "learning": {**DEFAULTS["learning"], "dir": os.path.join(d, "lerndaten")},
        })
        self.secret = load_secrets(self.cfg["server_secrets"])

    def tearDown(self):
        self.tmp.cleanup()


class SecretsAndPushManagerTest(TempDirTest):
    def test_secrets_are_created_once_and_private(self):
        again = load_secrets(self.cfg["server_secrets"])
        self.assertEqual(again, self.secret)
        self.assertRegex(self.secret["access_key"], r"^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$")
        self.assertIn("BEGIN PRIVATE KEY", self.secret["vapid_private_pem"])
        if os.name == "posix":
            mode = stat.S_IMODE(os.stat(self.cfg["server_secrets"]).st_mode)
            self.assertEqual(mode, 0o600)

    def test_normalize_key(self):
        self.assertEqual(normalize_key("ab12-cd34-ef56"), "AB12CD34EF56")

    def test_subscribe_validation(self):
        push = PushManager(self.cfg, self.secret)
        _, sub = receiver()
        with self.assertRaises(ValueError):
            push.subscribe(dict(sub, endpoint="https://evil.example.com/x"), "BUY")
        with self.assertRaises(ValueError):
            push.subscribe(dict(sub, endpoint="https://push.apple.com.evil.com/x"), "BUY")
        with self.assertRaises(ValueError):
            push.subscribe({"endpoint": APPLE, "keys": {}}, "BUY")
        push.subscribe(sub, "BUY")
        push.subscribe(sub, "STRONG_BUY")  # gleiche Adresse -> ersetzt, nicht doppelt
        self.assertEqual(len(push.subs), 1)
        self.assertEqual(push.subs[0]["min_signal"], "STRONG_BUY")
        self.assertEqual(len(PushManager(self.cfg, self.secret).subs), 1)  # gespeichert

    def test_notify_respects_preference_and_drops_gone_devices(self):
        push = PushManager(self.cfg, self.secret)
        _, sub_all = receiver()
        _, sub_strong = receiver()
        sub_strong["endpoint"] = APPLE + "-2"
        push.subscribe(sub_all, "BUY")
        push.subscribe(sub_strong, "STRONG_BUY")
        sent = []

        def fake_send(sub, payload, key, contact, **kw):
            sent.append((sub["endpoint"], payload["title"]))
            return (410, "gone") if sub["endpoint"] == APPLE else (201, "")

        ev = evaluate(make_market(), clean_report(), self.cfg)
        ev.signal = "BUY"
        with mock.patch("memetracker.webpush.send", fake_send):
            self.assertEqual(push.notify(ev), 0)  # nur sub_all bekommt BUY – und der ist "gone"
        self.assertEqual([e for e, _ in sent], [APPLE])
        self.assertEqual([s["endpoint"] for s in push.subs], [APPLE + "-2"])

        ev.signal = "STRONG_BUY"
        with mock.patch("memetracker.webpush.send", fake_send):
            self.assertEqual(push.notify(ev), 1)

    def test_placeholder_contact_falls_back_to_public_url(self):
        """Apple lehnt den Platzhalter-Absender ab (403 BadJwtToken): dann die eigene HTTPS-Adresse nehmen."""
        push = PushManager(self.cfg, self.secret)
        _, sub = receiver()
        push.subscribe(sub, "BUY")
        push.public_url = "https://mein-pc.tail1234.ts.net/"
        self.assertEqual(push.contacts()[0], "https://mein-pc.tail1234.ts.net")
        used = []

        def fake_send(s, payload, key, contact, **kw):
            used.append(contact)
            return (201, "") if contact.startswith("https://") else (403, '{"reason":"BadJwtToken"}')

        push.preferred = "mailto:memeradar@example.org"  # schlechter Absender zuerst -> Wiederholung mit dem nächsten
        with mock.patch("memetracker.webpush.send", fake_send):
            status, _ = push.send_to(push.subs[0], {"title": "t"})
        self.assertEqual(status, 201)
        self.assertEqual(used, ["mailto:memeradar@example.org", "https://mein-pc.tail1234.ts.net"])
        self.assertEqual(push.preferred, "https://mein-pc.tail1234.ts.net")
        info = push.status_info(APPLE)
        self.assertEqual(info["last"]["status"], 201)
        self.assertTrue(info["keyOk"])
        # eigener Absender bleibt vorn, wenn er kein Platzhalter ist
        push.contact, push.preferred = "mailto:ich@meinedomain.de", ""
        self.assertEqual(push.contacts()[0], "mailto:ich@meinedomain.de")

    def test_failed_delivery_is_recorded_and_key_mismatch_detected(self):
        push = PushManager(self.cfg, self.secret)
        _, sub = receiver()
        push.subscribe(sub, "BUY")
        with mock.patch("memetracker.webpush.send", lambda *a, **k: (400, '{"reason":"VapidPkHashMismatch"}')):
            self.assertEqual(push.send_to(push.subs[0], {"title": "t"})[0], 400)
        info = PushManager(self.cfg, self.secret).status_info(APPLE)  # auch nach Neustart gespeichert
        self.assertEqual(info["last"]["status"], 400)
        self.assertFalse(info["keyOk"])
        push.subs[0]["vapid"] = "anderer-schluessel"
        push.subs[0]["last"] = None
        self.assertFalse(push.key_ok(push.subs[0]))

    def test_payload_is_small_and_links_to_token(self):
        ev = evaluate(make_market(), clean_report(), self.cfg)
        payload = push_payload(ev)
        self.assertIn("$TEST", payload["title"])
        self.assertTrue(payload["url"].startswith("/#/token/solana/"))
        self.assertLess(len(json.dumps(payload).encode()), 1500)

    def test_buy_payload_contains_short_plan(self):
        ev = evaluate(make_market(), clean_report(), self.cfg)
        ev.signal = "BUY"
        now = time.mktime((2026, 12, 4, 14, 2, 20, 0, 0, -1))
        payload = push_payload(ev, self.cfg["trade_plan"], now=now)
        self.assertIn("⏱️ Möglichst sofort kaufen, spätestens bis 14:03:20 (60 s)", payload["body"])  # Uhrzeit: Push kann verspätet ankommen
        self.assertIn("nach 10 min raus", payload["body"])
        self.assertIn("SL −25 %", payload["body"])
        self.assertNotIn("TP", payload["body"])  # kein fester Take-Profit im Plan

    def test_buy_payload_shows_track_record(self):
        ev = evaluate(make_market(), clean_report(), self.cfg)
        ev.signal = "BUY"
        few = push_payload(ev, self.cfg["trade_plan"], record={"count": 12, "avg_net": -1.25})
        self.assertIn("📈 Bisher nach Plan: 12 Trades, Ø -1,2 % nach Kosten – noch wenig Daten", few["body"])
        many = push_payload(ev, self.cfg["trade_plan"], record={"count": 120, "avg_net": 2.0})
        self.assertIn("📈 Bisher nach Plan: 120 Trades, Ø +2,0 % nach Kosten", many["body"])
        self.assertNotIn("wenig Daten", many["body"])
        self.assertNotIn("Bisher nach Plan", push_payload(ev, self.cfg["trade_plan"])["body"])  # noch nichts bewertet
        self.assertLess(len(json.dumps(few).encode()), 1500)

    def test_dispatch_pushes_once(self):
        class FakePush:
            def __init__(self):
                self.calls = 0

            def notify(self, ev):
                self.calls += 1
                return 1

        ev = evaluate(make_market(), clean_report(), self.cfg)
        self.assertIn(ev.signal, ("BUY", "STRONG_BUY"))
        fake = FakePush()
        state = AlertState(self.cfg["state_file"])
        dispatch_signals([ev], self.cfg, state, http=None, push=fake)
        dispatch_signals([ev], self.cfg, state, http=None, push=fake)
        self.assertEqual(fake.calls, 1)


class StubScanner:
    def __init__(self, cfg):
        self.cfg = cfg
        self.http = None
        self.dex = None

    def check(self, address, chain=None):
        if address.startswith("Unknown"):
            return None
        return evaluate(make_market(address=address), clean_report(), self.cfg)


class LearningSummaryTest(TempDirTest):
    def test_learning_summary(self):
        d = self.tmp.name
        cfg = {**self.cfg, "learning": {**self.cfg["learning"], "dir": os.path.join(d, "lerndaten")},
               "wallets_file": os.path.join(d, "wallets.json"), "news_state_file": os.path.join(d, "news.json")}
        os.makedirs(os.path.join(d, "lerndaten", "2026-12-04"))
        with open(os.path.join(d, "lerndaten", "2026-12-04", "beobachtungen.jsonl"), "w") as fh:
            fh.write("x" * 2600)
        ctx = AppContext(cfg, StubScanner(cfg), PushManager(cfg, self.secret), self.secret["access_key"], 90)
        out = ctx.learning_summary({"plan_summary": {"count": 12}})
        self.assertEqual(out["learning_days"], 1)
        self.assertEqual(out["learning_rows"], 2)
        self.assertEqual(out["plan_trades"], 12)
        self.assertEqual(out["proof_trades"], 370)
        self.assertEqual(out["wallets"]["wallets"], 0)


class ServerHttpTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.push = PushManager(self.cfg, self.secret)
        self.ctx = AppContext(self.cfg, StubScanner(self.cfg), self.push, self.secret["access_key"], 90)
        ev = evaluate(make_market(), clean_report(), self.cfg)
        self.ctx.set_payload({"generated_at": time.time(), "stats": {"candidates": 1}, "tokens": [ev.to_dict()]})
        self.httpd = create_server(self.ctx, "127.0.0.1", 0)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.key = self.secret["access_key"].lower().replace("-", "")  # Schreibweise egal

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def request(self, path, key=True, body=None, raw=None):
        headers = {"X-Access-Key": self.key} if key else {}
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=10) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def test_auth(self):
        self.assertEqual(self.request("/api/health", key=False)[0], 200)
        self.assertEqual(self.request("/api/signals", key=False)[0], 401)
        status, _, body = self.request("/api/signals")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["tokens"][0]["symbol"], "TEST")
        self.assertIn("next_scan_at", data)

    def test_static_files_and_headers(self):
        status, headers, body = self.request("/", key=False)
        self.assertEqual(status, 200)
        self.assertIn(b"Meme Radar", body)
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        for path, ctype in (("/app.js", "text/javascript"), ("/sw.js", "text/javascript"),
                            ("/manifest.webmanifest", "application/manifest+json"),
                            ("/icons/apple-touch-icon.png", "image/png")):
            status, headers, _ = self.request(path, key=False)
            self.assertEqual(status, 200, path)
            self.assertTrue(headers["Content-Type"].startswith(ctype), path)
        self.assertEqual(self.request("/icons/../server.py", key=False)[0], 404)
        self.assertEqual(self.request("/../../etc/passwd.txt", key=False)[0], 404)

    def test_token_endpoint(self):
        self.assertEqual(self.request("/api/token?address=bad")[0], 400)
        self.assertEqual(self.request("/api/token?address=" + "A" * 40 + "&chain=dogechain")[0], 400)
        self.assertEqual(self.request("/api/token?address=Unknown" + "A" * 33)[0], 404)
        status, _, body = self.request("/api/token?address=" + "B" * 40)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["token"]["address"], "B" * 40)

    def test_push_endpoints(self):
        _, sub = receiver()
        self.assertEqual(self.request("/api/push/subscribe", key=False, body={"subscription": sub})[0], 401)
        self.assertEqual(self.request("/api/push/subscribe", raw=b"{nope")[0], 400)
        bad = dict(sub, endpoint="https://169.254.169.254/latest")
        self.assertEqual(self.request("/api/push/subscribe", body={"subscription": bad})[0], 400)
        status, _, _ = self.request("/api/push/subscribe", body={"subscription": sub, "minSignal": "STRONG_BUY"})
        self.assertEqual(status, 200)
        status, _, body = self.request("/api/push/status", body={"endpoint": APPLE})
        info = json.loads(body)
        self.assertEqual((info["subscribed"], info["minSignal"], info["keyOk"]), (True, "STRONG_BUY", True))
        status, _, body = self.request("/api/push/key")
        self.assertEqual(webpush.b64url_decode(json.loads(body)["publicKey"])[0], 4)  # unkomprimierter Punkt
        with mock.patch("memetracker.webpush.send", lambda *a, **k: (201, "")):
            self.assertEqual(self.request("/api/push/test", body={"endpoint": APPLE})[0], 200)
        status, _, body = self.request("/api/push/unsubscribe", body={"endpoint": APPLE})
        self.assertTrue(json.loads(body)["removed"])
        self.assertEqual(self.request("/api/push/test", body={"endpoint": APPLE})[0], 404)


if __name__ == "__main__":
    unittest.main()
