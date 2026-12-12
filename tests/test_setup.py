import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import app, config, memory, persona, setup


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "data"  # doesn't exist yet
        for patcher in (mock.patch.dict(os.environ, {"CYRUS_DATA": str(self.data)}),
                        mock.patch.object(config, "DATA_DIR", self.data),
                        mock.patch("sys.stdin.isatty", return_value=True),
                        mock.patch("sys.stdout.isatty", return_value=True)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_setup(self, *answers):
        with mock.patch("builtins.input", side_effect=list(answers)), mock.patch("builtins.print") as out:
            code = setup.main()
        return code, "\n".join(str(c.args[0]) for c in out.call_args_list if c.args)

    def test_writes_the_profile(self):
        code, _ = self.run_setup("Alex Smith", "Alex", "I like chess.")
        self.assertEqual(code, 0)
        self.assertEqual((self.data / "about-me.txt").read_text(),
                         "Name: Alex Smith\nAlways address them as Alex.\nI like chess.\n")

    def test_note_is_optional_and_call_defaults_to_name(self):
        self.run_setup("Alex", "", "")
        self.assertEqual((self.data / "about-me.txt").read_text(), "Name: Alex\nAlways address them as Alex.\n")

    def test_does_not_overwrite_without_a_yes(self):
        self.data.mkdir()
        (self.data / "about-me.txt").write_text("Name: Old\n")
        for answer in ("", "no"):
            code, shown = self.run_setup(answer)
            self.assertEqual(code, 0)
            self.assertIn("Name: Old", shown)
            self.assertEqual((self.data / "about-me.txt").read_text(), "Name: Old\n")

    def test_yes_replaces(self):
        self.data.mkdir()
        (self.data / "about-me.txt").write_text("Name: Old\n")
        self.run_setup("yes", "New", "New", "")
        self.assertEqual((self.data / "about-me.txt").read_text(), "Name: New\nAlways address them as New.\n")

    def test_refuses_without_a_terminal(self):
        with mock.patch("sys.stdin.isatty", return_value=False), mock.patch("builtins.input") as ask:
            code, shown = self.run_setup()
        self.assertEqual(code, 1)
        self.assertIn("terminal", shown)
        ask.assert_not_called()
        self.assertFalse(self.data.exists())

    def test_closed_input_writes_nothing(self):
        with mock.patch("builtins.input", side_effect=["Alex", EOFError]), mock.patch("builtins.print"):
            self.assertEqual(setup.main(), 1)
        self.assertFalse((self.data / "about-me.txt").exists())

    def test_hint_only_without_a_profile(self):
        with mock.patch("builtins.print") as out:
            setup.hint()
        out.assert_called_once_with("Run: python -m cyrus.app setup to tell me your name")
        self.data.mkdir()
        (self.data / "about-me.txt").write_text("Name: A\n")
        with mock.patch("builtins.print") as out:
            setup.hint()
        out.assert_not_called()

    def test_app_setup_subcommand(self):
        with mock.patch.object(setup, "main", return_value=0) as main:
            self.assertEqual(app.main(["setup"]), 0)
        main.assert_called_once_with()

    def test_no_profile_means_no_invented_name(self):
        self.assertEqual(memory.about_me(), "")
        self.assertNotIn("About the user", memory.prompt())
        self.assertIn("call the user 'you'", persona.core(0))


if __name__ == "__main__":
    unittest.main()
