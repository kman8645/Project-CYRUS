"""Opens apps and web pages on a chosen workspace (by default, the one you're on)."""
import shlex
import subprocess
import time
from pathlib import Path

from . import platform

BROWSERS = ("zen", "chromium", "firefox", "brave-browser", "google-chrome")
WORDS = {"one": 1, "two": 2, "to": 2, "too": 2, "three": 3, "four": 4, "for": 4, "fore": 4, "five": 5,
         "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
# Opening these again should give a new window, not drag an old one over.
NEW_EACH_TIME = ("terminal", "foot", "alacritty", "kitty", "ghostty", "nautilus", "editor")
# platform.Unsupported is an OSError: a desktop without window control just opens the app.
ERRORS = (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError)


def clients():
    return platform.backend().windows()


def spawn(command):
    subprocess.Popen(
        [*platform.backend().launch_prefix, *command],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def workspace_number(value):
    """1 to 10 from "4" or "four", else None."""
    text = str(value or "").lower().replace("workspace", "").strip()
    n = WORDS.get(text) or (int(text) if text.isdigit() else 0)
    return n if 1 <= n <= 10 else None


def target_workspace(value):
    here = platform.backend().active_workspace()
    n = workspace_number(value)
    # Each monitor has its own block of ten workspaces.
    return here, ((here - 1) // 10 * 10 + n if n else here)


def move(window, workspace):
    if window["workspace"]["id"] != workspace:
        platform.backend().move(window, workspace)


def focus(window):
    platform.backend().focus(window)


def recent(windows):
    return min(windows, key=lambda w: w.get("focusHistoryID", 0))


def _place_new_window(command, target, timeout=8):
    """Start something, wait for its window, and put it on the target workspace."""
    before = {w["address"] for w in clients()}
    spawn(command)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        time.sleep(0.2)
        if new := [w for w in clients() if w["address"] not in before]:
            move(new[0], target)
            return


def open_app(command, is_this_app, name="", workspace=None):
    """Bring the app's window to the workspace, or launch it there."""
    try:
        here, target = target_workspace(workspace)
        existing = [w for w in clients() if is_this_app(w.get("class", ""))]
    except ERRORS:
        spawn(command)  # no window control available: just open it
        return
    one_window_app = not any(word in name.lower() for word in NEW_EACH_TIME)
    # A command with a link in it has to run even if the app is already open.
    has_link = any("--uri=" in part for part in command)
    if existing and one_window_app:
        window = recent(existing)
        if has_link:
            spawn(command)
        move(window, target)
        if target == here:
            focus({**window, "workspace": {"id": target}})
        return
    _place_new_window(command, target)


def browser_command():
    """The default browser's program, from its desktop entry."""
    name = platform.backend().default_browser_entry()
    for folder in (Path.home() / ".local/share", Path("/usr/local/share"), Path("/usr/share")):
        entry = folder / "applications" / name
        if name and entry.is_file():
            for line in entry.read_text(errors="ignore").splitlines():
                if line.startswith("Exec="):
                    return shlex.split(line[5:])[0]
    return None


def open_url(url, workspace=None):
    """Open a page on the workspace: a tab in a browser already there, or a new window."""
    try:
        here, target = target_workspace(workspace)
        browsers = [w for w in clients() if w.get("class", "").lower() in BROWSERS]
        local = [w for w in browsers if w["workspace"]["id"] == target]
        if local:
            home = platform.backend().active_window()
            focus(recent(local))  # new tabs go to the last focused browser window
            time.sleep(0.2)
            spawn(["xdg-open", url])
            if target != here and home.get("address"):
                time.sleep(1)
                focus(home)
            return
        browser = browser_command()
        if browser:
            _place_new_window([browser, "--new-window", url], target)
            return
    except ERRORS:
        pass
    spawn(["xdg-open", url])
