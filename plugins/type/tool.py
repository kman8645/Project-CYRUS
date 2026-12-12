"""Only runs when you say "type ...". Claude can't call it, and it never presses Enter."""
import subprocess


def run(text=""):
    # No newlines or control characters: in a terminal they would run a command.
    clean = "".join(c for c in text if c.isprintable()).strip()
    if not clean:
        return "Type what?"
    subprocess.run(["wtype", "--", clean], capture_output=True, timeout=20, check=True)
    return "Typed."
