import subprocess

WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


def run(number=""):
    text = str(number).lower()
    n = WORDS.index(text) + 1 if text in WORDS else int(text) if text.isdigit() else 0
    if not 1 <= n <= 10:
        return "Workspaces go from 1 to 10."
    subprocess.run(["hyprctl", "dispatch", f"o.workspaces.focus({n})"], capture_output=True, timeout=5, check=True)
    return f"Workspace {n}."
