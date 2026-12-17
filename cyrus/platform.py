"""Everything that differs between desktops. One backend each for Omarchy (Hyprland), Cinnamon on X11,
GNOME on X11 or Wayland, and COSMIC. The rest of CYRUS asks backend() and never calls hyprctl,
wmctrl or omarchy-* itself.

Windows are plain dicts shaped like Hyprland's: address, class, title, workspace {"id"}, focusHistoryID
(0 is the most recently used). Workspaces count from 1.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

SINK = "@DEFAULT_AUDIO_SINK@"
PACTL_SINK = "@DEFAULT_SINK@"
WINDOW_ID = re.compile(r"0x[0-9a-f]+")
SWAP = {"left": "l", "right": "r", "up": "u", "down": "d"}


class Unsupported(OSError):
    """Something this desktop can't do. The message is plain enough to be spoken.
    It is an OSError so code that already copes with a missing command copes with this too."""


def run(*command, timeout=5):
    return subprocess.run(list(command), capture_output=True, text=True, timeout=timeout, check=True).stdout


def window_id(window):
    value = window.get("address", "")
    if not WINDOW_ID.fullmatch(value):
        raise ValueError("unexpected window address")
    return value


class Backend:
    """What every desktop can do. Window control is off until a subclass turns it on."""
    name = "unknown"
    label = "this desktop"
    omarchy = False
    limit = "I can't control windows on this desktop."
    launch_prefix = ()
    terminals = ()  # (program, flag before the command), tried after x-terminal-emulator
    night_schema = None  # gsettings schema with night-light-enabled
    dnd_setting = None  # (gsettings schema, key); the key is false while Do Not Disturb is on
    fingerprint_hint = "fprintd-enroll"

    # --- windows and workspaces
    def windows(self):
        raise Unsupported(self.limit)

    def active_window(self):
        raise Unsupported(self.limit)

    def active_workspace(self):
        raise Unsupported(self.limit)

    def focus(self, window):
        raise Unsupported(self.limit)

    def move(self, window, workspace):
        raise Unsupported(self.limit)

    def close(self, window):
        raise Unsupported(self.limit)

    def switch_workspace(self, number):
        raise Unsupported(self.limit)

    def switch_relative(self, step):
        raise Unsupported(self.limit)

    def window_action(self, action, value=None):
        """fullscreen, float, swap (value l/r/u/d) or resize (value in pixels) on the focused window."""
        raise Unsupported(self.limit)

    def send_ctrl(self, key):
        raise Unsupported(self.limit)

    # --- the same everywhere systemd runs
    def lock_command(self):
        return ("loginctl", "lock-session")

    def lock_state(self):
        """0 locked, 1 unlocked, anything else unknown."""
        try:
            hint = run("loginctl", "show-session", os.environ.get("XDG_SESSION_ID", "self"), "-p", "LockedHint", "--value")
        except (OSError, subprocess.SubprocessError):
            return 2
        return {"yes": 0, "no": 1}.get(hint.strip(), 2)

    def power_command(self, action):
        """action is shutdown, reboot or suspend."""
        return ("systemctl", {"shutdown": "poweroff", "reboot": "reboot", "suspend": "suspend"}[action])

    def bluetooth_power(self, state):
        run("bluetoothctl", "power", state, timeout=15)

    def notify(self, title, message, urgent=False):
        subprocess.run(["notify-send", *(["--urgency=critical"] if urgent else []), "--", title, message], timeout=10)

    def type_command(self, text):
        return ["wtype", "--", text]

    def screenshot_command(self):
        if shutil.which("gnome-screenshot"):
            return ("gnome-screenshot",)
        raise Unsupported(f"I need gnome-screenshot installed to take screenshots on {self.label}.")

    # --- settings through gsettings
    def nightlight_status(self):
        if not self.night_schema:
            raise Unsupported(f"I can't switch night light on {self.label}.")
        try:
            return run("gsettings", "get", self.night_schema, "night-light-enabled", timeout=15).strip() == "true"
        except (OSError, subprocess.SubprocessError):
            return None

    def nightlight_set(self, wanted):
        if not self.night_schema:
            raise Unsupported(f"I can't switch night light on {self.label}.")
        run("gsettings", "set", self.night_schema, "night-light-enabled", "true" if wanted else "false", timeout=15)

    def set_dnd(self, state):
        if not self.dnd_setting:
            raise Unsupported(f"I can't switch do not disturb on {self.label}.")
        run("gsettings", "set", *self.dnd_setting, "false" if state == "on" else "true", timeout=15)

    # --- apps
    def default_browser_entry(self):
        return subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True, text=True, timeout=5).stdout.strip()

    def editor_command(self, path):
        return ["xdg-open", str(path)]

    def terminal_command(self):
        """What goes before a command to run it in a new terminal window."""
        if shutil.which("xdg-terminal-exec"):
            return ["xdg-terminal-exec"]
        for program, flag in (("x-terminal-emulator", "-e"), *self.terminals, ("xterm", "-e")):
            if shutil.which(program):
                return [program, flag]
        raise Unsupported("I couldn't find a terminal to open.")

    def _default_app(self, mime):
        entry = subprocess.run(["xdg-mime", "query", "default", mime], capture_output=True, text=True, timeout=5).stdout.strip()
        if not entry:
            raise Unsupported(f"I couldn't find your default app for that on {self.label}.")
        return ["gtk-launch", entry.removesuffix(".desktop")]

    def launcher(self, kind):
        """The command that opens the default browser, terminal, editor or file manager."""
        if kind == "browser":
            entry = self.default_browser_entry()
            if not entry:
                raise Unsupported("I couldn't find your default browser.")
            return ["gtk-launch", entry.removesuffix(".desktop")]
        if kind == "terminal":
            return [self.terminal_command()[0]]
        return self._default_app({"editor": "text/plain", "files": "inode/directory"}[kind])

    def weather_location(self):
        return ""


class Hyprland(Backend):
    """Omarchy. The commands here are the ones CYRUS has always used."""
    name = "hyprland"
    label = "Hyprland"
    omarchy = True
    launch_prefix = ("uwsm-app", "--")
    fingerprint_hint = "omarchy-setup-security-fingerprint"

    def hyprctl(self, *args):
        return run("hyprctl", *args)

    def dispatch(self, expression):
        result = self.hyprctl("dispatch", expression).strip()
        if result.startswith("error"):
            raise RuntimeError(result[:200])

    def windows(self):
        return json.loads(self.hyprctl("clients", "-j"))

    def active_window(self):
        return json.loads(self.hyprctl("activewindow", "-j"))

    def active_workspace(self):
        return json.loads(self.hyprctl("activeworkspace", "-j"))["id"]

    def focus(self, window):
        self.dispatch(f'hl.dsp.focus({{ window = "address:{window_id(window)}" }})')

    def move(self, window, workspace):
        self.dispatch(f'hl.dsp.window.move({{ workspace = "{int(workspace)}", follow = false, window = "address:{window_id(window)}" }})')

    def close(self, window):
        self.dispatch(f'hl.dsp.window.close({{ window = "address:{window_id(window)}" }})')

    def switch_workspace(self, number):
        subprocess.run(["hyprctl", "dispatch", f"o.workspaces.focus({int(number)})"], capture_output=True, timeout=5, check=True)

    def switch_relative(self, step):
        self.dispatch(f'hl.dsp.focus({{ workspace = "m{"+" if step > 0 else "-"}1" }})')

    def window_action(self, action, value=None):
        if action == "fullscreen":
            self.dispatch('hl.dsp.window.fullscreen({ mode = "fullscreen" })')
        elif action == "float":
            self.dispatch('hl.dsp.window.float({ action = "toggle" })')
        elif action == "swap":
            self.dispatch(f'hl.dsp.window.swap({{ direction = "{SWAP[value]}" }})')
        elif action == "resize":
            self.dispatch(f"hl.dsp.window.resize({{ x = {int(value)}, y = 0, relative = true }})")
        else:
            raise Unsupported("I can't do that to a window.")

    def send_ctrl(self, key):
        subprocess.run(["wtype", "-M", "ctrl", "-k", key, "-m", "ctrl"], timeout=5, check=True)

    def lock_command(self):
        return ("omarchy-system-lock",)

    def lock_state(self):
        return subprocess.run(["omarchy-hyprland-session-locked"], capture_output=True, timeout=10).returncode

    def power_command(self, action):
        if action == "suspend":
            return ("systemctl", "suspend")
        return ("/usr/bin/omarchy-system", action)

    def bluetooth_power(self, state):
        run("omarchy-bluetooth-power", state, timeout=15)

    def screenshot_command(self):
        return ("uwsm-app", "--", "omarchy-capture-screenshot", "fullscreen", "save")

    def nightlight_status(self):
        try:
            return json.loads(run("omarchy-toggle-nightlight", "--status", timeout=15))["enabled"]
        except (subprocess.SubprocessError, OSError, ValueError, KeyError):
            return None

    def nightlight_set(self, wanted):
        # It only toggles. When hyprsunset isn't running yet, the first run starts it and can take a while.
        # Run it detached with no pipes, and don't treat a slow finish as a failure: the
        # caller checks the real state afterwards.
        process = subprocess.Popen(
            ["omarchy-toggle-nightlight"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True,
        )
        try:
            process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass

    def set_dnd(self, state):
        run("omarchy-shell", "notifications", "setDnd", state, timeout=15)
        run("omarchy-shell", "-q", "omarchy.indicators", "refresh", timeout=15)

    def default_browser_entry(self):
        return subprocess.run(["omarchy-cmd-default-browser"], capture_output=True, text=True, timeout=5).stdout.strip()

    def editor_command(self, path):
        return ["omarchy-launch-editor", str(path)]

    def terminal_command(self):
        return ["uwsm-app", "--", "xdg-terminal-exec"]

    def launcher(self, kind):
        entry = {"browser": "omarchy-browser", "terminal": "omarchy-terminal", "editor": "omarchy-launch-editor",
                 "files": "org.gnome.Nautilus"}[kind]
        return ["gtk-launch", entry]

    def weather_location(self):
        try:
            return subprocess.run(["omarchy-weather-location"], capture_output=True, text=True, timeout=10).stdout.strip()
        except OSError:
            return ""


class X11(Backend):
    """Window control through wmctrl and xdotool. Only works on an X11 session."""
    name = "x11"
    label = "X11"

    def _active_id(self):
        try:
            return f"0x{int(run('xdotool', 'getactivewindow')):08x}"
        except (OSError, subprocess.SubprocessError, ValueError):
            return None

    def windows(self):
        active = self._active_id()
        found = []
        for line in run("wmctrl", "-lx").splitlines():
            parts = line.split(None, 4)
            if len(parts) < 4:
                continue
            address, desktop, window_class = parts[:3]
            found.append({
                "address": address,
                # wmctrl shows instance.Class, and Hyprland's class is the second half.
                "class": window_class.partition(".")[2] or window_class,
                "title": parts[4] if len(parts) > 4 else "",
                "workspace": {"id": int(desktop) + 1},  # sticky windows (-1) become 0 and are ignored
                "focusHistoryID": 0 if address == active else 1,
            })
        return found

    def active_window(self):
        return next((w for w in self.windows() if w["focusHistoryID"] == 0), {})

    def active_workspace(self):
        return int(run("xdotool", "get_desktop")) + 1

    def focus(self, window):
        run("wmctrl", "-i", "-a", window_id(window))

    def move(self, window, workspace):
        run("wmctrl", "-i", "-r", window_id(window), "-t", str(int(workspace) - 1))

    def close(self, window):
        run("wmctrl", "-i", "-c", window_id(window))

    def switch_workspace(self, number):
        run("wmctrl", "-s", str(int(number) - 1))

    def switch_relative(self, step):
        total = len(run("wmctrl", "-d").splitlines())
        self.switch_workspace((self.active_workspace() - 1 + step) % total + 1)

    def window_action(self, action, value=None):
        if action == "fullscreen":
            run("wmctrl", "-r", ":ACTIVE:", "-b", "toggle,fullscreen")
        else:
            raise Unsupported(f"I can only make windows full screen on {self.label}, not {action} them.")

    def send_ctrl(self, key):
        run("xdotool", "key", f"ctrl+{key}")

    def type_command(self, text):
        return ["xdotool", "type", "--", text]


class Cinnamon(X11):
    name = "cinnamon"
    label = "Cinnamon"
    night_schema = "org.cinnamon.settings-daemon.plugins.color"
    dnd_setting = ("org.cinnamon.desktop.notifications", "display-notifications")
    terminals = (("gnome-terminal", "--"),)


class GnomeX11(X11):
    name = "gnome-x11"
    label = "GNOME"
    night_schema = "org.gnome.settings-daemon.plugins.color"
    dnd_setting = ("org.gnome.desktop.notifications", "show-banners")
    terminals = (("gnome-terminal", "--"),)


class GnomeWayland(Backend):
    name = "gnome-wayland"
    label = "GNOME"
    limit = "GNOME on Wayland won't let me control other windows. Log in with the GNOME on Xorg session if you want that."
    night_schema = GnomeX11.night_schema
    dnd_setting = GnomeX11.dnd_setting
    terminals = GnomeX11.terminals


class Cosmic(Backend):
    name = "cosmic"
    label = "COSMIC"
    limit = "COSMIC doesn't let me list, move, focus or close windows or switch workspaces yet. I can still open apps."
    terminals = (("cosmic-term", "-e"),)

    def screenshot_command(self):
        if shutil.which("cosmic-screenshot"):
            return ("cosmic-screenshot", "--interactive=false", "--save-dir", str(Path.home() / "Pictures"))
        return super().screenshot_command()


def detect(env=None, have=shutil.which):
    """Pick the backend from the session's environment, and from hyprctl when that says nothing."""
    env = os.environ if env is None else env
    desktops = {d for d in re.split(r"[:;]", env.get("XDG_CURRENT_DESKTOP", "").lower()) if d}
    session = env.get("XDG_SESSION_TYPE", "").lower()
    wayland = session == "wayland" or (not session and bool(env.get("WAYLAND_DISPLAY")))
    if "hyprland" in desktops:
        return Hyprland()
    if "cosmic" in desktops:
        return Cosmic()
    if desktops & {"x-cinnamon", "cinnamon"}:
        return Cinnamon()
    if "gnome" in desktops:
        return GnomeWayland() if wayland else GnomeX11()
    if have("hyprctl"):
        return Hyprland()
    return X11() if not wayland and have("wmctrl") else Backend()


_backend = None


def backend():
    global _backend
    if _backend is None:
        _backend = detect()
    return _backend


def is_omarchy():
    return backend().omarchy


# --- Sound works the same on every desktop: wpctl (PipeWire), or pactl when there is no wpctl.
def _audio(wpctl_args, pactl_args):
    try:
        return run("wpctl", *wpctl_args)
    except (OSError, subprocess.CalledProcessError):
        return run("pactl", *pactl_args)


def volume():
    """The default speaker's volume, as a percent."""
    try:
        return round(float(run("wpctl", "get-volume", SINK).split()[1]) * 100)
    except (OSError, subprocess.CalledProcessError, IndexError, ValueError):
        return int(re.search(r"(\d+)%", run("pactl", "get-sink-volume", PACTL_SINK))[1])


def set_volume(percent):
    _audio(("set-volume", SINK, f"{percent}%"), ("set-sink-volume", PACTL_SINK, f"{percent}%"))


def change_volume(step):
    """Up or down by step percent, never above 100."""
    try:
        run("wpctl", "set-volume", "-l", "1.0", SINK, f"{abs(step)}%{'+' if step > 0 else '-'}")
    except (OSError, subprocess.CalledProcessError):
        set_volume(max(0, min(100, volume() + step)))


def set_mute(muted):
    flag = "1" if muted else "0"
    _audio(("set-mute", SINK, flag), ("set-sink-mute", PACTL_SINK, flag))
