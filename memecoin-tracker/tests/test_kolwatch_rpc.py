import io
import json
import os
import socket
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "kol"))
import kolwatch  # noqa: E402
from kolwatch import MAINNET, PUBLICNODE, Rpc  # noqa: E402


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(calls, pn_hangs=True):
    def _open(req, timeout=None):
        calls.append((req.full_url, timeout))
        if req.full_url == PUBLICNODE and pn_hangs:
            raise socket.timeout("The read operation timed out")
        return FakeResp(json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"ok": 1}}).encode())
    return _open


class RpcPublicnodeBreakerTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.rpc = Rpc(rate=1000)
        self.sleep = mock.patch.object(kolwatch.time, "sleep", lambda s: None)
        self.sleep.start()
        self.err = mock.patch.object(sys, "stderr", io.StringIO())
        self.err.start()

    def tearDown(self):
        self.sleep.stop()
        self.err.stop()

    def test_hanging_publicnode_is_skipped_after_three_failures(self):
        with mock.patch.object(kolwatch.urllib.request, "urlopen", fake_urlopen(self.calls)):
            for _ in range(5):
                self.assertEqual(self.rpc.call("getTransaction", ["sig"]), {"ok": 1})
        pn = [c for c in self.calls if c[0] == PUBLICNODE]
        self.assertEqual(len(pn), 3)                       # danach nur noch MAINNET
        self.assertTrue(all(t == Rpc.PN_TIMEOUT_S for _, t in pn))
        self.assertEqual(self.calls[-1][0], MAINNET)
        self.assertGreater(self.rpc.pn_down_until, 0)

    def test_publicnode_used_again_after_pause(self):
        with mock.patch.object(kolwatch.urllib.request, "urlopen", fake_urlopen(self.calls, pn_hangs=False)):
            self.rpc.pn_down_until = 1.0                  # Pause längst vorbei
            self.rpc.call("getTransaction", ["sig"])
        self.assertEqual(self.calls[0][0], PUBLICNODE)

    def test_other_methods_stay_on_mainnet(self):
        with mock.patch.object(kolwatch.urllib.request, "urlopen", fake_urlopen(self.calls)):
            self.rpc.call("getSignaturesForAddress", ["w"], url=MAINNET)
            self.rpc.call("getTokenAccountsByOwner", ["w"])
        self.assertEqual([c[0] for c in self.calls], [MAINNET, MAINNET])
        self.assertEqual(self.rpc.pn_fails, 0)


class DeadlineTest(unittest.TestCase):
    """Nach dem Abschnittsende (+ Puffer) keine neuen Anfragen, und keine Signatur geht verloren."""

    def test_no_calls_after_deadline(self):
        calls = []
        rpc = Rpc(rate=1000)
        rpc.deadline = kolwatch.time.time() - 1
        with mock.patch.object(kolwatch.urllib.request, "urlopen", fake_urlopen(calls)):
            self.assertIsNone(rpc.call("getTokenAccountsByOwner", ["w"]))
        self.assertEqual(calls, [])

    def test_exact_keeps_last_signature_when_deadline_hits(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            json.dump({"W": {"name": "x", "group": "radar"}}, open(os.path.join(d, "wallets.json"), "w"))
            rpc = Rpc(rate=1000)
            wt = kolwatch.Watcher(d, rpc)
            wt.st("W")["last"] = "alt"
            sigs = [{"signature": "s1", "blockTime": 100}, {"signature": "s2", "blockTime": 101}]

            def fake_call(method, params, url=None, tries=5):
                rpc.deadline = kolwatch.time.time() - 1      # Frist läuft während der ersten Transaktion ab
                return None
            with mock.patch.object(kolwatch, "signatures", lambda *a, **k: sigs), \
                    mock.patch.object(rpc, "call", fake_call):
                self.assertEqual(wt.exact("W", 300, 0), 0)
            self.assertEqual(wt.st("W")["last"], "alt")      # s1/s2 holt der nächste Abschnitt


class WatchTimeoutTest(unittest.TestCase):
    def test_mainnet_timeout_and_tries_are_configurable(self):
        calls = []

        def failing(req, timeout=None):
            calls.append((req.full_url, timeout))
            raise socket.timeout("The read operation timed out")
        rpc = Rpc(rate=1000)
        rpc.main_timeout, rpc.tries = kolwatch.WATCH_MAIN_TIMEOUT_S, kolwatch.WATCH_TRIES
        with mock.patch.object(kolwatch.urllib.request, "urlopen", failing), \
                mock.patch.object(kolwatch.time, "sleep", lambda s: None), \
                mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertIsNone(rpc.call("getSignaturesForAddress", ["w"], url=MAINNET))
        self.assertEqual(calls, [(MAINNET, kolwatch.WATCH_MAIN_TIMEOUT_S)] * kolwatch.WATCH_TRIES)
        self.assertEqual(Rpc(rate=1000).main_timeout, 60.0)          # Nachholen (backfill) unverändert


class IncompleteReadTest(unittest.TestCase):
    def test_broken_response_counts_as_failed_try_instead_of_crashing(self):
        import http.client

        def broken(req, timeout=None):
            raise http.client.IncompleteRead(b"teil")
        rpc = Rpc(1000)
        rpc.tries = 2
        with mock.patch.object(kolwatch.urllib.request, "urlopen", broken), \
                mock.patch.object(kolwatch.time, "sleep", lambda s: None), \
                mock.patch("sys.stderr", io.StringIO()):
            self.assertIsNone(rpc.call("getTokenAccountsByOwner", ["W", {}, {}]))
        self.assertEqual(rpc.errors, 2)


class SignatureRoutingTest(unittest.TestCase):
    def test_watch_mode_fetches_signatures_from_publicnode_first(self):
        calls = []

        def empty_list(req, timeout=None):
            calls.append((req.full_url, timeout))
            return FakeResp(json.dumps({"jsonrpc": "2.0", "id": 1, "result": []}).encode())
        rpc = Rpc(rate=1000)
        with mock.patch.object(kolwatch.urllib.request, "urlopen", empty_list):
            rpc.sig_via_pn = True
            kolwatch.signatures(rpc, "W", None, 5, 0)
            rpc.sig_via_pn = False
            kolwatch.signatures(rpc, "W", None, 5, 0)                   # Nachholen: weiter MAINNET
            rpc.call("getSignaturesForAddress", ["W", {"limit": 1}], url=MAINNET)   # Spam-Prüfung: MAINNET
        self.assertEqual([c[0] for c in calls], [PUBLICNODE, MAINNET, MAINNET])

    def test_watch_mode_falls_back_to_mainnet_when_publicnode_hangs(self):
        calls = []
        rpc = Rpc(rate=1000)
        rpc.sig_via_pn = True
        with mock.patch.object(kolwatch.urllib.request, "urlopen", fake_urlopen(calls)), \
                mock.patch.object(kolwatch.time, "sleep", lambda s: None), \
                mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(rpc.call("getSignaturesForAddress", ["W", {}]), {"ok": 1})
        self.assertEqual([c[0] for c in calls], [PUBLICNODE, MAINNET])


    def test_unknown_until_signature_goes_to_mainnet(self):
        calls = []

        def pn_unknown(req, timeout=None):
            calls.append(req.full_url)
            if req.full_url == PUBLICNODE:
                return FakeResp(json.dumps({"jsonrpc": "2.0", "id": 1, "error": {
                    "code": -32020, "message": "Transaction abc not found"}}).encode())
            return FakeResp(json.dumps({"jsonrpc": "2.0", "id": 1, "result": []}).encode())
        rpc = Rpc(rate=1000)
        rpc.sig_via_pn = True
        with mock.patch.object(kolwatch.urllib.request, "urlopen", pn_unknown), \
                mock.patch.object(kolwatch.time, "sleep", lambda s: None):
            self.assertEqual(rpc.call("getSignaturesForAddress", ["W", {"until": "abc"}]), [])
            self.assertEqual(rpc.call("getSignaturesForAddress", ["W", {"until": "abc"}]), [])
        self.assertEqual(calls, [PUBLICNODE, MAINNET, MAINNET])      # zweite Runde gleich MAINNET
        self.assertIn("abc", rpc.pn_unknown_until)


if __name__ == "__main__":
    unittest.main()
