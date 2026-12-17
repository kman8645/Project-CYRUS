import unittest
from unittest import mock

from cyrus import config, platform, plugins
from cyrus.router import Router

loaded, errors = plugins.load_all(config.PLUGIN_DIR)


class OmarchyPluginTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(platform, "_backend", platform.Hyprland())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_phrases(self):
        router = Router(loaded)
        for text in [
            "you can install plugins on a Marchi",
            "install plugins on Omarchy",
            "install an Omarchy plugin",
            "can you add a new plugin to my omarchy",
            "add a Marchi plugin please",
        ]:
            self.assertEqual(router._match(text), ("omarchyplugin", {}), text)

    def test_only_your_own_words_can_run_it(self):
        self.assertFalse(loaded["omarchyplugin"].claude)

    def test_opens_a_terminal_without_skipping_questions(self):
        with mock.patch("subprocess.Popen") as popen:
            self.assertIn("terminal", loaded["omarchyplugin"].run())
        command = popen.call_args.args[0]
        self.assertIn("xdg-terminal-exec", command)
        self.assertIn('omarchy plugin add "$link"', command[-1])
        self.assertNotIn("--yes", command[-1])


if __name__ == "__main__":
    unittest.main()
