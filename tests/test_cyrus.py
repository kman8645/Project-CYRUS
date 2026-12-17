import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import accounts, calendar_feed, chain, config, desktop, llm, platform, plugins
from cyrus.router import Router

offline = llm.Unavailable("offline")


class CyrusTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patcher in (
            mock.patch.object(config, "DATA_DIR", Path(tmp.name)),
            mock.patch.object(llm, "pick_tool", side_effect=offline),
            mock.patch.object(llm, "ask_claude", side_effect=offline),
            # Tests must never read real accounts.
            mock.patch.object(accounts, "FILE", Path(tmp.name) / "accounts.json"),
            mock.patch.object(calendar_feed, "LINKS_FILE", Path(tmp.name) / "links"),
            # Tests must never move real windows: use the Omarchy backend, with hyprctl unavailable.
            mock.patch.object(platform, "_backend", platform.Hyprland()),
            mock.patch.object(platform.Hyprland, "hyprctl", side_effect=OSError),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        loaded, errors = plugins.load_all(config.PLUGIN_DIR)
        self.assertEqual(errors, [])
        self.router = Router(loaded)

    def test_clock(self):
        self.assertRegex(self.router.handle("Hey Cyrus, what time is it?"), r"\d:\d\d")

    def test_notes_round_trip(self):
        self.assertEqual(self.router.handle("remember to order the camera"), "Noted.")
        self.assertIn("order the camera", self.router.handle("read my notes"))

    def test_humor(self):
        self.assertEqual(self.router.handle("humor 0%"), "Humor 0%.")

    def test_unknown_request_is_logged(self):
        self.assertEqual(self.router.handle("fly the drone"), "Can't do that yet. Logged it.")
        self.assertIn("fly the drone", (config.DATA_DIR / "gaps.jsonl").read_text())

    def answer(self, reply):
        llm.ask_claude.side_effect = None
        llm.ask_claude.return_value = reply

    def test_keeps_listening_when_claude_says_more(self):
        self.answer("Which one? [more]")
        self.assertEqual(self.router.handle("help me pick a camera"), "Which one?")
        self.assertGreater(self.router.listen_for, 0)

    def test_stops_when_claude_says_done(self):
        self.answer("Any time. [done]")
        self.assertEqual(self.router.handle("great, that helped"), "Any time.")
        self.assertEqual(self.router.listen_for, 0)

    def test_background_talk_is_ignored(self):
        self.answer("[ignore]")
        self.assertEqual(self.router.handle("pass the salt", follow_up=True), "")
        self.assertEqual(self.router.listen_for, 0)

    def test_goodbye_ends_conversation(self):
        self.assertEqual(self.router.handle("okay, thanks Cyrus.", follow_up=True), "Standing by.")
        self.assertEqual(self.router.listen_for, 0)

    def test_end_phrases_close_the_mic_without_an_llm_call(self):
        for phrase in ("thanks", "that's all", "that will do", "never mind", "go to sleep",
                       "okay, that'll do", "Cyrus, go to sleep", "thank you."):
            with self.subTest(phrase=phrase):
                self.router.listen_for = 5
                self.assertEqual(self.router.handle(phrase, follow_up=True), "Standing by.")
                self.assertEqual(self.router.listen_for, 0)
        llm.ask_claude.assert_not_called()
        llm.pick_tool.assert_not_called()

    def test_follow_up_windows_are_shorter_and_configurable(self):
        from cyrus import planning, router
        self.assertEqual((router.AFTER_COMMAND, router.AFTER_CHAT), (config.AFTER_COMMAND, config.AFTER_CHAT))
        self.assertEqual(planning.LISTEN_FOR, config.LISTEN_FOR)
        self.assertLess(config.AFTER_COMMAND, config.AFTER_CHAT)
        self.assertLessEqual(config.AFTER_CHAT, 6)
        self.assertLessEqual(config.LISTEN_FOR, 15)

    def test_open_app_by_rule(self):
        with mock.patch("subprocess.Popen") as popen:
            self.assertEqual(self.router.handle("open the browser"), "Opening browser.")
        self.assertEqual(popen.call_args.args[0][-1], "omarchy-browser")

    def test_open_falls_back_to_google(self):
        with mock.patch("subprocess.Popen") as popen:
            self.assertEqual(self.router.handle("open zzqxv"), "Searching Google for zzqxv.")
        self.assertEqual(popen.call_args.args[0][-1], "https://www.google.com/search?q=zzqxv")

    def test_open_photos_searches_images(self):
        with mock.patch("subprocess.Popen") as popen:
            self.assertEqual(self.router.handle("open photos of cats"), "Searching Google Images for photos of cats.")
        self.assertEqual(popen.call_args.args[0][-1], "https://www.google.com/search?udm=2&q=photos+of+cats")

    def test_claude_can_request_a_tool(self):
        self.answer('[tool:{"name": "system", "args": {"what": "disk", "extra": 1}}]')
        self.assertIn("disk free", self.router.handle("am I running out of room"))

    def test_claude_cannot_request_an_unknown_tool(self):
        self.answer('[tool:{"name": "shell", "args": {"cmd": "ls"}}]')
        self.assertEqual(self.router.handle("list my files"), "Can't do that yet. Logged it.")

    def test_turn_off_phrases(self):
        for phrase in ["turn yourself off", "Turn off.", "shut down", "can you shut yourself down please",
                       "okay, power off Cyrus", "turn off yourself"]:
            self.router.shutdown = False
            self.assertEqual(self.router.handle(phrase), "Powering down.", phrase)
            self.assertTrue(self.router.shutdown, phrase)

    def test_turning_off_other_things_keeps_cyrus_on(self):
        self.router.handle("turn off the music")
        self.router.handle("shut down the browser")
        self.assertFalse(self.router.shutdown)

    def test_claude_can_only_ask_to_turn_cyrus_off(self):
        self.answer("Goodnight. [off]")
        self.assertEqual(self.router.handle("go to bed, you're finished for today"), "Shut me down?")
        self.assertFalse(self.router.shutdown)
        self.assertEqual(self.router.handle("yes", follow_up=True), "Powering down.")
        self.assertTrue(self.router.shutdown)

    def test_shutdown_asks_first_and_runs_only_after_yes(self):
        with mock.patch("subprocess.run") as run:
            self.assertIn("Are you sure", self.router.handle("shut down the computer"))
            run.assert_not_called()
            self.assertEqual(self.router.handle("yes", follow_up=True), "Shutting down.")
        self.assertEqual(run.call_args.args[0][-2:], ["/usr/bin/omarchy-system", "shutdown"])
        self.assertFalse(self.router.shutdown)  # the laptop, not just CYRUS

    def test_no_cancels(self):
        with mock.patch("subprocess.run") as run:
            self.router.handle("restart the laptop")
            self.assertEqual(self.router.handle("no, cancel that", follow_up=True), "Cancelled.")
            self.router.handle("yes", follow_up=True)
        run.assert_not_called()

    def test_a_later_yes_does_not_confirm(self):
        with mock.patch("subprocess.run") as run:
            self.router.handle("reboot")
            self.router.handle("what time is it", follow_up=True)
            self.router.handle("yes", follow_up=True)
        run.assert_not_called()

    def test_a_slow_yes_does_not_confirm(self):
        with mock.patch("subprocess.run") as run:
            self.router.handle("reboot")
            name, args, asked = self.router.pending
            self.router.pending = (name, args, asked - 60)
            self.router.handle("yes", follow_up=True)
        run.assert_not_called()

    def test_claude_cannot_skip_the_question(self):
        self.answer('[tool:{"name": "shutdown", "args": {"action": "restart"}}]')
        with mock.patch("subprocess.run") as run:
            self.assertIn("Are you sure", self.router.handle("give this machine a fresh boot"))
        run.assert_not_called()

    def test_chained_actions_run_in_order(self):
        self.answer('[tool:{"name": "search", "args": {"query": "red pandas", "workspace": "4"}}]\n'
                    '[tool:{"name": "workspace", "args": {"number": "4"}}]')
        done = []
        with mock.patch.object(desktop, "open_url", side_effect=lambda *a: done.append("search")), \
                mock.patch("subprocess.run", side_effect=lambda *a, **k: done.append("switch")):
            reply = self.router.handle("google red pandas on workspace 4 and switch me there")
        self.assertEqual(done, ["search", "switch"])
        self.assertIn("Workspace 4", reply)

    def test_nothing_runs_after_a_question(self):
        self.answer('[tool:{"name": "shutdown", "args": {"action": "restart"}}]\n'
                    '[tool:{"name": "apps", "args": {"app": "browser"}}]')
        with mock.patch("subprocess.run") as run, mock.patch("subprocess.Popen") as popen:
            self.assertIn("Are you sure", self.router.handle("restart and then open the browser"))
        run.assert_not_called()
        popen.assert_not_called()

    def test_which_sentences_need_claude(self):
        for text in ["open spotify and move it to workspace 3", "google cats in workspace 4",
                     "close discord then lock the screen"]:
            self.assertTrue(chain.needs_claude(text), text)
        for text in ["search for salt and pepper", "open spotify", "move spotify to workspace 3",
                     "go to workspace 4", "type open the door and close it"]:
            self.assertFalse(chain.needs_claude(text), text)


if __name__ == "__main__":
    unittest.main()
