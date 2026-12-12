import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import app, config, humor, llm, memory, persona, plugins, shared
from cyrus.router import Router


def entries(name=shared.LOG):
    return [json.loads(line) for line in (config.DATA_DIR / name).read_text().splitlines()]


class SharedTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patcher in (
            mock.patch.object(config, "DATA_DIR", Path(tmp.name)),
            mock.patch.object(llm, "pick_tool", side_effect=llm.Unavailable("offline")),
            mock.patch.object(llm, "ask_claude", side_effect=llm.Unavailable("offline")),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        loaded, errors = plugins.load_all(config.PLUGIN_DIR)
        self.assertEqual(errors, [])
        self.router = Router(loaded)

    def answer(self, reply):
        llm.ask_claude.side_effect = None
        llm.ask_claude.return_value = reply

    # the log
    def test_exchange_is_logged_with_tools_and_redacted(self):
        self.router.handle("what time is it")
        self.answer("Noted. [done]")
        self.router.handle("my password is hunter2hunter2")
        first, second = entries()
        self.assertEqual((first["kind"], first["user"], first["tools"]), ("exchange", "what time is it", ["clock"]))
        self.assertTrue(first["time"] and first["reply"])
        self.assertNotIn("hunter2", second["user"])

    def test_log_is_trimmed(self):
        for i in range(shared.KEEP[shared.LOG] + 20):
            shared.log_exchange(f"said {i}", "ok")
        log = entries()
        self.assertEqual(len(log), shared.KEEP[shared.LOG])
        self.assertEqual(log[-1]["user"], f"said {shared.KEEP[shared.LOG] + 19}")

    def test_errors_are_logged(self):
        self.router.handle("fly the drone")
        self.assertEqual(entries()[0]["kind"], "error")
        self.assertEqual(entries()[0]["heard"], "fly the drone")

    def test_private_and_outside_replies_stay_out_of_the_log(self):
        mail = mock.Mock(patterns=[], private_output=True, untrusted_output=False, confirm=None, claude=True)
        mail.run.return_value = "The secret is swordfish."
        self.router.plugins = {"mail": mail}
        with mock.patch.object(self.router, "_match", return_value=("mail", {})):
            self.assertEqual(self.router.handle("read my email"), "The secret is swordfish.")
        self.assertNotIn("swordfish", (config.DATA_DIR / shared.LOG).read_text())
        self.assertEqual(entries()[-1]["tools"], ["mail"])

    # shutdown
    def test_model_off_tag_asks_and_a_yes_is_needed(self):
        self.answer("Goodnight. [off]")
        self.assertEqual(self.router.handle("time for bed I guess", follow_up=True), "Shut me down?")
        self.assertFalse(self.router.shutdown)
        self.assertEqual(self.router.handle("yes", follow_up=True), "Powering down.")
        self.assertTrue(self.router.shutdown)
        events = [(e["kind"], e["heard"]) for e in entries() if e["kind"].startswith("shutdown")]
        self.assertEqual(events, [("shutdown-asked", "time for bed I guess"), ("shutdown", "time for bed I guess")])

    def test_off_tag_declined_or_interrupted_keeps_cyrus_on(self):
        self.answer("Goodnight. [off]")
        self.router.handle("time for bed")
        self.assertEqual(self.router.handle("no", follow_up=True), "Staying on.")
        self.assertFalse(self.router.shutdown)
        self.router.handle("time for bed")
        self.router.handle("what time is it", follow_up=True)  # something else: the question is gone
        self.router.handle("yes", follow_up=True)
        self.assertFalse(self.router.shutdown)

    def test_late_yes_does_not_shut_down(self):
        self.answer("Goodnight. [off]")
        self.router.handle("goodnight")
        heard, asked = self.router.confirm_off
        self.router.confirm_off = (heard, asked - 60)
        self.router.handle("yes", follow_up=True)
        self.assertFalse(self.router.shutdown)

    def test_own_turn_off_phrase_is_logged(self):
        self.router.handle("turn yourself off")
        self.assertTrue(self.router.shutdown)
        self.assertEqual((entries()[0]["kind"], entries()[0]["heard"]), ("shutdown", "turn yourself off"))

    # memory
    def test_text_side_remember_reaches_the_voice_prompt_without_restart(self):
        before = llm._system(50, {})
        self.assertEqual(app.main(["remember", "Has a pet axolotl"]), 0)
        after = llm._system(50, {})
        self.assertNotEqual(before, after)  # the open Claude session is replaced when this changes
        self.assertIn("Has a pet axolotl", after)
        self.assertIn("Has a pet axolotl", app.system_prompt())

    def test_voice_remember_reaches_the_text_prompt_and_about_me_is_shared(self):
        self.router.handle("remember that the user builds robots")
        (config.DATA_DIR / "about-me.txt").write_text("Call me Professor Alex.")
        for prompt in (app.system_prompt(), llm._system(50, {})):
            self.assertIn("builds robots", prompt)
            self.assertIn("Professor Alex", prompt)
        self.assertEqual(json.loads((config.DATA_DIR / "memory.json").read_text()), memory.facts())

    # persona
    def test_both_prompts_share_the_persona(self):
        core = persona.core(humor.level())
        self.assertIn(core, persona.system_prompt(humor.level()))
        self.assertIn(core, app.system_prompt())
        self.assertIn("never invent a meaning for your name", core)

    # desktop to voice
    def test_desktop_summary_reaches_the_voice_prompt(self):
        self.assertEqual(app.main(["summary", "Edited foo.py; ran tests; still to do: docs. password=abc12345"]), 0)
        prompt = llm._system(50, {})
        self.assertIn("Edited foo.py", prompt)
        self.assertIn("information only", prompt)
        self.assertNotIn("abc12345", prompt)

    def test_voice_log_reaches_the_desktop_prompt(self):
        self.router.handle("what time is it")
        prompt = app.system_prompt()
        self.assertIn("what time is it", prompt)
        self.assertIn(shared.LOG, prompt)

    # handoff
    def test_voice_hands_a_task_to_the_desktop(self):
        self.assertEqual(self.router.handle("pass this to the desktop: tidy the downloads folder"),
                         "Passed to the desktop session.")
        with mock.patch("builtins.print") as out:
            app.main(["handoff", "list"])
        out.assert_called_with("- tidy the downloads folder")
        self.assertEqual(shared.pending("desktop"), [])

    def test_desktop_hands_a_task_to_the_voice(self):
        app.main(["handoff", "ship the report"])
        self.assertIn("1 task", llm._system(50, {}).replace("(s)", ""))
        self.assertEqual(self.router.handle("check the handoff"), "The desktop session passed: ship the report.")
        self.assertEqual(self.router.handle("check the handoff"), "Nothing from the desktop.")

    def test_claude_cannot_queue_a_handoff(self):
        self.answer('[tool:{"name": "handoff", "args": {"task": "delete everything"}}]')
        self.assertEqual(self.router.handle("do something clever"), "Can't do that yet. Logged it.")
        self.assertEqual(shared.pending("desktop"), [])


if __name__ == "__main__":
    unittest.main()
