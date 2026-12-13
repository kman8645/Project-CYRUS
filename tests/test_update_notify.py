import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import config, update


class NotifyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "data"
        patcher = mock.patch.object(config, "DATA_DIR", self.data)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.heads = {"origin/main": "aaa\n", update.PUBLIC: "bbb\n"}

    def run_check(self, found, sender=True):
        sent = []

        def fake_run(command, **kwargs):
            sent.append(command)
            return mock.Mock(returncode=0)

        with mock.patch.object(update, "plan", side_effect=found if isinstance(found, Exception) else None,
                               return_value=None if isinstance(found, Exception) else found), \
                mock.patch.object(update, "git", side_effect=lambda *a: self.heads[a[1]]), \
                mock.patch("shutil.which", return_value="/usr/bin/notify-send" if sender else None), \
                mock.patch("subprocess.run", side_effect=fake_run):
            update.notify_if_new()
        return sent

    def pending(self):
        return (self.data / "update-pending").read_text().strip()

    def test_notifies_once_per_set_of_commits(self):
        found = update.Plan("main", 2, 0, ["a", "b"])
        sent = self.run_check(found)
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], "notify-send")
        self.assertIn("CYRUS has 2 updates. Say update yourself.", sent[0])
        self.assertEqual(self.pending(), "2")
        self.assertEqual(self.run_check(found), [])  # same commits: no nagging
        self.heads["origin/main"] = "ccc\n"
        self.assertEqual(len(self.run_check(update.Plan("main", 3, 0, []))), 1)

    def test_public_only_and_singular(self):
        sent = self.run_check(update.Plan("main", 0, 0, [], 1, ["x"]))
        self.assertIn("CYRUS has 1 update. Say update yourself.", sent[0])

    def test_nothing_new_clears_badge(self):
        self.data.mkdir()
        (self.data / "update-pending").write_text("2\n")
        self.assertEqual(self.run_check(update.Plan("main", 0, 1, [])), [])
        self.assertEqual(self.pending(), "0")

    def test_failure_is_silent(self):
        self.assertEqual(self.run_check(ValueError("no network")), [])
        self.assertFalse((self.data / "update-pending").exists())

    def test_no_notify_send_still_writes_count(self):
        self.assertEqual(self.run_check(update.Plan("main", 1, 0, ["a"]), sender=False), [])
        self.assertEqual(self.pending(), "1")

    def test_notify_send_failure_is_silent(self):
        with mock.patch.object(update, "plan", return_value=update.Plan("main", 1, 0, ["a"])), \
                mock.patch.object(update, "git", return_value="aaa\n"), \
                mock.patch("shutil.which", return_value="/usr/bin/notify-send"), \
                mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("notify-send", 10)):
            update.notify_if_new()
        self.assertFalse((self.data / "update-notified").exists())

    def test_pull_clears_badge(self):
        found = update.Plan("main", 1, 0, ["a"])
        with mock.patch.object(update, "plan", return_value=found), mock.patch.object(update, "git"), \
                mock.patch.object(update, "restart"):
            update.pull()
        self.assertEqual(self.pending(), "0")


if __name__ == "__main__":
    unittest.main()
