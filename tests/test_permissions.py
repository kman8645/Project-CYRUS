import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import config, plugins


class PermissionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "plugins"
        self.root.mkdir()
        self.data = Path(tmp.name) / "data"
        patcher = mock.patch.object(config, "DATA_DIR", self.data)
        patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, name, permissions):
        folder = self.root / name
        folder.mkdir()
        manifest = {"name": name, "description": "x", "parameters": {}, "patterns": ["hi"]}
        if permissions is not None:
            manifest["permissions"] = permissions
        (folder / "manifest.json").write_text(json.dumps(manifest))
        (folder / "tool.py").write_text("def run(**a):\n    return 'ok'\n")

    def test_known_permissions_load(self):
        self.add("good", ["network", "audio"])
        loaded, errors = plugins.load_all(self.root)
        self.assertIn("good", loaded)
        self.assertEqual(errors, [])

    def test_unknown_none_or_missing_are_refused_and_logged(self):
        self.add("odd", ["network", "root-everything"])
        self.add("empty", [])
        self.add("absent", None)
        loaded, errors = plugins.load_all(self.root)
        self.assertEqual(loaded, {})
        self.assertEqual(len(errors), 3)
        self.assertIn("root-everything", " ".join(errors))
        gaps = (self.data / "gaps.jsonl").read_text()
        self.assertIn("unknown permissions: root-everything", gaps)
        self.assertIn("declares no permissions", gaps)

    def test_every_real_plugin_declares_known_permissions(self):
        for path in config.PLUGIN_DIR.glob("*/manifest.json"):
            declared = json.loads(path.read_text())["permissions"]
            self.assertTrue(declared, path)
            self.assertLessEqual(set(declared), plugins.PERMISSIONS, path)


if __name__ == "__main__":
    unittest.main()
