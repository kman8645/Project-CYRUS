"""Opens apps from the launcher's .desktop entries. It cannot run arbitrary commands."""
import difflib
import os
import re
from pathlib import Path

from cyrus import config, desktop, platform
from cyrus.plugins import load_plugin

PICTURES = re.compile(r"\b(photos?|pictures?|pics|images?|wallpapers?)\b", re.IGNORECASE)

# Spoken words that don't match an app's listed name. The desktop says which app each one means.
ALIASES = {
    "browser": "browser",
    "web browser": "browser",
    "terminal": "terminal",
    "editor": "editor",
    "files": "files",
    "file manager": "files",
}


def normalize(name):
    return " ".join(re.findall(r"[a-z0-9]+", name.lower()))


def installed():
    """Map of normalized app name to (desktop id, display name)."""
    data_home = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))
    data_dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    apps = {}
    for directory in [data_home, *data_dirs]:
        for path in sorted(Path(directory, "applications").glob("*.desktop")):
            try:
                entry = path.read_text(errors="ignore").split("[Desktop Entry]", 1)[1].split("\n[", 1)[0]
            except (OSError, IndexError):
                continue
            fields = dict(line.split("=", 1) for line in entry.splitlines() if "=" in line)
            if fields.get("NoDisplay") == "true" or fields.get("Hidden") == "true" or "Name" not in fields:
                continue
            apps.setdefault(normalize(fields["Name"]), (path.stem, fields["Name"]))
    return apps


def find(spoken, apps):
    wanted = normalize(spoken)
    if not wanted:
        return None
    if wanted in apps:
        return apps[wanted]
    # "spotify" for "Spotify Player", "claude" for "Claude Desktop"
    partial = [n for n in apps if f" {wanted} " in f" {n} "]
    if partial:
        return apps[min(partial, key=len)]
    # Speech recognition slips, and "you tube" for "YouTube".
    squashed = {n.replace(" ", ""): n for n in apps}
    close = difflib.get_close_matches(wanted.replace(" ", ""), squashed, n=1, cutoff=0.8)
    return apps[squashed[close[0]]] if close else None


def run(app="", workspace=""):
    command = None
    if normalize(app) in ALIASES:
        try:
            command = platform.backend().launcher(ALIASES[normalize(app)])
        except platform.Unsupported as e:
            return str(e)
        match = (command[-1], normalize(app))
    else:
        match = find(app, installed())
    if not match:
        if not app.strip():
            return "Open what?"
        # Not an app, so look it up instead.
        site = "images" if PICTURES.search(app) else "google"
        return load_plugin(config.PLUGIN_DIR / "search").run(query=app, site=site, workspace=workspace)
    desktop_id, name = match
    matches = load_plugin(config.PLUGIN_DIR / "close").run.__globals__["matches"]
    is_this_app = lambda c: c.lower() == desktop_id.lower() or matches(c, name)
    # uwsm-app gives the app its own unit, so it stays open if CYRUS restarts.
    desktop.open_app(command or ["gtk-launch", desktop_id], is_this_app, name=name, workspace=workspace)
    n = desktop.workspace_number(workspace)
    return f"Opening {name} on workspace {n}." if n else f"Opening {name}."
