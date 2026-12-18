"""Tests für die Tailscale-Funnel-Einrichtung (mit simulierten Tailscale-Antworten)."""
from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace

from memetracker.tunnel import parse_status, print_qr, setup_funnel, tailscale_url

RUNNING = json.dumps({"BackendState": "Running", "Self": {"DNSName": "mein-laptop.tail1234.ts.net."}})
NEEDS_LOGIN = json.dumps({"BackendState": "NeedsLogin", "AuthURL": "https://login.tailscale.com/a/abc", "Self": {}})


def fake_run(status_json: str, funnel_code: int = 0):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if args[1] == "status":
            return SimpleNamespace(returncode=0, stdout=status_json)
        return SimpleNamespace(returncode=funnel_code, stdout="")

    return run, calls


class TunnelTest(unittest.TestCase):
    def setUp(self):
        self.messages = []
        self.say = lambda msg, err: self.messages.append((msg, err))

    def test_parse_status(self):
        info = parse_status(RUNNING)
        self.assertEqual(info["state"], "Running")
        self.assertEqual(info["dns_name"], "mein-laptop.tail1234.ts.net")

    def test_success_returns_https_url(self):
        run, calls = fake_run(RUNNING)
        url = setup_funnel(8080, self.say, exe="tailscale", run=run)
        self.assertEqual(url, "https://mein-laptop.tail1234.ts.net")
        self.assertEqual(calls[1], ["tailscale", "funnel", "--bg", "8080"])

    def test_not_logged_in(self):
        run, calls = fake_run(NEEDS_LOGIN)
        self.assertIsNone(setup_funnel(8080, self.say, exe="tailscale", run=run))
        self.assertEqual(len(calls), 1)  # Funnel wird gar nicht erst versucht
        self.assertIn("https://login.tailscale.com/a/abc", self.messages[-1][0])

    def test_funnel_fails(self):
        run, _ = fake_run(RUNNING, funnel_code=1)
        self.assertIsNone(setup_funnel(8080, self.say, exe="tailscale", run=run))
        self.assertTrue(self.messages[-1][1])

    def test_not_installed(self):
        import memetracker.tunnel as tunnel
        original = tunnel.CANDIDATES
        tunnel.CANDIDATES = ["definitiv-kein-tailscale-xyz"]
        try:
            self.assertIsNone(setup_funnel(8080, self.say))
        finally:
            tunnel.CANDIDATES = original
        self.assertIn("tailscale.com/download", self.messages[-1][0])

    def test_tailscale_url_only_reads_status(self):
        run, calls = fake_run(RUNNING)
        self.assertEqual(tailscale_url(exe="tailscale", run=run), "https://mein-laptop.tail1234.ts.net")
        self.assertEqual(len(calls), 1)  # nur `status`, kein Funnel
        run, _ = fake_run(NEEDS_LOGIN)
        self.assertIsNone(tailscale_url(exe="tailscale", run=run))

    def test_qr_code(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            ok = print_qr("https://mein-laptop.tail1234.ts.net/?key=ABCD-EFGH-JKLM")
        if ok:  # nur wenn das Paket qrcode installiert ist
            self.assertIn("█", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
