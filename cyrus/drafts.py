"""Review tools CYRUS drafted. Run: python -m cyrus.drafts"""
import re
import shutil
import subprocess
import sys

from . import config


def drafts():
    """(draft folder, plugin folder) for every draft waiting for review."""
    return [(p.parent.parent, p.parent) for p in sorted(config.DATA_DIR.glob("drafts/*/*/tool.py"))]


def show(text):
    # Strip control characters so a file can't hide lines with terminal escapes.
    print("".join(c if c.isprintable() or c in "\n\t" else "?" for c in text))


def main():
    if not sys.stdin.isatty():
        sys.exit("Run this yourself in a terminal.")
    if not drafts():
        print("No drafts waiting.")
    for draft, plugin in drafts():
        name = plugin.name
        print("=" * 70)
        show(f"Request: {(draft / 'request.txt').read_text().strip()}\nTool: {name}")
        files = sorted(p for p in plugin.rglob("*") if p.is_file() or p.is_symlink())
        for path in files:
            show(f"\n--- {path.relative_to(plugin)} ---\n" + path.read_text(errors="replace"))
        problem = None
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,30}", name):
            problem = "bad name"
        elif (config.PLUGIN_DIR / name).exists():
            problem = "a tool with this name already exists"
        elif sorted(p.name for p in files) != ["manifest.json", "tool.py"] or any(p.is_symlink() for p in files):
            problem = "unexpected files"
        if problem:
            print(f"\nCan't install: {problem}.")
        answer = input("\n[a]pprove, [d]elete, or Enter to skip: ").strip().lower()
        if answer == "a" and not problem:
            shutil.move(plugin, config.PLUGIN_DIR / name)
            shutil.rmtree(draft)
            subprocess.run(["systemctl", "--user", "try-restart", "cyrus"])
            print(f"Installed {name}.")
        elif answer == "d":
            shutil.rmtree(draft)
            print("Deleted.")


if __name__ == "__main__":
    main()
