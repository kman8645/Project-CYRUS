import dataclasses
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import config, llm, plugins, unlock
from cyrus.router import LOCKED_REPLY, Router


class LockedTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patcher in (
            mock.patch.object(config, "DATA_DIR", Path(tmp.name)),
            mock.patch.object(llm, "pick_tool"),
            mock.patch.object(llm, "ask_claude"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        loaded, errors = plugins.load_all(config.PLUGIN_DIR)
        self.assertEqual(errors, [])
        # No plugin really runs: each one just says its name.
        fake = {
            name: dataclasses.replace(p, run=lambda _name=name, **args: _name, prepare=None)
            for name, p in loaded.items()
        }
        self.router = Router(fake, locked=lambda: True)

    def test_allowed_while_locked(self):
        for said, name in {
            "what time is it": "clock",
            "battery percentage": "system",
            "how much battery do i have left": "system",
            "set a timer for five minutes": "reminders",
            "what are my reminders": "reminders",
            "what's the weather": "weather",
        }.items():
            self.assertEqual(self.router.handle(said), name, said)

    def test_everything_else_is_refused(self):
        for said in ["lock the screen", "system status", "how much memory do i have left", "read my notes",
                     "turn yourself off", "humor 0%", "add it", "fly the drone",
                     "close discord then lock the screen"]:
            self.assertEqual(self.router.handle(said), LOCKED_REPLY, said)
        self.assertFalse(self.router.shutdown)
        llm.pick_tool.assert_not_called()
        llm.ask_claude.assert_not_called()

    def test_yes_cannot_confirm_while_locked(self):
        self.router.pending = ("shutdown", {}, float("inf"))
        self.assertEqual(self.router.handle("yes"), LOCKED_REPLY)
        self.assertIsNone(self.router.pending)

    def test_unknown_lock_state_counts_as_locked(self):
        for state, locked in ((unlock.LOCKED, True), (unlock.UNLOCKED, False), (127, True)):
            with mock.patch.object(unlock, "lock_state", return_value=state):
                self.assertEqual(unlock.is_locked(), locked)
        with mock.patch.object(unlock, "lock_state", side_effect=OSError):
            self.assertTrue(unlock.is_locked())


if __name__ == "__main__":
    unittest.main()
