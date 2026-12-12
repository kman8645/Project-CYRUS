import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import app, config, memory


class AppTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(config, "DATA_DIR", Path(folder.name))
        patch.start()
        self.addCleanup(patch.stop)

    def test_always_asks_first_and_keeps_secrets_out(self):
        command = app.command()
        self.assertEqual(command[command.index("--permission-mode") + 1], "manual")
        self.assertNotIn("--dangerously-skip-permissions", command)
        for rule in ("Read(~/.config/cyrus/**)", f"Edit(/{config.ROOT}/**)", "WebFetch"):
            self.assertIn(rule, command)
        self.assertIn("--strict-mcp-config", command)

    def test_knows_who_it_is_and_who_you_are(self):
        memory.add("Likes red pandas")
        prompt = app.system_prompt()
        self.assertIn("CYRUS", prompt)
        self.assertIn("Likes red pandas", prompt)

    def test_remember(self):
        self.assertEqual(app.main(["remember", "Has a Raspberry Pi"]), 0)
        self.assertIn("Has a Raspberry Pi", memory.facts())

    def test_drive_is_read_only_and_mail_stays_off_limits(self):
        prompt = app.system_prompt()
        self.assertIn("app drive read", prompt)
        self.assertIn("email, calendar and passwords", prompt)

    def test_drive_writes_need_an_explicit_request_and_confirmation(self):
        prompt = app.system_prompt()
        self.assertIn("drive ...: create", prompt)
        self.assertIn("explicitly asks", prompt)
        self.assertIn("exact file and the exact change", prompt)
        self.assertNotIn("drive delete", prompt)

    def test_drive_write_commands(self):
        from cyrus import gdrive

        items = [{"id": "d1", "name": "ATLAS plan", "mimeType": gdrive.DOC},
                 {"id": "s1", "name": "ATLAS parts", "mimeType": gdrive.SHEET}]
        folder = {"id": "f1", "name": "Archive", "mimeType": gdrive.FOLDER}
        with mock.patch.object(gdrive, "connected", return_value=True), \
                mock.patch.object(gdrive, "files", return_value=items), \
                mock.patch.object(gdrive, "folders", return_value=[folder]), \
                mock.patch.object(gdrive, "create", return_value="Notes") as create, \
                mock.patch.object(gdrive, "add_line") as add_line, \
                mock.patch.object(gdrive, "add_row") as add_row, \
                mock.patch.object(gdrive, "replace", return_value=2) as replace, \
                mock.patch.object(gdrive, "set_cell") as set_cell, \
                mock.patch.object(gdrive, "rename") as rename, \
                mock.patch.object(gdrive, "move") as move, \
                mock.patch("builtins.print"):
            self.assertEqual(app.main(["drive", "create", "doc", "Notes", "hi"]), 0)
            create.assert_called_once_with("doc", "Notes", "hi")
            self.assertEqual(app.main(["drive", "append", "atlas plan", "more"]), 0)
            add_line.assert_called_once_with("d1", "more")
            self.assertEqual(app.main(["drive", "append", "atlas parts","cable | 2"]), 0)
            add_row.assert_called_once_with("s1", ["cable", "2"])
            self.assertEqual(app.main(["drive", "update", "atlas plan","old", "new"]), 0)
            replace.assert_called_once_with("d1", "old", "new")
            self.assertEqual(app.main(["drive", "update", "atlas parts","b4", "5"]), 0)
            set_cell.assert_called_once_with("s1", "B4", "5")
            self.assertEqual(app.main(["drive", "rename", "atlas plan","Plan v2"]), 0)
            rename.assert_called_once_with(items[0], "Plan v2")
            self.assertEqual(app.main(["drive", "move", "atlas plan","archive folder"]), 0)
            move.assert_called_once_with(items[0], folder)

    def test_no_drive_delete_or_share(self):
        self.assertEqual(set(app.DRIVE_ARGS), {"list", "read", "create", "append", "update", "rename", "move"})

    def test_drive_scopes_cover_writes_only_as_needed(self):
        from cyrus import gdrive

        self.assertNotIn("drive.readonly", gdrive.SCOPES)
        self.assertEqual(gdrive.SCOPES.count("/auth/drive "), 1)

    def test_drive_read(self):
        from cyrus import gdrive

        items = [{"id": "d1", "name": "ATLAS plan", "mimeType": gdrive.DOC}]
        with mock.patch.object(gdrive, "connected", return_value=True), \
                mock.patch.object(gdrive, "files", return_value=items), \
                mock.patch.object(gdrive, "read", return_value="the plan") as read, \
                mock.patch("builtins.print") as out:
            self.assertEqual(app.main(["drive", "read", "atlas plan"]), 0)
        read.assert_called_once_with(items[0])
        out.assert_called_with("the plan")


if __name__ == "__main__":
    unittest.main()
