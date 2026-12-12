"""Closes windows the same way Super+W does, so apps can still ask to save."""
import importlib.util
import json
import re
import subprocess
from pathlib import Path

from cyrus import desktop

spec = importlib.util.spec_from_file_location("cyrus_tabs", Path(__file__).with_name("tabs.py"))
tabs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tabs)

# Closing a terminal can kill whatever is running in it, so CYRUS leaves them alone.
TERMINALS = ("foot", "alacritty", "kitty", "ghostty", "terminal")
ALIASES = {
    "browser": ("zen", "chromium", "firefox", "brave", "google-chrome"),
    "web browser": ("zen", "chromium", "firefox", "brave", "google-chrome"),
    "calculator": ("omacalc",),
    "files": ("nautilus",),
    "file manager": ("nautilus",),
}


def squash(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def matches(window_class, spoken):
    """Match on the app's window class only: titles could name any web page."""
    parts = [squash(p) for p in re.split(r"[.\s_]+", window_class) if p]
    whole = squash(window_class)
    for name in ALIASES.get(spoken.lower().strip(), (spoken,)):
        wanted = squash(name)
        if not wanted:
            continue
        if wanted == whole or wanted in parts:
            return True
        # Web apps have classes like chrome-youtube.com__-Default.
        if window_class.startswith(("chrome-", "brave-")) and len(wanted) > 3 and wanted in whole:
            return True
    return False


def close_tab(spoken):
    title = tabs.close(spoken)
    if title is None:
        return f"No tab or app called {spoken}." if spoken else "No browser tab to close."
    return "Closed the tab."


def app_name(spoken):
    """"all the browser windows" -> "browser"."""
    words = [w for w in spoken.lower().split() if w not in ("all", "every", "of", "the", "my", "window", "windows", "app", "apps")]
    return " ".join(words)


def matches_any(window_class, name):
    """Also tries the singular: "calculators", "browsers"."""
    return matches(window_class, name) or (name.endswith("s") and matches(window_class, name[:-1]))


EVERYWHERE = re.compile(r"\b(?:everywhere|(?:on|in|across|from) (?:all|every)(?: of)?(?: the| my)? ?workspaces?)\b", re.IGNORECASE)
NUMBERED = re.compile(r"\b(?:on|in|from) workspace (\w+)", re.IGNORECASE)


def hypr_json(what):
    result = subprocess.run(["hyprctl", what, "-j"], capture_output=True, text=True, timeout=5)
    return json.loads(result.stdout)


def run(app="", workspace=""):
    """Closes windows on the current workspace, unless told "everywhere" or given a number."""
    everywhere = bool(EVERYWHERE.search(app)) or str(workspace).lower() in ("all", "every", "everywhere")
    app = EVERYWHERE.sub("", app)
    if m := NUMBERED.search(app):
        workspace, app = m[1], NUMBERED.sub("", app)
    app = app.strip()
    wants_tab = re.search(r"\b(tab|page|search)\b", app.lower())
    if wants_tab:
        return close_tab(app)
    name = app_name(app)
    # Just "the window" means the one in front.
    current = not name or name in ("this", "that", "current", "this current")
    if squash(name).rstrip("s") in TERMINALS:
        return "I leave terminals alone. Something might be running."
    found = [hypr_json("activewindow")] if current else hypr_json("clients")
    windows = [w for w in found if w.get("address") and (current or matches_any(w.get("class", ""), name))]
    if windows and not current and not everywhere:
        here = hypr_json("activeworkspace")["id"]
        n = desktop.workspace_number(workspace)
        wanted = (here - 1) // 10 * 10 + n if n else here
        elsewhere = sorted({(w["workspace"]["id"] - 1) % 10 + 1 for w in windows})
        windows = [w for w in windows if w["workspace"]["id"] == wanted]
        if not windows:
            places = " and ".join(str(x) for x in elsewhere)
            return f"No {name} on {f'workspace {n}' if n else 'this workspace'}. It's on workspace {places}."
    if windows and all(any(t in w["class"].lower() for t in TERMINALS) for w in windows):
        return "I leave terminals alone. Something might be running."
    windows = [w for w in windows if not any(t in w["class"].lower() for t in TERMINALS)]
    if not windows:
        if current:
            return "No window to close."
        # Not an app, so maybe a website or a search open in a tab.
        return close_tab(name) if tabs.words_for(name) else f"{name} isn't open."
    for window in windows:
        address = window["address"]
        if not re.fullmatch(r"0x[0-9a-f]+", address):
            continue
        subprocess.run(
            ["hyprctl", "dispatch", f'hl.dsp.window.close({{ window = "address:{address}" }})'],
            capture_output=True, timeout=5, check=True,
        )
    return "Closing it." if current else f"Closing {name}."
