import json
import os
import subprocess
import unittest
from unittest import mock

from cyrus import platform

WMCTRL = (
    "0x04000003  0 Navigator.firefox   host Pi 5 cases - Mozilla Firefox\n"
    "0x04200003 -1 desktop_window.Nemo-desktop host Desktop\n"
    "0x05000001  2 gnome-terminal-server.Gnome-terminal host Terminal\n"
)
WINDOW = {"address": "0x04000003", "class": "firefox", "workspace": {"id": 1}}


def commands(outputs=None):
    """Patch subprocess.run. Returns the list of commands it was given. outputs maps a command line to its stdout."""
    seen = []

    def fake(command, **kwargs):
        seen.append(command)
        return mock.Mock(stdout=(outputs or {}).get(" ".join(command), ""), returncode=0)

    return seen, mock.patch("subprocess.run", side_effect=fake)


class DetectTest(unittest.TestCase):
    def detect(self, have=lambda name: None, **env):
        return type(platform.detect(env, have=have))

    def test_picks_the_desktop_from_the_session(self):
        cases = [
            ({"XDG_CURRENT_DESKTOP": "Hyprland", "XDG_SESSION_TYPE": "wayland"}, platform.Hyprland),
            ({"XDG_CURRENT_DESKTOP": "X-Cinnamon", "XDG_SESSION_TYPE": "x11"}, platform.Cinnamon),
            ({"XDG_CURRENT_DESKTOP": "COSMIC", "XDG_SESSION_TYPE": "wayland"}, platform.Cosmic),
            ({"XDG_CURRENT_DESKTOP": "pop:GNOME", "XDG_SESSION_TYPE": "x11"}, platform.GnomeX11),
            ({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "XDG_SESSION_TYPE": "wayland"}, platform.GnomeWayland),
            ({"XDG_CURRENT_DESKTOP": "GNOME", "WAYLAND_DISPLAY": "wayland-0"}, platform.GnomeWayland),
        ]
        for env, expected in cases:
            self.assertIs(self.detect(**env), expected, env)

    def test_hyprctl_decides_when_the_desktop_is_not_named(self):
        have = lambda name: "/usr/bin/hyprctl" if name == "hyprctl" else None
        self.assertIs(self.detect(have), platform.Hyprland)
        # ...but a named desktop wins over a stray hyprctl
        self.assertIs(self.detect(lambda name: "/usr/bin/" + name, XDG_CURRENT_DESKTOP="X-Cinnamon"), platform.Cinnamon)

    def test_unknown_desktops_get_x11_tools_or_a_limited_backend(self):
        have = lambda name: "/usr/bin/wmctrl" if name == "wmctrl" else None
        self.assertIs(self.detect(have, XDG_SESSION_TYPE="x11"), platform.X11)
        self.assertIs(self.detect(XDG_SESSION_TYPE="x11"), platform.Backend)
        self.assertIs(self.detect(have, XDG_SESSION_TYPE="wayland"), platform.Backend)

    def test_only_hyprland_is_omarchy(self):
        self.assertTrue(platform.Hyprland().omarchy)
        for backend in (platform.Cinnamon(), platform.GnomeX11(), platform.GnomeWayland(), platform.Cosmic()):
            self.assertFalse(backend.omarchy, backend.name)

    def test_the_backend_is_chosen_once(self):
        with mock.patch.object(platform, "_backend", None), mock.patch.object(platform, "detect") as detect:
            detect.return_value = platform.Cosmic()
            self.assertIs(platform.backend(), platform.backend())
        detect.assert_called_once()


class HyprlandTest(unittest.TestCase):
    desk = platform.Hyprland()

    def test_queries(self):
        window = json.dumps({"address": "0xa1", "workspace": {"id": 12}})
        seen, patch = commands({"hyprctl clients -j": "[]", "hyprctl activewindow -j": window,
                                "hyprctl activeworkspace -j": json.dumps({"id": 12})})
        with patch:
            self.assertEqual(self.desk.windows(), [])
            self.assertEqual(self.desk.active_window()["address"], "0xa1")
            self.assertEqual(self.desk.active_workspace(), 12)
        self.assertEqual(seen, [["hyprctl", "clients", "-j"], ["hyprctl", "activewindow", "-j"],
                                ["hyprctl", "activeworkspace", "-j"]])

    def test_window_commands(self):
        seen, patch = commands()
        window = {"address": "0xa1"}
        with patch:
            self.desk.focus(window)
            self.desk.move(window, 13)
            self.desk.close(window)
            self.desk.switch_relative(1)
            self.desk.switch_relative(-1)
            self.desk.window_action("fullscreen")
            self.desk.window_action("swap", "left")
            self.desk.window_action("resize", -150)
            self.desk.switch_workspace(4)
        self.assertEqual([c[:2] for c in seen[:-1]], [["hyprctl", "dispatch"]] * 8)
        self.assertEqual([c[2] for c in seen[:-1]], [
            'hl.dsp.focus({ window = "address:0xa1" })',
            'hl.dsp.window.move({ workspace = "13", follow = false, window = "address:0xa1" })',
            'hl.dsp.window.close({ window = "address:0xa1" })',
            'hl.dsp.focus({ workspace = "m+1" })',
            'hl.dsp.focus({ workspace = "m-1" })',
            'hl.dsp.window.fullscreen({ mode = "fullscreen" })',
            'hl.dsp.window.swap({ direction = "l" })',
            "hl.dsp.window.resize({ x = -150, y = 0, relative = true })",
        ])
        self.assertEqual(seen[-1], ["hyprctl", "dispatch", "o.workspaces.focus(4)"])

    def test_bad_addresses_and_errors_are_refused(self):
        seen, patch = commands()
        with patch:
            for address in ('0x1" }) evil', "", "address:0x1"):
                with self.assertRaises(ValueError):
                    self.desk.close({"address": address})
        self.assertEqual(seen, [])
        _, patch = commands({'hyprctl dispatch hl.dsp.focus({ window = "address:0xa1" })': "error: no such window"})
        with patch, self.assertRaises(RuntimeError):
            self.desk.focus({"address": "0xa1"})

    def test_omarchy_commands(self):
        self.assertEqual(self.desk.lock_command(), ("omarchy-system-lock",))
        self.assertEqual(self.desk.power_command("shutdown"), ("/usr/bin/omarchy-system", "shutdown"))
        self.assertEqual(self.desk.power_command("reboot"), ("/usr/bin/omarchy-system", "reboot"))
        self.assertEqual(self.desk.power_command("suspend"), ("systemctl", "suspend"))
        self.assertEqual(self.desk.screenshot_command()[-3:], ("omarchy-capture-screenshot", "fullscreen", "save"))
        self.assertEqual(self.desk.launch_prefix, ("uwsm-app", "--"))
        self.assertEqual(self.desk.terminal_command(), ["uwsm-app", "--", "xdg-terminal-exec"])
        self.assertEqual(self.desk.editor_command("/tmp/x"), ["omarchy-launch-editor", "/tmp/x"])
        self.assertEqual(self.desk.launcher("browser"), ["gtk-launch", "omarchy-browser"])
        self.assertEqual(self.desk.launcher("files"), ["gtk-launch", "org.gnome.Nautilus"])
        self.assertEqual(self.desk.type_command("hi"), ["wtype", "--", "hi"])

    def test_settings_commands(self):
        seen, patch = commands({"omarchy-toggle-nightlight --status": json.dumps({"enabled": True})})
        with patch, mock.patch("subprocess.Popen") as popen:
            self.assertIs(self.desk.nightlight_status(), True)
            self.desk.bluetooth_power("off")
            self.desk.set_dnd("on")
            self.desk.send_ctrl("w")
            self.desk.nightlight_set(True)
        self.assertEqual(seen, [
            ["omarchy-toggle-nightlight", "--status"],
            ["omarchy-bluetooth-power", "off"],
            ["omarchy-shell", "notifications", "setDnd", "on"],
            ["omarchy-shell", "-q", "omarchy.indicators", "refresh"],
            ["wtype", "-M", "ctrl", "-k", "w", "-m", "ctrl"],
        ])
        self.assertEqual(popen.call_args.args[0], ["omarchy-toggle-nightlight"])
        with mock.patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertIsNone(self.desk.nightlight_status())
            self.assertEqual(self.desk.weather_location(), "")

    def test_default_browser_and_weather(self):
        _, patch = commands({"omarchy-cmd-default-browser": "zen.desktop\n", "omarchy-weather-location": "Leeds\n"})
        with patch:
            self.assertEqual(self.desk.default_browser_entry(), "zen.desktop")
            self.assertEqual(self.desk.weather_location(), "Leeds")

    def test_lock_state_is_the_exit_code(self):
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=1)):
            self.assertEqual(self.desk.lock_state(), 1)


class X11Test(unittest.TestCase):
    desk = platform.Cinnamon()

    def test_lists_windows_like_hyprland_does(self):
        _, patch = commands({"wmctrl -lx": WMCTRL, "xdotool getactivewindow": "67108867\n"})
        with patch:
            windows = self.desk.windows()
            active = self.desk.active_window()
        self.assertEqual(windows[0], {"address": "0x04000003", "class": "firefox", "title": "Pi 5 cases - Mozilla Firefox",
                                      "workspace": {"id": 1}, "focusHistoryID": 0})
        self.assertEqual(windows[1]["workspace"]["id"], 0)  # sticky: on every workspace
        self.assertEqual((windows[2]["class"], windows[2]["workspace"]["id"], windows[2]["focusHistoryID"]), ("Gnome-terminal", 3, 1))
        self.assertEqual(active["address"], "0x04000003")

    def test_no_active_window(self):
        with mock.patch("subprocess.run", side_effect=lambda c, **k: (_ for _ in ()).throw(subprocess.CalledProcessError(1, c))
                        if c[0] == "xdotool" else mock.Mock(stdout=WMCTRL)):
            self.assertEqual(self.desk.active_window(), {})

    def test_window_commands(self):
        seen, patch = commands({"xdotool get_desktop": "2\n"})
        with patch:
            self.assertEqual(self.desk.active_workspace(), 3)
            self.desk.focus(WINDOW)
            self.desk.move(WINDOW, 4)
            self.desk.close(WINDOW)
            self.desk.switch_workspace(3)
            self.desk.send_ctrl("Next")
            self.desk.window_action("fullscreen")
        self.assertEqual(seen, [
            ["xdotool", "get_desktop"],
            ["wmctrl", "-i", "-a", "0x04000003"],
            ["wmctrl", "-i", "-r", "0x04000003", "-t", "3"],
            ["wmctrl", "-i", "-c", "0x04000003"],
            ["wmctrl", "-s", "2"],
            ["xdotool", "key", "ctrl+Next"],
            ["wmctrl", "-r", ":ACTIVE:", "-b", "toggle,fullscreen"],
        ])

    def test_next_workspace_wraps_around(self):
        seen, patch = commands({"wmctrl -d": "0 * x\n1 - x\n2 - x\n", "xdotool get_desktop": "2\n"})
        with patch:
            self.desk.switch_relative(1)
            self.desk.switch_relative(-1)
        self.assertEqual([c for c in seen if c[:2] == ["wmctrl", "-s"]], [["wmctrl", "-s", "0"], ["wmctrl", "-s", "1"]])

    def test_what_it_cannot_do_is_said_plainly(self):
        with self.assertRaisesRegex(platform.Unsupported, "full screen"):
            self.desk.window_action("float")
        with self.assertRaises(ValueError):
            self.desk.close({"address": "firefox"})

    def test_typing_and_apps(self):
        self.assertEqual(self.desk.type_command("hi"), ["xdotool", "type", "--", "hi"])
        self.assertEqual(self.desk.launch_prefix, ())
        self.assertEqual(self.desk.editor_command("/tmp/x"), ["xdg-open", "/tmp/x"])
        _, patch = commands({"xdg-settings get default-web-browser": "firefox.desktop\n",
                             "xdg-mime query default text/plain": "org.gnome.gedit.desktop\n",
                             "xdg-mime query default inode/directory": "nemo.desktop\n"})
        with patch:
            self.assertEqual(self.desk.launcher("browser"), ["gtk-launch", "firefox"])
            self.assertEqual(self.desk.launcher("editor"), ["gtk-launch", "org.gnome.gedit"])
            self.assertEqual(self.desk.launcher("files"), ["gtk-launch", "nemo"])
        _, patch = commands()
        with patch, self.assertRaises(platform.Unsupported):
            self.desk.launcher("browser")


class SharedCommandsTest(unittest.TestCase):
    """What Mint, Pop and anything else with systemd get."""
    backends = (platform.Cinnamon(), platform.GnomeX11(), platform.GnomeWayland(), platform.Cosmic())

    def test_power_lock_and_bluetooth(self):
        for desk in self.backends:
            seen, patch = commands()
            with patch:
                desk.bluetooth_power("on")
            self.assertEqual(seen, [["bluetoothctl", "power", "on"]], desk.name)
            self.assertEqual(desk.lock_command(), ("loginctl", "lock-session"), desk.name)
            self.assertEqual(desk.power_command("shutdown"), ("systemctl", "poweroff"), desk.name)
            self.assertEqual(desk.power_command("reboot"), ("systemctl", "reboot"), desk.name)
            self.assertEqual(desk.power_command("suspend"), ("systemctl", "suspend"), desk.name)

    def test_notifications(self):
        seen, patch = commands()
        with patch:
            platform.Cinnamon().notify("CYRUS", "hello")
            platform.Cinnamon().notify("CYRUS", "oops", urgent=True)
        self.assertEqual(seen, [["notify-send", "--", "CYRUS", "hello"],
                                ["notify-send", "--urgency=critical", "--", "CYRUS", "oops"]])

    def test_lock_state_comes_from_logind(self):
        desk = platform.Cinnamon()
        for hint, expected in (("yes\n", 0), ("no\n", 1), ("\n", 2)):
            seen, patch = commands({"loginctl show-session 7 -p LockedHint --value": hint})
            with patch, mock.patch.dict(os.environ, {"XDG_SESSION_ID": "7"}):
                self.assertEqual(desk.lock_state(), expected)
            self.assertEqual(seen, [["loginctl", "show-session", "7", "-p", "LockedHint", "--value"]])
        with mock.patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(desk.lock_state(), 2)

    def test_night_light_and_do_not_disturb_through_gsettings(self):
        for desk, schema, dnd in (
            (platform.Cinnamon(), "org.cinnamon.settings-daemon.plugins.color",
             ["org.cinnamon.desktop.notifications", "display-notifications"]),
            (platform.GnomeX11(), "org.gnome.settings-daemon.plugins.color", ["org.gnome.desktop.notifications", "show-banners"]),
            (platform.GnomeWayland(), "org.gnome.settings-daemon.plugins.color", ["org.gnome.desktop.notifications", "show-banners"]),
        ):
            seen, patch = commands({f"gsettings get {schema} night-light-enabled": "true\n"})
            with patch:
                self.assertIs(desk.nightlight_status(), True)
                desk.nightlight_set(False)
                desk.set_dnd("on")
                desk.set_dnd("off")
            self.assertEqual(seen, [
                ["gsettings", "get", schema, "night-light-enabled"],
                ["gsettings", "set", schema, "night-light-enabled", "false"],
                ["gsettings", "set", *dnd, "false"],
                ["gsettings", "set", *dnd, "true"],
            ], desk.name)

    def test_terminal_is_x_terminal_emulator_then_the_desktop_default(self):
        def with_tools(*names):
            return mock.patch("shutil.which", side_effect=lambda n: f"/usr/bin/{n}" if n in names else None)

        with with_tools("x-terminal-emulator", "gnome-terminal"):
            self.assertEqual(platform.Cinnamon().terminal_command(), ["x-terminal-emulator", "-e"])
        with with_tools("gnome-terminal"):
            self.assertEqual(platform.GnomeX11().terminal_command(), ["gnome-terminal", "--"])
        with with_tools("cosmic-term"):
            self.assertEqual(platform.Cosmic().terminal_command(), ["cosmic-term", "-e"])
        with with_tools("xdg-terminal-exec", "x-terminal-emulator"):
            self.assertEqual(platform.Cinnamon().terminal_command(), ["xdg-terminal-exec"])
        with with_tools(), self.assertRaises(platform.Unsupported):
            platform.Cinnamon().terminal_command()

    def test_screenshots(self):
        with mock.patch("shutil.which", side_effect=lambda n: f"/usr/bin/{n}"):
            self.assertEqual(platform.Cinnamon().screenshot_command(), ("gnome-screenshot",))
            self.assertEqual(platform.Cosmic().screenshot_command()[:2], ("cosmic-screenshot", "--interactive=false"))
        with mock.patch("shutil.which", return_value=None), self.assertRaisesRegex(platform.Unsupported, "gnome-screenshot"):
            platform.Cinnamon().screenshot_command()


class LimitedDesktopsTest(unittest.TestCase):
    def test_cosmic_and_gnome_wayland_say_why_not(self):
        for desk, words in ((platform.Cosmic(), "COSMIC"), (platform.GnomeWayland(), "Xorg")):
            for call in (desk.windows, desk.active_window, desk.active_workspace,
                         lambda: desk.focus(WINDOW), lambda: desk.move(WINDOW, 2), lambda: desk.close(WINDOW),
                         lambda: desk.switch_workspace(2), lambda: desk.switch_relative(1),
                         lambda: desk.window_action("fullscreen"), lambda: desk.send_ctrl("w")):
                with self.assertRaisesRegex(platform.Unsupported, words):
                    call()

    def test_cosmic_has_no_night_light_or_do_not_disturb(self):
        desk = platform.Cosmic()
        for call in (desk.nightlight_status, lambda: desk.nightlight_set(True), lambda: desk.set_dnd("on")):
            with self.assertRaisesRegex(platform.Unsupported, "COSMIC"):
                call()

    def test_unsupported_counts_as_a_missing_command_for_old_code(self):
        self.assertTrue(issubclass(platform.Unsupported, OSError))


if __name__ == "__main__":
    unittest.main()
