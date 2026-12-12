import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import claude_session, config, llm, planning, plugins
from cyrus.router import Router

loaded = plugins.load_all(config.PLUGIN_DIR)[0]


class FakeClaude:
    def __init__(self, system):
        self.heard = []

    def alive(self):
        return True

    def ask(self, message):
        self.heard.append(message)
        return "[ignore]" if "dinner" in message else f"Question {len(self.heard)}?"

    def close(self):
        pass


class PlanningTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patcher in (
            mock.patch.object(config, "DATA_DIR", Path(tmp.name)),
            mock.patch.object(claude_session, "Session", FakeClaude),
            mock.patch.object(llm, "pick_tool", side_effect=llm.Unavailable("offline")),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.router = Router(loaded)

    def say(self, text):
        return self.router.handle(text, follow_up=True)

    def test_talk_it_through_then_add_it(self):
        self.assertIn("Go ahead", self.say("let's plan a new feature"))
        with mock.patch("subprocess.run") as run:
            self.say("i want a study timer")
            self.say("open spotify while it runs")  # part of the idea, not a command
            self.say("thanks")
            self.assertEqual(self.say("dinner is ready"), "")
            run.assert_not_called()
            self.assertEqual(self.router.listen_for, planning.LISTEN_FOR)
            self.assertIn("Drafting", self.say("okay add it"))
        request = run.call_args.args[0][-1]
        self.assertIn("study timer", request)
        self.assertIn("open spotify while it runs", request)
        self.assertNotIn("dinner", request)
        self.assertIsNone(self.router.plan)

    def test_idea_in_the_first_sentence(self):
        self.assertEqual(self.say("i have an idea for a feature that counts my study hours"), "Question 1?")
        self.assertEqual(self.say("never mind"), "Scrapped.")
        self.assertIsNone(self.router.plan)

    def test_phrases(self):
        for text in ["let's plan something", "can we brainstorm a new feature", "i have an idea",
                     "help me design a feature", "planning mode"]:
            self.assertTrue(planning.START.fullmatch(text), text)
        for text in ["what's the plan for today", "open my ideas doc", "add it"]:
            self.assertFalse(planning.START.fullmatch(text), text)
        for text in ["add it", "okay build it", "that's it, add it", "yeah go ahead and add that"]:
            self.assertTrue(planning.BUILD.fullmatch(text), text)


if __name__ == "__main__":
    unittest.main()
