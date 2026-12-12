import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import config, gdrive, llm, plugins
from cyrus.router import Router

loaded = plugins.load_all(config.PLUGIN_DIR)[0]
FILES = [
    {"id": "d1", "name": "Project ATLAS plan", "mimeType": gdrive.DOC},
    {"id": "s1", "name": "ATLAS parts", "mimeType": gdrive.SHEET},
    {"id": "d2", "name": "English essay", "mimeType": gdrive.DOC},
]


class DriveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        offline = llm.Unavailable("offline")
        for patcher in (
            mock.patch.object(config, "DATA_DIR", Path(tmp.name)),
            mock.patch.object(gdrive, "FILE", Path(tmp.name) / "google.json"),
            mock.patch.object(gdrive, "connected", return_value=True),
            mock.patch.object(gdrive, "files", return_value=FILES),
            mock.patch.object(llm, "pick_tool", side_effect=offline),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.router = Router(loaded)

    def ask_edit(self, args):
        answer = '[tool:{"name": "driveedit", "args": ' + args + "}]"
        with mock.patch.object(llm, "ask_claude", return_value=answer):
            return self.router.handle("change my file")

    def test_find_by_spoken_name(self):
        self.assertEqual(gdrive.find("my parts spreadsheet", FILES)["id"], "s1")
        self.assertEqual(gdrive.find("atlas plan doc", FILES)["id"], "d1")
        self.assertEqual(gdrive.find("the essay", FILES)["id"], "d2")
        self.assertIsNone(gdrive.find("taxes", FILES))

    def test_nothing_is_saved_without_a_yes(self):
        with mock.patch.object(gdrive, "add_row") as add:
            question = self.ask_edit('{"file": "parts sheet", "action": "add_row", "text": "USB cable | 2"}')
            self.assertIn("Add a row to ATLAS parts saying: USB cable, 2.", question)
            add.assert_not_called()
            self.assertEqual(self.router.handle("yes"), "Saved to ATLAS parts.")
        add.assert_called_once_with("s1", ["USB cable", "2"])

    def test_no_cancels(self):
        with mock.patch.object(gdrive, "add_line") as add:
            self.ask_edit('{"file": "essay", "action": "add_line", "text": "The end"}')
            self.assertEqual(self.router.handle("no"), "Cancelled.")
        add.assert_not_called()

    def test_cell_change_reads_back_the_old_value(self):
        with mock.patch.object(gdrive, "cell", return_value="3"):
            question = self.ask_edit('{"file": "parts", "action": "set_cell", "cell": "b4", "text": "5"}')
        self.assertIn("change cell B4 from 3 to 5", question)

    def test_claude_cannot_skip_the_question_or_pick_the_file_id(self):
        with mock.patch.object(gdrive, "add_line") as add:
            self.ask_edit('{"file": "essay", "action": "add_line", "text": "x", "file_id": "evil"}')
            add.assert_not_called()
            self.router.handle("yes")
        add.assert_called_once_with("d2", "x")

    def test_other_actions_are_refused(self):
        reply = self.ask_edit('{"file": "essay", "action": "delete", "text": "x"}')
        self.assertIn("Nothing else", reply)
        self.assertIsNone(self.router.pending)

    def test_file_contents_never_enter_the_conversation(self):
        with mock.patch.object(gdrive, "read", return_value="top secret"), \
                mock.patch.object(llm, "answer_about_file", return_value="It says top secret."):
            self.assertIn("top secret", self.router.handle("summarize my essay document"))
        self.assertNotIn("secret", self.router.history[-1][1])

    def test_formulas_are_stored_as_text(self):
        self.assertEqual(gdrive.value("=IMPORTXML(1)"), "=IMPORTXML(1)")
        self.assertEqual(gdrive.value("5"), 5)
        with mock.patch.object(gdrive, "call") as call:
            gdrive.add_row("s1", ["=1+1"])
        self.assertEqual(call.call_args.args[1]["valueInputOption"], "RAW")


if __name__ == "__main__":
    unittest.main()
