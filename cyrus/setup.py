"""First-run setup: python -m cyrus.app setup. Asks a few questions and writes data/about-me.txt."""
import sys

from . import config

HINT = "Run: python -m cyrus.app setup to tell me your name"


def profile_file():
    return config.DATA_DIR / "about-me.txt"


def hint():
    """One line to print at startup when there's no profile yet. Never asks anything."""
    if not profile_file().exists():
        print(HINT)


def ask(question):
    return " ".join(input(f"{question} ").split())


def main():
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Setup needs a terminal to ask you questions. Run it in one: python -m cyrus.app setup")
        return 1
    target = profile_file()
    try:
        if target.exists():
            print(f"There's already a profile in {target}:\n")
            print(target.read_text(errors="replace").strip() + "\n")
            if ask("Replace it? Type yes to replace, or press Enter to keep it:").lower() not in ("yes", "y"):
                print("Kept the old one.")
                return 0
        name = ask("What's your name?")
        call = ask("What should CYRUS call you (a first name or a title, for example)?") or name
        note = ask("Anything else CYRUS should know about you? One line, or Enter to skip:")
    except (EOFError, KeyboardInterrupt):
        print("\nStopped. Nothing was written.")
        return 1
    lines = []
    if name:
        lines.append(f"Name: {name}")
    if call:
        lines.append(f"Always address them as {call}.")
    if note:
        lines.append(note)
    if not lines:
        print("Nothing to save.")
        return 0
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n")
    print(f"Saved to {target}.")
    return 0
