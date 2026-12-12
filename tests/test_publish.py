import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cyrus import publish

PK = "PRIVATE" + " KEY"  # written in two parts so this file doesn't hit the scan itself

EXCLUDE = "# left out\nplugins/dice\ndata/\n.venv/\n"


class PublishTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        # Only invented placeholders, through a temporary personal strings file and HOME.
        self.home = self.root / "home"
        self.home.mkdir()
        self.strings = self.root / "personal-strings.txt"
        self.strings.write_text("# invented examples\n\nAlex Example\nzebra-handle\nalex@example.org\n")
        env = patch.dict(os.environ, {"HOME": str(self.home), "LOGNAME": "me", "USER": "me",
                                      "CYRUS_PERSONAL_STRINGS": str(self.strings),
                                      "GIT_CONFIG_GLOBAL": str(self.home / ".gitconfig"),
                                      "GIT_CONFIG_NOSYSTEM": "1"})
        env.start()
        self.addCleanup(env.stop)
        self.repo = self.root / "repo"
        self.out = self.root / "out"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "master")
        (self.repo / ".gitignore").write_text("data/\n")
        self.write("share-exclude.txt", EXCLUDE)
        self.write("cyrus/core.py", "print('hi')\n")
        self.write("plugins/dice/tool.py", "x = 1\n")
        self.write("plugins/clock/tool.py", "x = 2\n")
        self.commit("first")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t",
                        "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def publish(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = publish.main(["--target", str(self.out), *args], repo=self.repo)
        return code, output.getvalue()

    def test_excluded_paths_are_absent(self):
        code, output = self.publish()
        self.assertEqual(code, 0)
        self.assertFalse((self.out / "plugins/dice").exists())
        self.assertTrue((self.out / "plugins/clock/tool.py").exists())
        self.assertIn("plugins/dice", output)
        self.assertIn(str(self.out), output)

    def test_untracked_and_ignored_files_never_appear(self):
        self.write("data/memory.json", "[]")
        self.write("notes.txt", "untracked")
        self.write("cyrus/staged_not_committed.py", "x")
        self.git("add", "cyrus/staged_not_committed.py")
        self.assertEqual(self.publish()[0], 0)
        for name in ("data", "notes.txt", "cyrus/staged_not_committed.py"):
            self.assertFalse((self.out / name).exists())

    def test_planted_personal_string_is_reported(self):
        self.write("cyrus/core.py", "ok\nowner = 'Professor Alex Example'\n")
        self.commit("oops")
        code, output = self.publish()
        self.assertEqual(code, 1)
        self.assertIn("cyrus/core.py:2", output)

    def test_strings_from_the_file_hit_with_separators(self):
        for text in ("Alex Example", "alex.example", "A-l-e-x_E_x_a_m_p_l_e", "zebra-handle", "Z.E.B.R.A-HANDLE",
                     "alex@example.org", "a_l_e_x@example.org"):
            with self.subTest(text=text):
                self.assertTrue(self.hits(f"x = '{text}'\n"))
                self.setUp()
        for text in ("zebras", "alexander", "Project ATLAS", "# a comment"):
            with self.subTest(text=text):
                self.assertEqual(self.hits(f"x = '{text}'\n"), [])
                self.setUp()

    def test_no_file_warns_and_init_refuses(self):
        os.environ["CYRUS_PERSONAL_STRINGS"] = str(self.root / "missing.txt")
        code, output = self.publish()
        self.assertEqual(code, 0)
        self.assertIn("No personal-strings.txt found: only generic checks ran.", output)
        self.assertIn("~/.config/cyrus/personal-strings.txt", output)
        shutil.rmtree(self.out)
        code, output = self.publish("--init")
        self.assertEqual(code, 2)
        self.assertFalse((self.out / ".git").exists())

    def test_empty_file_also_refuses_init(self):
        self.strings.write_text("\n# only a comment\n")
        self.assertEqual(self.publish("--init")[0], 2)

    def test_no_personal_list_flag_allows_init(self):
        os.environ["CYRUS_PERSONAL_STRINGS"] = str(self.root / "missing.txt")
        code, output = self.publish("--init", "--no-personal-list")
        self.assertEqual(code, 0)
        self.assertIn("No personal-strings.txt found", output)
        self.assertTrue((self.out / ".git").exists())

    def test_home_path_is_caught(self):
        self.assertEqual(len(self.hits(f"path = '{self.home}/notes'\n")), 1)

    def test_git_email_and_its_name_part_are_caught(self):
        (self.home / ".gitconfig").write_text("[user]\n\temail = quinn.sample@example.net\n")
        self.assertEqual(len(self.hits("a = 'quinn.sample@example.net'\n")), 1)
        self.setUp()
        (self.home / ".gitconfig").write_text("[user]\n\temail = quinn.sample@example.net\n")
        self.assertEqual(len(self.hits("a = 'quinn.sample'\n")), 1)

    def hits(self, text, name="cyrus/core.py"):
        self.write(name, text)
        self.commit("text")
        self.publish()
        return publish.scan(self.out)

    def test_icloud_provider_words_are_not_hits(self):
        text = "ICLOUD = ('iCloud', 'imap.mail.me.com')\nif key == 'icloud':\n"
        self.assertEqual(self.hits(text), [])

    def test_personal_addresses_and_names_hit(self):
        for domain in ("icloud", "me", "gmail", "mac"):
            with self.subTest(domain=domain):
                self.assertEqual(len(self.hits(f"x = 'a@{domain}.com'\n")), 1)
                self.setUp()

    def test_private_key_pattern_is_allowed_only_in_redact(self):
        pattern = f'    (r"-----BEGIN [A-Z ]*{PK}-----.*?(?:-----END [A-Z ]*{PK}-----|\\Z)", H, re.S),\n'
        self.assertEqual(self.hits(pattern, "cyrus/redact.py"), [])
        self.setUp()
        self.assertTrue(self.hits(pattern, "cyrus/other.py"))

    def test_real_key_blocks_still_hit_even_in_redact(self):
        self.assertTrue(self.hits(f"-----BEGIN OPENSSH {PK}-----\n", "cyrus/redact.py"))
        self.setUp()
        self.assertTrue(self.hits(f'p = "[A-Z ]*{PK}"  # -----BEGIN OPENSSH {PK}-----\n', "cyrus/redact.py"))
        self.setUp()
        self.assertTrue(self.hits("A" * 70 + "\n"))

    def test_token_prefixes_hit(self):
        for text in ("sk-an" + "t-x", "gh" + "o_x", "gh" + "p_x"):
            with self.subTest(text=text):
                self.assertTrue(self.hits(f"t = '{text}'\n"))
                self.setUp()

    def test_hit_in_excluded_file_is_not_reported(self):
        self.write("plugins/dice/tool.py", "gh" + "p_secret\n")
        self.commit("excluded")
        self.assertEqual(self.publish()[0], 0)

    def test_clean_tree_gives_zero(self):
        self.assertEqual(self.publish()[0], 0)

    def test_refuses_a_target_that_is_not_empty(self):
        self.out.mkdir()
        (self.out / "x").write_text("")
        self.assertEqual(self.publish()[0], 2)

    def test_init_makes_exactly_one_commit(self):
        self.write("cyrus/more.py", "y = 1\n")
        self.commit("second")
        code, _ = self.publish("--init")
        self.assertEqual(code, 0)
        log = subprocess.run(["git", "-C", str(self.out), "log", "--format=%an|%ae|%s"],
                             check=True, capture_output=True, text=True).stdout.split("\n")
        self.assertEqual([line for line in log if line], ["CYRUS|cyrus@localhost|Initial release"])
        remotes = subprocess.run(["git", "-C", str(self.out), "remote"], check=True, capture_output=True, text=True)
        self.assertEqual(remotes.stdout.strip(), "")

    def test_init_is_skipped_when_there_are_hits(self):
        self.write("cyrus/core.py", "gh" + "p_abc\n")
        self.commit("bad")
        self.assertEqual(self.publish("--init")[0], 1)
        self.assertFalse((self.out / ".git").exists())

    def test_exclude_list_is_never_in_the_copy(self):
        code, output = self.publish()
        self.assertEqual(code, 0)
        self.assertFalse((self.out / "share-exclude.txt").exists())
        self.assertIn("share-exclude.txt", output)

    def test_scan_does_not_skip_any_file(self):
        self.out.mkdir()
        (self.out / "share-exclude.txt").write_text("zebra-handle\n")
        self.assertEqual(len(publish.scan(self.out)), 1)

    # --release

    def pgit(self, *args, env=None):
        return subprocess.run(["git", "-C", str(self.pub), "-c", "user.name=t", "-c", "user.email=t@t",
                               "-c", "commit.gpgsign=false", *args], check=True, capture_output=True,
                              text=True, env={**os.environ, **(env or {})}).stdout

    def make_pub(self):
        self.pub = self.root / "pub"
        self.pub.mkdir()
        self.pgit("init", "-q", "-b", "master")
        (self.pub / "old.txt").write_text("old\n")
        self.pgit("add", "-A")
        old = "2000-01-01T00:00:00 +0000"
        self.pgit("commit", "-q", "-m", "Initial release", env={"GIT_COMMITTER_DATE": old, "GIT_AUTHOR_DATE": old})

    def release(self, *args):
        shutil.rmtree(self.out, ignore_errors=True)
        return self.publish("--release", str(self.pub), *args)

    def count(self):
        return int(self.pgit("rev-list", "--count", "HEAD"))

    def test_release_adds_one_commit_on_top(self):
        self.make_pub()
        first = self.pgit("rev-parse", "HEAD").strip()
        code, output = self.release()
        self.assertEqual(code, 0, output)
        self.assertEqual(self.count(), 2)
        self.assertTrue((self.pub / "plugins/clock/tool.py").exists())
        self.assertFalse((self.pub / "old.txt").exists())
        self.assertFalse((self.pub / "share-exclude.txt").exists())
        self.assertFalse((self.pub / "plugins/dice").exists())
        self.assertIn(self.pgit("rev-parse", "HEAD").strip(), output)
        self.write("cyrus/more.py", "y = 1\n")
        self.write("cyrus/core.py", "print('changed')\n")
        self.commit("add more")
        code, output = self.release()
        self.assertEqual(code, 0, output)
        self.assertEqual(self.count(), 3)
        subprocess.run(["git", "-C", str(self.pub), "merge-base", "--is-ancestor", first, "HEAD"], check=True)
        self.assertEqual(self.pgit("log", "-1", "--format=%an|%ae|%cn|%ce").strip(),
                         "CYRUS|cyrus@localhost|CYRUS|cyrus@localhost")
        self.assertTrue(self.pgit("log", "-1", "--format=%s").startswith("Update"))
        self.assertIn("1 added, 1 changed, 0 removed", output)
        self.assertEqual(self.pgit("status", "--porcelain").strip(), "")
        self.assertEqual(self.pgit("remote").strip(), "")

    def test_release_removes_deleted_files(self):
        self.make_pub()
        self.assertEqual(self.release()[0], 0)
        self.git("rm", "-q", "plugins/clock/tool.py")
        self.commit("remove clock")
        code, output = self.release()
        self.assertEqual(code, 0, output)
        self.assertFalse((self.pub / "plugins/clock").exists())
        self.assertIn("1 removed", output)
        self.assertTrue((self.pub / ".git").is_dir())

    def test_release_with_no_changes_makes_no_commit(self):
        self.make_pub()
        self.assertEqual(self.release()[0], 0)
        code, output = self.release()
        self.assertEqual(code, 0)
        self.assertIn("Nothing changed", output)
        self.assertEqual(self.count(), 2)

    def test_release_refusals(self):
        self.make_pub()
        # a scan hit
        self.write("cyrus/core.py", "owner = 'Alex Example'\n")
        self.commit("bad")
        self.assertEqual(self.release()[0], 1)
        self.write("cyrus/core.py", "ok\n")
        self.commit("fixed")
        # no personal strings file
        os.environ["CYRUS_PERSONAL_STRINGS"] = str(self.root / "missing.txt")
        self.assertEqual(self.release()[0], 2)
        os.environ["CYRUS_PERSONAL_STRINGS"] = str(self.strings)
        # not a git repo
        plain = self.root / "plain"
        plain.mkdir()
        shutil.rmtree(self.out, ignore_errors=True)
        self.assertEqual(self.publish("--release", str(plain))[0], 2)
        # uncommitted changes
        (self.pub / "stray.txt").write_text("x")
        self.assertEqual(self.release()[0], 2)
        (self.pub / "stray.txt").unlink()
        # wrong branch
        self.pgit("checkout", "-q", "-b", "other")
        self.assertEqual(self.release()[0], 2)
        self.pgit("checkout", "-q", "master")
        # the project's own repo
        shutil.rmtree(self.out, ignore_errors=True)
        self.assertEqual(self.publish("--release", str(self.repo))[0], 2)
        self.assertEqual(self.count(), 1)
        self.assertTrue((self.pub / "old.txt").exists())
        self.assertEqual(self.release()[0], 0)

    def test_release_refuses_a_personal_string_in_the_commit_message(self):
        self.make_pub()
        self.write("cyrus/more.py", "y = 1\n")
        self.commit("fix for Alex Example")
        code, output = self.release()
        self.assertEqual(code, 1)
        self.assertNotIn("Alex Example", output)
        self.assertEqual(self.count(), 1)
        self.assertTrue((self.pub / "old.txt").exists())

    def test_release_message_lists_commit_summaries(self):
        self.make_pub()
        self.write("cyrus/more.py", "y = 1\n")
        self.commit("add more")
        self.assertEqual(self.release()[0], 0)
        self.assertIn("- add more", self.pgit("log", "-1", "--format=%B"))


if __name__ == "__main__":
    unittest.main()
