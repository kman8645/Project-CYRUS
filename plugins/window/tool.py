"""Window control through the desktop backend (Hyprland uses the same actions as Omarchy's keybindings)."""
import re

from cyrus import config, platform
from cyrus.plugins import load_plugin

WORDS = {"one": 1, "two": 2, "to": 2, "too": 2, "three": 3, "four": 4, "for": 4, "fore": 4, "five": 5,
         "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
DIRECTIONS = ("left", "right", "up", "down")
CURRENT = ("", "this", "it", "this window", "the window", "window", "that")


def find(app):
    """The window for a spoken app name, or the focused window."""
    desk = platform.backend()
    if app.lower().strip() in CURRENT:
        window = desk.active_window()
        return window if window.get("address") else None
    matches = load_plugin(config.PLUGIN_DIR / "close").run.__globals__["matches"]
    if app.lower() == "terminal":
        app = "foot"
    windows = desk.windows()
    found = [w for w in windows if matches(w.get("class", ""), app)] or by_title(app, windows)
    # The most recently used one.
    return min(found, key=lambda w: w.get("focusHistoryID", 0)) if found else None


def by_title(app, windows):
    """Websites are browser tabs, so "youtube" or "the soldering video" is only in the title."""
    words = [w for w in re.findall(r"[a-z0-9]+", app.lower()) if w not in ("the", "my", "a", "tab", "window", "video")]
    if not words:
        words = ["youtube"] if "video" in app.lower() else []
    return [w for w in windows if words and all(word in w.get("title", "").lower() for word in words)]


def short_name(window_class):
    return window_class.split(".")[-1].replace("-", " ") or "unknown"


def list_windows():
    spaces = {}
    for w in platform.backend().windows():
        number = w.get("workspace", {}).get("id", 0)
        if number > 0:
            spaces.setdefault((number - 1) % 10 + 1, []).append(short_name(w.get("class", "")))
    if not spaces:
        return "Nothing's open."
    return " ".join(f"Workspace {n}: {', '.join(apps)}." for n, apps in sorted(spaces.items()))


def run(action="list", app="", workspace="", direction=""):
    try:
        return act(action, app, workspace, direction)
    except platform.Unsupported as e:
        return str(e)


def act(action, app, workspace, direction):
    desk = platform.backend()
    action = (action or "list").lower().replace(" ", "")
    app = app or ""
    if action == "list":
        return list_windows()
    if action in ("next", "previous"):
        desk.switch_relative(1 if action == "next" else -1)
        return f"{action.title()} workspace."

    window = find(app)
    if not window:
        return f"{app or 'A window'} isn't open."
    platform.window_id(window)  # refuses anything that isn't a plain window id
    name = short_name(window.get("class", "")) if app.lower().strip() in CURRENT else app

    if action in ("move", "send", "put", "throw") and workspace:
        text = str(workspace).lower()
        n = WORDS.get(text) or (int(text) if text.isdigit() else 0)
        if not 1 <= n <= 10:
            return "Workspaces go from 1 to 10."
        # Each monitor has its own block of ten workspaces.
        here = desk.active_workspace()
        desk.move(window, (here - 1) // 10 * 10 + n)
        return f"Moved {name} to workspace {n}."

    # Everything else acts on the focused window.
    desk.focus(window)
    if action in ("focus", "switch"):
        return f"Here's {name}."
    if action == "fullscreen":
        desk.window_action("fullscreen")
        return "Done."
    if action == "float":
        desk.window_action("float")
        return "Done."
    if action in ("swap", "move") and direction.lower() in DIRECTIONS:
        desk.window_action("swap", direction.lower())
        return f"Moved {direction.lower()}."
    if action in ("bigger", "smaller"):
        desk.window_action("resize", 150 if action == "bigger" else -150)
        return f"{action.title()}."
    return "Move it where?"
