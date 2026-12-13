import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "install.sh"
BASH = shutil.which("bash")

# import name -> package name, where they differ. "gi" is PyGObject from the system.
PACKAGE_NAMES = {
    "faster_whisper": "faster-whisper",
    "kokoro_onnx": "kokoro-onnx",
    "recurring_ical_events": "recurring-ical-events",
}
SYSTEM_MODULES = {"gi"}


def run_script(*args, home):
    env = dict(os.environ, HOME=str(home))
    return subprocess.run([BASH, str(SCRIPT), *args], env=env, cwd=str(home),
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)


@unittest.skipUnless(BASH, "bash is not installed")
class InstallScriptTests(unittest.TestCase):
    def test_syntax(self):
        r = subprocess.run([BASH, "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_dry_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as home:
            r = run_script("--dry-run", "--yes", home=home)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(os.listdir(home), [])
            for n in range(1, 11):
                self.assertIn(f"Step {n}:", r.stdout)

    def test_dry_run_no_voice(self):
        with tempfile.TemporaryDirectory() as home:
            r = run_script("--dry-run", "--yes", "--no-voice", home=home)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(os.listdir(home), [])
            self.assertIn("--no-voice", r.stdout)
            self.assertNotIn("tailscale", r.stdout)

    def test_tailscale_check_is_not_fatal(self):
        with tempfile.TemporaryDirectory() as home:
            r = run_script("--dry-run", "--yes", home=home)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("tailscale:", r.stdout)

    def test_help(self):
        with tempfile.TemporaryDirectory() as home:
            r = run_script("--help", home=home)
            self.assertEqual(r.returncode, 0)
            for opt in ("--yes", "--start", "--no-voice", "--dry-run", "--uninstall"):
                self.assertIn(opt, r.stdout)

    def test_unknown_option(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertNotEqual(run_script("--bogus", home=home).returncode, 0)

    def test_uninstall_dry_run(self):
        with tempfile.TemporaryDirectory() as home:
            r = run_script("--uninstall", "--dry-run", "--yes", home=home)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(os.listdir(home), [])
            self.assertIn("uninstall", r.stdout.lower())

    def test_uninstall_dry_run_names_installed_files(self):
        with tempfile.TemporaryDirectory() as home:
            h = Path(home)
            (h / ".local/share/applications").mkdir(parents=True)
            (h / ".local/share/applications/cyrus.desktop").write_text("x")
            r = run_script("--uninstall", "--dry-run", "--yes", home=home)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("would remove", r.stdout)
            self.assertTrue((h / ".local/share/applications/cyrus.desktop").exists())


class RequirementsTests(unittest.TestCase):
    def test_requirements_cover_imports(self):
        reqs = set()
        for line in (ROOT / "requirements.txt").read_text().splitlines():
            line = line.split("#")[0].strip()
            if line:
                reqs.add(line.lower().replace("_", "-").replace(".", "-"))
        stdlib = set(sys.stdlib_module_names)
        needed = set()
        for path in list((ROOT / "cyrus").glob("*.py")) + list((ROOT / "plugins").glob("*/*.py")):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Import):
                    names = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module.split(".")[0]]
                else:
                    continue
                for name in names:
                    if name in stdlib or name in SYSTEM_MODULES or name in ("cyrus", "plugins"):
                        continue
                    if (ROOT / "plugins" / path.parent.name / f"{name}.py").exists():
                        continue  # a sibling file inside the same plugin
                    needed.add(PACKAGE_NAMES.get(name, name))
        self.assertTrue(needed, "import scan found nothing")
        for pkg in needed:
            self.assertIn(pkg.lower().replace("_", "-"), reqs, f"{pkg} missing from requirements.txt")


if __name__ == "__main__":
    unittest.main()
