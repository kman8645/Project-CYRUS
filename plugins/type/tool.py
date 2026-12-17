"""Only runs when you say "type ...". Claude can't call it, and it never presses Enter."""
import subprocess

from cyrus import platform


def run(text=""):
    # No newlines or control characters: in a terminal they would run a command.
    clean = "".join(c for c in text if c.isprintable()).strip()
    if not clean:
        return "Type what?"
    try:
        subprocess.run(platform.backend().type_command(clean), capture_output=True, timeout=20, check=True)
    except FileNotFoundError:
        return "I need wtype (Wayland) or xdotool (X11) installed to type."
    return "Typed."
