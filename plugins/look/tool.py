"""Takes one screenshot, sends it to Claude, then deletes it."""
import os
import subprocess
import tempfile

from cyrus import llm


def run(question=""):
    with tempfile.TemporaryDirectory(dir=os.environ.get("XDG_RUNTIME_DIR")) as folder:
        path = os.path.join(folder, "screen.jpg")
        subprocess.run(["grim", "-s", "0.6", "-t", "jpeg", "-q", "80", path], capture_output=True, timeout=15, check=True)
        with open(path, "rb") as f:
            image = f.read()
    try:
        return llm.look(question or "What is on my screen?", image)
    except llm.Unavailable:
        return "I couldn't look right now."
