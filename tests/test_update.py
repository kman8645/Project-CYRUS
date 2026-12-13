import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cyrus import app, config, plugins, selfedit, update
from cyrus.router import Router

loaded = plugins.load_all(config.PLUGIN_DIR)[0]
real_run = subprocess.run
IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x"}


def g(folder, *args):
    return real_run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout.strip()


class UpdateTest(unittest.TestCase):
    """Runs against real throwaway git repos: an origin, this machine, and another machine."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        for patcher in (mock.patch.dict(os.environ, IDENTITY), mock.patch.object(config, "DATA_DIR", base / "data")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.origin, self.other, self.root = base / "origin.git", base / "other", base / "root"
        real_run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        real_run(["git", "init", "-q", "-b", "main", str(self.other)], check=True)
        g(self.other, "remote", "add", "origin", str(self.origin))
        self.publish("start.txt")
        real_run(["git", "clone", "-q", str(self.origin), str(self.root)], check=True)
        patcher = mock.patch.object(config, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def publish(self, name):
        """The other machine pushes a new change to origin."""
        (self.other / name).write_text(name)
        g(self.other, "add", "-A")
        g(self.other, "commit", "-q", "-m", f"add {name}")
        g(self.other, "push", "-q", "origin", "main")

    def voice(self, *sentences):
        """Say sentences to CYRUS. Git runs for real; any other command is recorded and not run."""
        others = []

        def fake(command, **kwargs):
            if str(command[0]) == "git":
                return real_run(command, **kwargs)
            others.append(command)
            return mock.Mock(returncode=0, stdout="", stderr="")

        router = Router(loaded)
        with mock.patch("subprocess.run", side_effect=fake):
            replies = [router.handle(s) for s in sentences]
        return replies, others

    def test_check_only_looks(self):
        self.assertIn("up to date", update.check())
        self.publish("new.txt")
        before = g(self.root, "rev-parse", "HEAD")
        self.assertIn("add new.txt", update.check())
        self.assertEqual(g(self.root, "rev-parse", "HEAD"), before)

    def test_voice_asks_before_pulling(self):
        self.publish("new.txt")
        (reply,), others = self.voice("update yourself")
        self.assertIn("Pull it?", reply)
        self.assertEqual(others, [])  # nothing but git ran before the yes
        self.assertFalse((self.root / "new.txt").exists())

    def test_yes_pulls_and_restarts(self):
        self.publish("new.txt")
        replies, others = self.voice("update yourself", "yes")
        self.assertIn("Pulled 1 update", replies[1])
        self.assertTrue((self.root / "new.txt").exists())
        self.assertEqual([c[0] for c in others], ["systemd-run"])

    def test_no_pulls_nothing(self):
        self.publish("new.txt")
        replies, others = self.voice("update yourself", "no")
        self.assertEqual(replies[1], "Cancelled.")
        self.assertEqual(others, [])
        self.assertFalse((self.root / "new.txt").exists())

    def test_nothing_new_asks_nothing(self):
        (reply,), others = self.voice("update yourself")
        self.assertIn("up to date", reply)
        self.assertEqual(others, [])

    def test_origin_unreachable(self):
        g(self.root, "remote", "set-url", "origin", str(self.origin.parent / "nowhere"))
        self.assertIn("couldn't reach origin", update.check())
        (reply,), others = self.voice("update yourself")
        self.assertIn("couldn't reach origin", reply)
        self.assertEqual(others, [])

    def test_no_origin(self):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        (config.DATA_DIR / "auto-push").write_text("")
        g(self.root, "remote", "remove", "origin")
        self.assertIn("no origin", update.check())
        self.assertEqual(update.push(), "")

    def test_unsaved_changes_and_diverged_history_are_never_pulled(self):
        self.publish("new.txt")
        (self.root / "start.txt").write_text("edited")
        self.assertIn("aren't saved", update.pull())
        g(self.root, "checkout", "-q", "start.txt")
        (self.root / "mine.txt").write_text("mine")
        g(self.root, "add", "-A")
        g(self.root, "commit", "-q", "-m", "mine")
        self.assertIn("both changed", update.pull())
        self.assertFalse((self.root / "new.txt").exists())

    def test_push_does_nothing_without_the_auto_push_file(self):
        (self.root / "mine.txt").write_text("mine")
        g(self.root, "add", "-A")
        g(self.root, "commit", "-q", "-m", "mine")
        self.assertEqual(update.push(), "")
        self.assertNotEqual(g(self.origin, "rev-parse", "main"), g(self.root, "rev-parse", "HEAD"))
        g(self.root, "remote", "set-url", "origin", str(self.origin.parent / "nowhere"))
        self.assertEqual(update.push(), "")  # not even an error

    def test_push_sends_a_change_to_origin(self):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        (config.DATA_DIR / "auto-push").write_text("")
        (self.root / "mine.txt").write_text("mine")
        g(self.root, "add", "-A")
        g(self.root, "commit", "-q", "-m", "mine")
        self.assertEqual(update.push(), "")
        self.assertEqual(g(self.origin, "rev-parse", "main"), g(self.root, "rev-parse", "HEAD"))
        g(self.root, "remote", "set-url", "origin", str(self.origin.parent / "nowhere"))
        self.assertIn("couldn't push", update.push())

    def test_accepted_change_is_pushed_after_it_is_live(self):
        with mock.patch("sys.stdin.isatty", return_value=True), mock.patch("builtins.print"), \
                mock.patch.object(selfedit, "git", return_value=""), \
                mock.patch.object(selfedit, "changed_files", return_value=[]), \
                mock.patch.object(selfedit, "approved", return_value=True), \
                mock.patch.object(selfedit, "run_tests", return_value=(True, "")), \
                mock.patch.object(selfedit, "apply"), mock.patch.object(selfedit, "restart_ok", return_value=True), \
                mock.patch.object(selfedit.builder, "say"), mock.patch.object(update, "push", return_value="") as push:
            selfedit.review("base", "tree", "summary", "request")
        push.assert_called_once_with()

    def add_public(self):
        """Give this machine a public remote whose master starts where this machine is."""
        self.public, self.pub_other = self.origin.parent / "public.git", self.origin.parent / "pub_other"
        real_run(["git", "init", "-q", "--bare", "-b", "master", str(self.public)], check=True)
        g(self.root, "push", "-q", str(self.public), "HEAD:master")
        g(self.root, "remote", "add", "public", str(self.public))
        real_run(["git", "clone", "-q", str(self.public), str(self.pub_other)], check=True)

    def publish_public(self, name, text=None):
        (self.pub_other / name).write_text(text or name)
        g(self.pub_other, "add", "-A")
        g(self.pub_other, "commit", "-q", "-m", f"public {name}")
        g(self.pub_other, "push", "-q", "origin", "master")

    def test_public_is_merged_after_origin(self):
        self.add_public()
        self.publish("new.txt")
        self.publish_public("pub.txt")
        replies, others = self.voice("update yourself", "yes")
        self.assertIn("public pub.txt", replies[0])
        self.assertIn("Pulled 1 update", replies[1])
        self.assertIn("Merged 1 from public", replies[1])
        self.assertTrue((self.root / "new.txt").exists())
        self.assertTrue((self.root / "pub.txt").exists())
        self.assertEqual([c[0] for c in others], ["systemd-run"])

    def test_public_only_update_keeps_local_extras(self):
        self.add_public()
        (self.root / "mine.txt").write_text("mine")
        g(self.root, "add", "-A")
        g(self.root, "commit", "-q", "-m", "mine")
        self.publish_public("pub.txt")
        self.assertIn("Public has 1 update", update.check())
        self.assertIn("Merged 1 from public", self.voice("update yourself", "yes")[0][1])
        self.assertTrue((self.root / "mine.txt").exists())
        self.assertTrue((self.root / "pub.txt").exists())
        self.assertIn("up to date", update.check())

    def test_public_conflict_is_aborted(self):
        self.add_public()
        (self.root / "start.txt").write_text("mine")
        g(self.root, "commit", "-q", "-am", "mine")
        self.publish_public("start.txt", "theirs")
        replies, others = self.voice("update yourself", "yes")
        self.assertIn("conflicted", replies[1])
        self.assertEqual((self.root / "start.txt").read_text(), "mine")
        self.assertEqual(g(self.root, "status", "--porcelain"), "")
        self.assertEqual(others, [])

    def test_without_public_nothing_changes(self):
        self.assertNotIn("public", g(self.root, "remote").split())
        self.publish("new.txt")
        with mock.patch.object(update, "restart"):
            reply = update.pull()
        self.assertEqual(reply, "Pulled 1 update. Restarting.")

    def test_terminal_commands(self):
        self.publish("new.txt")
        with mock.patch("builtins.print") as out:
            self.assertEqual(app.main(["check"]), 0)
        self.assertIn("add new.txt", out.call_args.args[0])
        self.assertFalse((self.root / "new.txt").exists())
        with mock.patch.object(update, "restart") as restart, mock.patch("builtins.print"):
            self.assertEqual(app.main(["update"]), 0)
        self.assertTrue((self.root / "new.txt").exists())
        restart.assert_called_once_with()

    def test_phrases(self):
        router = Router(loaded)
        for text in ["update yourself", "please update yourself", "pull the latest updates", "get updates",
                     "can you pull any new changes from github"]:
            self.assertEqual((router._match(text) or ("",))[0], "update", text)
        for text in ["check for updates", "is there an update available", "are you up to date"]:
            self.assertEqual((router._match(text) or ("",))[0], "checkupdates", text)
        self.assertEqual(router._match("update yourself so you can flip a coin")[0], "builder")
        self.assertFalse(loaded["update"].claude)
        self.assertEqual(loaded["update"].confirm, "Pull it?")


if __name__ == "__main__":
    unittest.main()
