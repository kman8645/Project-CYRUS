import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from cyrus import config, humor, memory, panel, personality, platform, plugins
from cyrus.router import Router


class PanelTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.object(config, "DATA_DIR", Path(tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_panel(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = panel.main(list(args))
        return code, out.getvalue()

    def state(self, *args):
        code, out = self.run_panel(*args)
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_defaults(self):
        self.assertEqual(self.state("state"), {"humor": 75, "swearing": True, "personality": "normal",
                                               "drafting": False, "ready": False})

    def test_shows_a_draft_in_progress(self):
        now = time.time()
        info = {"pid": os.getpid(), "started": now - 134, "heartbeat": now, "request": "say howdy"}
        (config.DATA_DIR / "drafting.json").write_text(json.dumps(info))
        (config.DATA_DIR / "draft-ready").write_text("x")
        state = self.state("state")
        self.assertEqual(state["drafting"]["request"], "say howdy")
        self.assertIn(state["drafting"]["elapsed"], range(134, 138))
        self.assertTrue(state["ready"])

    def test_changes_settings(self):
        self.assertEqual(self.state("humor", "25")["humor"], 25)
        self.assertFalse(self.state("swearing", "off")["swearing"])
        self.assertEqual(self.state("personality", "pirate")["personality"], "pirate")
        self.assertEqual(self.state("personality", "normal")["personality"], "normal")

    def test_custom_personality(self):
        personality.replace("like a cowboy")
        self.assertEqual(self.state("state")["personality"], "custom")

    def test_running_assistant_sees_humor_changes(self):
        router = Router(plugins.load_all(config.PLUGIN_DIR)[0])
        self.state("humor", "0")
        self.assertEqual(router.humor, 0)
        router.handle("humor 50%")
        self.assertEqual(humor.level(), 50)

    def test_edit_memory_opens_the_file_in_the_editor(self):
        path = config.DATA_DIR / "memory.json"
        for backend, command in ((platform.Hyprland(), ["omarchy-launch-editor", str(path)]),
                                 (platform.Cinnamon(), ["xdg-open", str(path)])):
            with mock.patch.object(panel.desktop, "spawn") as spawn, mock.patch.object(platform, "_backend", backend):
                code, out = self.run_panel("edit", "memory")
            self.assertEqual((code, out.strip()), (0, "Opening the memory file."))
            spawn.assert_called_once_with(command)
        self.assertEqual(json.loads(path.read_text()), [])

    def test_edit_memory_keeps_existing_facts(self):
        memory.add("The user is building a robot")
        with mock.patch.object(panel.desktop, "spawn"):
            self.run_panel("edit", "memory")
        self.assertEqual(memory.facts(), ["The user is building a robot"])

    def test_broken_hand_edit_is_not_lost(self):
        (config.DATA_DIR / "memory.json").write_text('["one", "two",]')
        memory.add("three")
        self.assertEqual(memory.facts(), ["three"])
        self.assertEqual((config.DATA_DIR / "memory.json.bak").read_text(), '["one", "two",]')

    def test_only_listed_choices(self):
        for args in (["edit", "/etc/passwd"], ["tool", "shutdown"],["personality", "evil"], ["humor", "lots"], ["swearing", "maybe"], []):
            self.assertEqual(self.run_panel(*args)[0], 1, args)

    def test_tool_buttons_are_real_plugins(self):
        for plugin, _ in panel.TOOLS.values():
            self.assertTrue((config.PLUGIN_DIR / plugin / "tool.py").exists(), plugin)


if __name__ == "__main__":
    unittest.main()
