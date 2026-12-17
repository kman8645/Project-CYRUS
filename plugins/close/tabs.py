"""Finds a browser tab by its title and closes it, by pressing the browser's own shortcuts."""
import re
import time

from cyrus import platform

BROWSERS = ("zen", "chromium", "firefox", "brave-browser", "google-chrome")
FILLER = {"the", "my", "a", "an", "tab", "page", "about", "on", "of", "with", "for", "that",
          "search", "searching", "google", "googled", "window"}
MAX_TABS = 40


def words_for(spoken):
    """The words a tab's title must contain. Empty means "this tab"."""
    found = re.findall(r"[a-z0-9]+", spoken.lower())
    words = [w for w in found if w not in FILLER and w != "this"]
    if not words and {"google", "search", "googled"} & set(found):
        return ["google", "search"]
    return words


def title_matches(title, words):
    # Drop the browser's own name from the end.
    page = re.sub(r"\s+[—-]\s+[^—-]*(?:Zen|Firefox|Chromium|Brave|Chrome)[^—-]*$", "", title).lower()
    return all(re.search(rf"\b{re.escape(w)}", page) for w in words)


def active():
    return platform.backend().active_window()


def focus(address):
    platform.backend().focus({"address": address})  # refuses anything that isn't a plain window id
    time.sleep(0.25)


def press(address, key):
    """Ctrl+key, but only if the browser still has focus, so it can't land anywhere else."""
    if active().get("address") != address:
        raise RuntimeError("focus moved")
    platform.backend().send_ctrl(key)
    time.sleep(0.25)


def browser_windows():
    windows = [w for w in platform.backend().windows() if w.get("class", "").lower() in BROWSERS]
    return sorted(windows, key=lambda w: w.get("focusHistoryID", 0))


def close(spoken):
    """Close one matching tab. Returns its title, or None if no tab matched."""
    words = words_for(spoken)
    windows = browser_windows()
    if not words:
        # "This tab" means one you can see: stay on the current workspace.
        here = platform.backend().active_workspace()
        windows = [w for w in windows if w.get("workspace", {}).get("id") == here]
    if not windows:
        return None
    home = active().get("address", "")
    try:
        # A tab that's already showing, in any browser window.
        for window in windows:
            if not words or title_matches(window.get("title", ""), words):
                focus(window["address"])
                press(window["address"], "w")
                return window.get("title", "tab")
        # Otherwise step through the other tabs, ending where we started.
        for window in windows:
            focus(window["address"])
            start = active().get("title", "")
            for _ in range(MAX_TABS):
                press(window["address"], "Next")  # Ctrl+PageDown
                title = active().get("title", "")
                if title_matches(title, words):
                    press(window["address"], "w")
                    return title
                if title == start:
                    break
        return None
    finally:
        if home and home in [w["address"] for w in platform.backend().windows()]:
            focus(home)
