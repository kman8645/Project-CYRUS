import json
import re
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from cyrus import config, plugins, remote

loaded, errors = plugins.load_all(config.PLUGIN_DIR)
PHRASE = "correct horse battery staple"


class RemoteTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.patch(remote, "PAIRS_FILE", Path(tmp.name) / "remote.json")
        self.patch(remote, "ITERATIONS", 10)
        self.patch(remote, "_loaded", loaded)
        self.patch(remote, "notify", mock.Mock())
        remote._seen.clear()
        remote._pending.clear()
        self.addCleanup(remote._pending.clear)
        remote.pair("desktop", "laptop", "100.64.0.2", PHRASE)
        self.secret = bytes.fromhex(remote.pairs()["devices"]["laptop"]["secret"])

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def request(self, text, approved=True, ts=None, nonce="n1", sender="laptop"):
        import time

        body = json.dumps({"from": sender, "text": text, "approved": approved,
                           "ts": time.time() if ts is None else ts, "nonce": nonce}).encode()
        return body, remote.sign(self.secret, body)

    # --- receiving

    def test_signed_harmless_approved_request_runs(self):
        with mock.patch.object(remote, "execute", return_value="Opened.") as execute:
            self.assertEqual(remote.handle(*self.request("open firefox")), (200, "done", "Opened."))
        execute.assert_called_once_with("open firefox")

    def test_bad_signature_tampering_unknown_sender_stale_and_replay_are_refused(self):
        with mock.patch.object(remote, "execute", return_value="Opened.") as execute:
            body, sig = self.request("open firefox")
            self.assertEqual(remote.handle(body, "0" * 64), remote.DENIED)
            self.assertEqual(remote.handle(body.replace(b"firefox", b"spotify"), sig), remote.DENIED)
            self.assertEqual(remote.handle(*self.request("open firefox", sender="stranger")), remote.DENIED)
            self.assertEqual(remote.handle(*self.request("open firefox", ts=1.0, nonce="old")), remote.DENIED)
            self.assertEqual(remote.handle(b"not json", "x"), remote.DENIED)
            self.assertEqual(remote.handle(b"[1]", "x"), remote.DENIED)
            self.assertEqual(remote.handle(body, sig)[1], "done")
            self.assertEqual(remote.handle(body, sig), remote.DENIED)  # the same request again
            execute.assert_called_once()

    def test_harmless_without_the_senders_approval_waits(self):
        with mock.patch.object(remote, "execute", return_value="Opened.") as execute:
            status, state, message = remote.handle(*self.request("open firefox", approved=False))
        self.assertEqual((state, message), ("pending", "Pending approval on desktop's own screen."))
        execute.assert_not_called()

    def test_risky_request_waits_even_if_sender_says_approved(self):
        with mock.patch.object(remote, "execute", return_value="Done.") as execute:
            self.assertEqual(remote.handle(*self.request("install htop", approved=True))[1], "pending")
            execute.assert_not_called()
            self.assertEqual(remote.approve(), "Done.")
        execute.assert_called_once_with("install htop", confirmed=True)
        self.assertEqual(remote.approve(), "No remote request is waiting.")

    def test_chained_request_waits_even_if_each_part_is_harmless(self):
        with mock.patch.object(remote, "execute") as execute:
            self.assertEqual(remote.handle(*self.request("open firefox and then open spotify"))[1], "pending")
        execute.assert_not_called()

    def test_deny_drops_the_waiting_request(self):
        remote.handle(*self.request("install htop"))
        self.assertEqual(remote.deny(), "Dropped it.")
        with mock.patch.object(remote, "execute") as execute:
            self.assertEqual(remote.approve(), "No remote request is waiting.")
        execute.assert_not_called()

    def test_execute_refuses_chains_and_the_remote_plugin(self):
        self.assertEqual(remote.execute("open firefox and then open spotify"), "I can't do that remotely.")
        self.assertEqual(remote.execute("on the laptop, open firefox"), "I can't do that remotely.")
        self.assertEqual(remote.execute("frobnicate the widgets"), "I can't do that remotely.")

    # --- classifying

    def test_classify_defaults_to_risky(self):
        self.assertEqual(remote.classify("open firefox"), remote.HARMLESS_KIND)
        self.assertEqual(remote.classify("what time is it"), remote.HARMLESS_KIND)
        self.assertEqual(remote.classify("install htop"), remote.RISKY_KIND)
        self.assertEqual(remote.classify("frobnicate the widgets"), remote.RISKY_KIND)
        self.assertEqual(remote.classify(""), remote.RISKY_KIND)
        self.assertEqual(remote.classify("open firefox and then open spotify"), remote.RISKY_KIND)
        self.assertEqual(remote.classify("shut down"), remote.RISKY_KIND)

    def test_plugins_with_dangerous_permissions_are_never_harmless(self):
        def fake(permissions, confirm=""):
            return {"apps": plugins.Plugin(
                "apps", "", {}, permissions, [re.compile("open .+")], lambda **a: "ok", confirm=confirm)}

        self.assertEqual(remote.classify("open firefox", fake(["launch-apps"])), remote.HARMLESS_KIND)
        for permission in remote.DANGEROUS:
            self.assertEqual(remote.classify("open firefox", fake(["launch-apps", permission])), remote.RISKY_KIND)
        self.assertEqual(remote.classify("open firefox", fake(["launch-apps"], confirm="Sure?")), remote.RISKY_KIND)
        other = fake(["launch-apps"])["apps"]
        other.name = "mystery"
        self.assertEqual(remote.classify("open firefox", {"mystery": other}), remote.RISKY_KIND)

    def test_listed_plugins_declare_no_dangerous_permissions(self):
        for name in remote.HARMLESS_PLUGINS:
            self.assertIn(name, loaded)
            self.assertFalse(remote.DANGEROUS & set(loaded[name].permissions), name)

    # --- sending

    def test_ask_sends_harmless_after_local_approval_and_risky_without(self):
        with mock.patch.object(remote, "send", return_value=("done", "Opened.")) as send:
            self.assertEqual(remote.ask("laptop", "open firefox", lambda q: True), "Opened.")
            send.assert_called_with("laptop", "open firefox", True)
            send.reset_mock()
            asked = mock.Mock(return_value=True)
            remote.ask("laptop", "install htop", asked)
            send.assert_called_with("laptop", "install htop", False)
            asked.assert_not_called()
            send.reset_mock()
            self.assertEqual(remote.ask("laptop", "open firefox", lambda q: False), "Cancelled.")
            send.assert_not_called()
            self.assertIn("don't know", remote.ask("toaster", "open firefox", lambda q: True))

    def test_resolve_allows_misheard_names(self):
        self.assertEqual(remote.resolve("lap top"), "laptop")
        self.assertEqual(remote.resolve("Laptop"), "laptop")
        self.assertEqual(remote.resolve("laptap"), "laptop")
        self.assertIsNone(remote.resolve("toaster"))

    def test_send_signs_the_request_and_survives_a_dead_target(self):
        seen = {}

        def fake_open(request, timeout):
            seen["body"], seen["sig"] = request.data, request.get_header("X-cyrus-signature")
            seen["url"] = request.full_url
            raise OSError("down")

        with mock.patch.object(remote.urllib.request, "urlopen", fake_open):
            state, message = remote.send("laptop", "open firefox", True)
        self.assertEqual(state, "error")
        self.assertEqual(seen["url"], f"http://100.64.0.2:{remote.PORT}/command")
        self.assertEqual(seen["sig"], remote.sign(self.secret, seen["body"]))
        self.assertTrue(json.loads(seen["body"])["approved"])

    # --- pairing and the listener

    def test_pairing_file_is_private_and_holds_no_phrase(self):
        mode = stat.S_IMODE(remote.PAIRS_FILE.stat().st_mode)
        self.assertEqual(mode, 0o600)
        self.assertNotIn(PHRASE, remote.PAIRS_FILE.read_text())
        with self.assertRaises(ValueError):
            remote.pair("desktop", "phone", "100.64.0.3", "short")
        with self.assertRaises(ValueError):
            remote.pair("desktop", "phone", "192.168.1.5", PHRASE)
        self.assertTrue(remote.unpair("laptop"))
        self.assertEqual(remote.pairs()["devices"], {})

    def test_listener_is_off_by_default_and_needs_tailscale(self):
        self.assertFalse(remote.running())
        with mock.patch.object(remote, "tailscale_address", return_value=None):
            self.assertIn("Tailscale", remote.start())
        self.assertFalse(remote.running())

    def test_tailscale_address_accepts_only_tailnet_addresses(self):
        def out(text):
            return mock.patch.object(remote.subprocess, "run", return_value=SimpleNamespace(stdout=text))

        with out("100.101.102.103\n"):
            self.assertEqual(remote.tailscale_address(), "100.101.102.103")
        with out("192.168.1.5\n"):
            self.assertIsNone(remote.tailscale_address())
        with out(""):
            self.assertIsNone(remote.tailscale_address())
        with mock.patch.object(remote.subprocess, "run", side_effect=FileNotFoundError):
            self.assertIsNone(remote.tailscale_address())

    # --- the plugin

    def test_plugin_patterns(self):
        def first(text):
            for plugin in loaded.values():
                for pattern in plugin.patterns:
                    if m := pattern.fullmatch(text):
                        return plugin.name, m.groupdict()

        name, args = first("on the desktop, open Firefox")
        self.assertEqual((name, args["device"], args["command"]), ("remote", "desktop", "open Firefox"))
        self.assertEqual(first("turn on remote control")[0], "remote")
        self.assertEqual(first("approve the remote request")[1]["action"], "approve")
        self.assertEqual(first("open firefox")[0], "apps")
        self.assertFalse(loaded["remote"].claude)

    def test_plugin_run_sends_through_ask(self):
        with mock.patch.object(remote, "send", return_value=("pending", "Pending approval on laptop's own screen.")) as send:
            reply = loaded["remote"].run(device="laptop", command="install htop")
        send.assert_called_once_with("laptop", "install htop", False)
        self.assertIn("Pending", reply)


if __name__ == "__main__":
    unittest.main()
