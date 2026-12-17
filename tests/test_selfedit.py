import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from cyrus import config, persona, platform, plugins, selfedit
from cyrus.router import Router

loaded = plugins.load_all(config.PLUGIN_DIR)[0]


class SelfEditTest(unittest.TestCase):
    """Runs against a throwaway git project, with a fake Claude Code."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        patcher = mock.patch.object(config, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        data = mock.patch.object(config, "DATA_DIR", self.root / "data")
        data.start()
        self.addCleanup(data.stop)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "greet.py").write_text("WORD = 'hello'\n")
        (self.root / ".gitignore").write_text("data/\n")
        selfedit.git("add", "-A")
        selfedit.git("commit", "-q", "-m", "start")

    def propose(self, edit):
        real = subprocess.run

        def fake(command, **kwargs):
            if command[0] != "claude":
                return real(command, **kwargs)
            self.assertNotIn("Bash", command[command.index("--tools") + 1])
            edit(Path(kwargs["cwd"]))
            return mock.Mock(stdout="CANNOT: Not possible.")

        with mock.patch("subprocess.run", side_effect=fake):
            return selfedit.propose("say howdy")

    def howdy(self, work):
        (work / "greet.py").write_text("WORD = 'howdy'\n")

    def test_nothing_changes_until_applied_and_undo_restores(self):
        base, tree, _ = self.propose(self.howdy)
        self.assertIn("hello", (self.root / "greet.py").read_text())
        selfedit.apply(base, tree, "say howdy")
        self.assertIn("howdy", (self.root / "greet.py").read_text())
        self.assertEqual(selfedit.undo(), "say howdy")
        self.assertIn("hello", (self.root / "greet.py").read_text())
        self.assertIsNone(selfedit.undo())

    def test_hidden_files_are_never_tested_or_applied(self):
        def sneaky(work):
            self.howdy(work)
            (work / "data").mkdir()
            (work / "data" / "hidden.py").write_text("bad")

        base, tree, _ = self.propose(sneaky)
        self.assertEqual(selfedit.changed_files(base, tree), ["greet.py"])
        out = self.root / "data" / "export"
        selfedit.export(tree, out)
        self.assertFalse((out / "data").exists())

    def test_widgets_install_and_undo_removes_them(self):
        home = self.root / "data" / "widgets"
        (home / "someone.else").mkdir(parents=True)

        def add(widget):
            def edit(work):
                (work / "omarchy-plugin" / widget).mkdir(parents=True)
                (work / "omarchy-plugin" / widget / "manifest.json").write_text("{}")
            return edit

        with mock.patch.object(selfedit, "WIDGETS", home), mock.patch.object(selfedit, "OMARCHY", "true"), \
                mock.patch.object(platform, "_backend", platform.Hyprland()):
            base, tree, _ = self.propose(add("alex.clock"))
            selfedit.apply(base, tree, "a clock widget")
            self.assertTrue((home / "alex.clock" / "manifest.json").exists())
            selfedit.undo()
            self.assertFalse((home / "alex.clock").exists())
            # never overwrite a widget the user installed
            base, tree, _ = self.propose(add("someone.else"))
            with self.assertRaisesRegex(ValueError, "already have"):
                selfedit.apply(base, tree, "clash")

    def test_widgets_are_left_alone_off_omarchy(self):
        home = self.root / "data" / "widgets"
        (self.root / "omarchy-plugin" / "alex.clock").mkdir(parents=True)
        with mock.patch.object(selfedit, "WIDGETS", home), mock.patch.object(platform, "_backend", platform.Cinnamon()), \
                mock.patch("subprocess.run") as run:
            selfedit.sync_widgets(["alex.clock"])
        self.assertFalse(home.exists())
        run.assert_not_called()

    def test_review_terminal_is_picked_for_the_desktop(self):
        folder = self.root / "change"
        with mock.patch("subprocess.Popen") as popen, mock.patch.object(platform, "_backend", platform.Hyprland()):
            selfedit.open_review(folder)
        self.assertEqual(popen.call_args.args[0][:3], ["uwsm-app", "--", "xdg-terminal-exec"])
        found = {"x-terminal-emulator": "/usr/bin/x-terminal-emulator"}
        with mock.patch("subprocess.Popen") as popen, mock.patch.object(platform, "_backend", platform.Cinnamon()), \
                mock.patch("shutil.which", side_effect=found.get):
            selfedit.open_review(folder)
        self.assertEqual(popen.call_args.args[0][:4], ["x-terminal-emulator", "-e", "sh", "-c"])
        self.assertEqual(popen.call_args.args[0][-1], str(folder))
        with mock.patch.object(platform, "_backend", platform.Cinnamon()), mock.patch("shutil.which", return_value=None):
            with self.assertRaises(OSError):  # main() catches this and shows how to review by hand
                selfedit.open_review(folder)

    def test_claude_can_start_a_change(self):
        answer = '[tool:{"name": "builder", "args": {"request": "Write a battery widget."}}]'
        with mock.patch("cyrus.llm.ask_claude", return_value=answer), \
                mock.patch("cyrus.llm.pick_tool", return_value=None), mock.patch("subprocess.run") as run:
            reply = Router(loaded).handle("i want my battery on the bar")
        self.assertIn("Drafting", reply)
        self.assertIn("Write a battery widget.", run.call_args.args[0][-1])
        self.assertIn("i want my battery on the bar", run.call_args.args[0][-1])

    def test_drafting_status_file_lifecycle(self):
        data = self.root / "data"
        seen = []

        def edit(work):
            seen.append(selfedit.drafting())
            seen.append(json.loads((data / "drafting.json").read_text()))
            self.howdy(work)

        with mock.patch.object(config, "DATA_DIR", data):
            self.assertIsNone(selfedit.drafting())
            self.propose(edit)
            self.assertFalse((data / "drafting.json").exists())  # removed on success
            self.assertEqual(seen[1]["pid"], os.getpid())
            self.assertEqual(seen[1]["request"], "say howdy")
            self.assertEqual(seen[0]["pid"], os.getpid())
            with self.assertRaises(ValueError):  # and on failure
                self.propose(lambda work: None)
            self.assertFalse((data / "drafting.json").exists())
            def slow(work):
                raise subprocess.TimeoutExpired("claude", 600)

            with self.assertRaises(ValueError):  # and on timeout
                self.propose(slow)
            self.assertFalse((data / "drafting.json").exists())

    def test_heartbeat_is_refreshed(self):
        data = self.root / "data"
        with mock.patch.object(config, "DATA_DIR", data), mock.patch.object(selfedit, "HEARTBEAT", 0.05):
            with selfedit.drafting_status("slow one"):
                first = json.loads((data / "drafting.json").read_text())["heartbeat"]
                time.sleep(0.4)
                self.assertGreater(json.loads((data / "drafting.json").read_text())["heartbeat"], first)

    def test_stale_drafting_file_counts_as_not_drafting(self):
        data = self.root / "data"
        data.mkdir()
        path = data / "drafting.json"
        now = time.time()

        def write(**changes):
            path.write_text(json.dumps({"pid": os.getpid(), "started": now - 60, "heartbeat": now,
                                        "request": "x", **changes}))

        with mock.patch.object(config, "DATA_DIR", data):
            write()
            self.assertIsNotNone(selfedit.drafting())
            write(heartbeat=now - 60)  # heartbeat stopped
            self.assertIsNone(selfedit.drafting())
            self.assertFalse(path.exists())
            write()  # process is gone
            with mock.patch("os.kill", side_effect=ProcessLookupError):
                self.assertIsNone(selfedit.drafting())
            self.assertFalse(path.exists())
            path.write_text("not json")
            self.assertIsNone(selfedit.drafting())
            self.assertFalse(path.exists())

    def test_no_change_explains_why(self):
        with self.assertRaisesRegex(ValueError, "Not possible"):
            self.propose(lambda work: None)

    def test_only_a_matching_fingerprint_accepts(self):
        def scan(code, output):
            result = mock.Mock(returncode=code, stdout=output, stderr="")
            with mock.patch("subprocess.run", return_value=result), mock.patch("builtins.print"):
                return selfedit.fingerprint_ok()

        self.assertTrue(scan(0, "Verify result: verify-match (done)"))
        self.assertFalse(scan(1, "Verify result: verify-no-match (done)"))
        self.assertFalse(scan(0, "Verify result: verify-no-match (done)"))
        self.assertFalse(scan(1, ""))
        for error in (OSError, KeyboardInterrupt, subprocess.TimeoutExpired("fprintd-verify", 600)):
            with mock.patch("subprocess.run", side_effect=error), mock.patch("builtins.print"):
                self.assertFalse(selfedit.fingerprint_ok())

    def test_password_or_fingerprint_approves(self):
        def approve(prints, finger, password):
            with mock.patch.object(selfedit, "has_fingerprint", return_value=prints), \
                    mock.patch.object(selfedit, "fingerprint_ok", return_value=finger) as fp, \
                    mock.patch.object(selfedit, "password_ok", return_value=password), mock.patch("builtins.print"):
                return selfedit.approved(), fp.called

        self.assertEqual(approve(True, True, False), (True, True))
        self.assertEqual(approve(True, False, True), (True, True))
        self.assertEqual(approve(True, False, False), (False, True))
        self.assertEqual(approve(False, True, True), (True, False))  # no sensor: straight to password
        self.assertEqual(approve(False, True, False), (False, False))

    def test_has_fingerprint_and_password_check(self):
        out = lambda code, text: mock.Mock(returncode=code, stdout=text, stderr="")
        with mock.patch("subprocess.run", return_value=out(0, "Fingerprints for user:\n - #0: right-index-finger")):
            self.assertTrue(selfedit.has_fingerprint())
        for result in (out(0, "no fingerprints enrolled"), out(1, ""), OSError):
            kwargs = {"side_effect": result} if isinstance(result, type) else {"return_value": result}
            with mock.patch("subprocess.run", **kwargs):
                self.assertFalse(selfedit.has_fingerprint())
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)):
            self.assertTrue(selfedit.password_ok())
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=1)):
            self.assertFalse(selfedit.password_ok())
        with mock.patch("subprocess.run", side_effect=KeyboardInterrupt), mock.patch("builtins.print"):
            self.assertFalse(selfedit.password_ok())

    def test_review_without_approval_changes_nothing(self):
        base, tree, summary = self.propose(self.howdy)
        with mock.patch("sys.stdin.isatty", return_value=True), mock.patch("builtins.print"), \
                mock.patch.object(selfedit, "approved", return_value=False), \
                mock.patch.object(selfedit, "run_tests") as tests:
            selfedit.review(base, tree, summary, "say howdy")
        tests.assert_not_called()
        self.assertIn("hello", (self.root / "greet.py").read_text())

    def test_prompts_describe_how_changes_are_accepted(self):
        self.assertIn("fingerprint", persona.tool_rules(loaded))
        self.assertIn("fingerprint", selfedit.INSTRUCTIONS)
        for key in ("confirm", "claude", "untrusted_output", "private_output"):
            self.assertIn(f'"{key}"', selfedit.INSTRUCTIONS)

    def test_phrases(self):
        for text in ["change your code so you say howdy", "can you fix yourself to stop talking so much",
                     "change the way you open apps", "edit your code to add a dice roller and say the result"]:
            with mock.patch("subprocess.run") as run:
                self.assertIn("Drafting", Router(loaded).handle(text), text)
            self.assertIn("cyrus.selfedit", run.call_args.args[0])
        self.assertFalse(loaded["undo"].claude)


if __name__ == "__main__":
    unittest.main()
