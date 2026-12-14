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


if __name__ == "__main__":
    unittest.main()
