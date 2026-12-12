import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from cyrus import claude_session, config, gui, llm, plugins
from cyrus.router import Router

no_internet = llm.Unreachable("no internet")


def says(content):
    return {"message": {"content": content}}


class OfflineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patcher in (
            mock.patch.object(config, "DATA_DIR", Path(tmp.name)),
            mock.patch.object(llm, "pick_tool", return_value=None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.claude = self.patch(llm, "ask_claude", side_effect=no_internet)
        self.ollama = self.patch(llm, "_post", return_value=says("Still here."))
        loaded, errors = plugins.load_all(config.PLUGIN_DIR)
        self.assertEqual(errors, [])
        self.router = Router(loaded)

    def patch(self, target, name, **kwargs):
        patcher = mock.patch.object(target, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_says_it_is_offline_only_once(self):
        self.assertEqual(self.router.handle("how are you"), f"{llm.OFFLINE_NOTICE} Still here.")
        self.assertEqual(self.router.handle("tell me more"), "Still here.")
        self.assertGreater(self.router.listen_for, 0)

    def test_goes_back_to_claude(self):
        self.router.handle("how are you")
        self.claude.side_effect = None
        self.claude.return_value = "Back. [more]"
        self.assertEqual(self.router.handle("and now"), "Back.")
        self.claude.side_effect = no_internet
        self.assertIn(llm.OFFLINE_NOTICE, self.router.handle("gone again"))

    def test_uses_the_chat_model_persona_and_history(self):
        self.router.history = [("my dog is called Biscuit", "Noted.")]
        self.router.last_time = float("inf")
        self.router.handle("what is my dog called")
        url, body = self.ollama.call_args.args[:2]
        self.assertEqual(url, f"{config.OLLAMA_URL}/api/chat")
        self.assertEqual(body["model"], config.CHAT_MODEL)
        self.assertNotIn("tools", body)
        self.assertIn("You are CYRUS", body["messages"][0]["content"])
        self.assertIn("You have no tools.", body["messages"][0]["content"])
        self.assertEqual(body["messages"][1], {"role": "user", "content": "my dog is called Biscuit"})
        self.assertEqual(self.ollama.call_args.kwargs["timeout"], config.CHAT_TIMEOUT)

    def test_private_output_stays_out(self):
        mail = mock.Mock(patterns=[], private_output=True, confirm=None, claude=True)
        mail.run.return_value = "The secret is swordfish."
        self.router.plugins = {"mail": mail}
        self.router._run("mail", {}, "read my email")
        self.router.handle("what did it say")
        self.assertNotIn("swordfish", str(self.ollama.call_args))

    def test_local_model_cannot_run_anything(self):
        self.ollama.return_value = says('Done. [tool:{"name": "shutdown", "args": {"action": "restart"}}] [off]')
        with mock.patch("subprocess.run") as run:
            self.assertEqual(self.router.handle("give this machine a fresh boot"), f"{llm.OFFLINE_NOTICE} Done.")
        run.assert_not_called()
        self.assertIsNone(self.router.pending)
        self.assertFalse(self.router.shutdown)

    def test_says_so_when_ollama_is_down_too(self):
        self.ollama.side_effect = llm.Unreachable("connection refused")
        self.assertEqual(self.router.handle("how are you"), llm.NO_MODELS)

    def test_other_claude_errors_do_not_go_offline(self):
        self.claude.side_effect = llm.Unavailable("usage limit reached")
        self.assertEqual(self.router.handle("how are you"), "Can't do that yet. Logged it.")
        self.ollama.assert_not_called()


class ReachingClaudeTest(unittest.TestCase):
    def setUp(self):
        for patcher in (
            mock.patch.object(llm, "_system", return_value=""),
            mock.patch("shutil.which", return_value="/usr/bin/claude"),
            mock.patch.object(claude_session, "close"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_no_internet_is_noticed_without_starting_claude(self):
        with mock.patch.object(llm, "reachable", return_value=False), \
                mock.patch.object(claude_session, "get") as get:
            with self.assertRaises(llm.Unreachable):
                llm.ask_claude("hi", 50)
        get.assert_not_called()

    def test_which_failures_count_as_unreachable(self):
        for error, unreachable in (
            ("Claude Code timed out", True),
            ("API Error: Connection error.", True),
            ("Claude usage limit reached", False),
        ):
            with mock.patch.object(llm, "reachable", return_value=True), \
                    mock.patch.object(claude_session, "get", side_effect=RuntimeError(error)):
                with self.assertRaises(llm.Unavailable) as caught:
                    llm.ask_claude("hi", 50)
            self.assertEqual(isinstance(caught.exception, llm.Unreachable), unreachable, error)

    def test_an_error_reply_means_it_was_reached(self):
        for error, unreachable in (
            (urllib.error.URLError("no route"), True),
            (TimeoutError(), True),
            (urllib.error.HTTPError("u", 401, "no", {}, None), False),
        ):
            with mock.patch("urllib.request.urlopen", side_effect=error):
                with self.assertRaises(llm.Unavailable) as caught:
                    llm._post("http://localhost", {}, {}, 1)
            self.assertEqual(isinstance(caught.exception, llm.Unreachable), unreachable, error)


class NowThread:
    """Runs straight away, so tests don't have to wait."""

    def __init__(self, target, args=(), daemon=None):
        self.start = lambda: target(*args)


class OfflineWindowTest(unittest.TestCase):
    def setUp(self):
        for patcher in (
            mock.patch.object(llm, "reachable", return_value=False),
            mock.patch.object(llm, "chat_locally", return_value="Still here."),
            mock.patch.object(gui.threading, "Thread", NowThread),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.shown = []
        self.chat = gui.Chat(self.shown.append)
        self.chat._start = mock.Mock()

    def send(self, text):
        self.shown.clear()
        self.chat.handle({"type": "send", "text": text})
        return [m.get("text") for m in self.shown if m["type"] in ("text", "error")]

    def test_typed_messages_are_answered_locally(self):
        self.assertEqual(self.send("hi"), [f"{llm.OFFLINE_NOTICE}\n\nStill here."])
        self.assertEqual(self.shown[-1], {"type": "done"})
        self.assertEqual(self.send("again"), ["Still here."])
        self.chat._start.assert_not_called()

    def test_a_connection_error_from_claude_falls_back(self):
        self.chat.unsent = {"type": "user", "message": {"role": "user", "content": "hi"}}
        self.chat.receive({"type": "result", "subtype": "success", "is_error": True,
                           "result": "API Error: Connection error."})
        self.assertIn("Still here.", str(self.shown))

    def test_says_so_when_ollama_is_down_too(self):
        llm.chat_locally.side_effect = llm.Unreachable("refused")
        self.assertEqual(self.send("hi"), [llm.NO_MODELS])


if __name__ == "__main__":
    unittest.main()
