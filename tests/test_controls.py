import json
import subprocess
import unittest
from unittest import mock

from cyrus import config, platform, plugins

loaded, errors = plugins.load_all(config.PLUGIN_DIR)


def route(text):
    """Which tool the rules pick, and with what arguments."""
    for plugin in loaded.values():
        for pattern in plugin.patterns:
            if m := pattern.fullmatch(text):
                return plugin.name, {k: v for k, v in m.groupdict().items() if v}


class ControlsTest(unittest.TestCase):
    def setUp(self):
        # These tests are about the Omarchy commands, whatever desktop they run on.
        patcher = mock.patch.object(platform, "_backend", platform.Hyprland())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_all_load(self):
        self.assertEqual(errors, [])

    def test_rules(self):
        cases = {
            "close spotify": ("close", {"app": "spotify"}),
            "volume up": ("volume", {"action": "up"}),
            "set the volume to 40%": ("volume", {"level": "40"}),
            "mute": ("volume", {"action": "mute"}),
            "pause the music": ("media", {"action": "pause"}),
            "next song": ("media", {"action": "next"}),
            "search youtube for lo-fi beats": ("search", {"site": "youtube", "query": "lo-fi beats"}),
            "look up pi 5 cases": ("search", {"query": "pi 5 cases"}),
            "brightness up": ("brightness", {"action": "up"}),
            "set the brightness to 60%": ("brightness", {"level": "60"}),
            "take a screenshot": ("screen", {"action": "screenshot"}),
            "lock the screen": ("screen", {"action": "lock"}),
            "put the laptop to sleep": ("screen", {"action": "sleep"}),
            "turn on night light": ("settings", {"state": "on", "setting": "night light"}),
            "turn bluetooth off": ("settings", {"state": "off", "setting": "bluetooth"}),
            "do not disturb on": ("settings", {"state": "on", "setting": "do not disturb"}),
            "performance mode": ("power", {"mode": "performance"}),
            "go to workspace three": ("workspace", {"number": "three"}),
            "pull up a video about black holes": ("video", {"query": "black holes"}),
            "find me a youtube video on soldering": ("video", {"query": "soldering"}),
            "can you show me pi 5 cooling mods on youtube": ("video", {"query": "pi 5 cooling mods"}),
            "play the video": ("media", {"action": "play"}),
            "move spotify to workspace 3": ("window", {"action": "move", "app": "spotify", "workspace": "3"}),
            "move this to workspace two": ("window", {"action": "move", "app": "this", "workspace": "two"}),
            "move to workspace 4": ("window", {"action": "move", "workspace": "4"}),
            "go to workspace 3": ("workspace", {"number": "3"}),
            "focus on discord": ("window", {"action": "focus", "app": "discord"}),
            "full screen": ("window", {"action": "full screen"}),
            "exit full screen": ("window", {"action": "full screen"}),
            "move this window left": ("window", {"action": "move", "direction": "left"}),
            "make this bigger": ("window", {"action": "bigger"}),
            "next workspace": ("window", {"action": "next"}),
            "what's open": ("window", {}),
        }
        for text, expected in cases.items():
            self.assertEqual(route(text), expected, text)

    def test_pronouns_are_left_for_claude(self):
        self.assertIsNone(route("close it"))
        self.assertIsNone(route("open that"))

    def test_finds_a_website_by_window_title(self):
        by_title = loaded["window"].run.__globals__["by_title"]
        windows = [{"title": "Soldering Crash Course - YouTube — Zen"}, {"title": "Inbox — Zen"}]
        for spoken in ["youtube", "the soldering video", "soldering youtube video", "the video"]:
            self.assertEqual(by_title(spoken, windows), windows[:1], spoken)
        self.assertEqual(by_title("spotify", windows), [])

    def test_workspace_for_means_four(self):
        self.assertEqual(route("move youtube to workspace for")[1]["workspace"], "for")
        self.assertEqual(route("move the soldering video into workspace 4")[1]["workspace"], "4")

    def test_open_a_video_still_goes_to_video(self):
        self.assertEqual(route("open a video about cats"), ("video", {"query": "cats"}))
        self.assertEqual(route("open some pictures of red pandas")[0], "apps")

    def test_close_tab_phrases(self):
        for text in ["close this tab", "close the tab", "close the pi 5 cases tab",
                     "close the google search", "close the tab about soldering"]:
            self.assertEqual(route(text)[0], "close", text)

    def test_tab_matching(self):
        tabs = loaded["close"].run.__globals__["tabs"]
        title = "pi 5 cases - Google Search — Zen Browser"
        self.assertTrue(tabs.title_matches(title, tabs.words_for("the pi 5 cases tab")))
        self.assertTrue(tabs.title_matches(title, tabs.words_for("google search")))
        self.assertFalse(tabs.title_matches(title, tabs.words_for("soldering tab")))
        self.assertFalse(tabs.title_matches("Inbox — Zen Browser", tabs.words_for("zen tab")))
        self.assertEqual(tabs.words_for("this tab"), [])

    def test_close_matches_app_class_only(self):
        matches = loaded["close"].run.__globals__["matches"]
        self.assertTrue(matches("zen", "browser"))
        self.assertTrue(matches("com.anthropic.Claude", "claude"))
        self.assertTrue(matches("chrome-youtube.com__-Default", "YouTube"))
        self.assertFalse(matches("zen", "spotify"))
        self.assertFalse(matches("com.anthropic.Claude", "com is"))

    def test_brightness_never_goes_black(self):
        with mock.patch("subprocess.run") as run:
            self.assertEqual(loaded["brightness"].run(level="0"), "Brightness 5%.")
        self.assertEqual(run.call_args.args[0][-1], "5%")

    def test_lock_and_sleep_run_the_right_commands(self):
        with mock.patch("subprocess.Popen") as popen:
            loaded["screen"].run(action="lock")
            self.assertEqual(popen.call_args.args[0], ("omarchy-system-lock",))
            loaded["screen"].run(action="sleep")
            self.assertEqual(popen.call_args.args[0][-2:], ("systemctl", "suspend"))

    def nightlight_run(self, statuses, state="on"):
        """Run the night light toggle where the toggle itself times out. Returns (reply, popen)."""
        replies = [mock.Mock(stdout=json.dumps({"enabled": s, "temperature": None})) for s in statuses]
        with mock.patch("subprocess.run", side_effect=replies), mock.patch("subprocess.Popen") as popen:
            popen.return_value.wait.side_effect = subprocess.TimeoutExpired("omarchy-toggle-nightlight", 30)
            return loaded["settings"].run(setting="night light", state=state), popen

    def test_nightlight_timeout_but_it_worked(self):
        reply, popen = self.nightlight_run([False, True])
        self.assertEqual(reply, "Night light on.")
        kwargs = popen.call_args.kwargs
        self.assertTrue(kwargs["start_new_session"])
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)

    def test_nightlight_timeout_and_it_failed(self):
        reply, _ = self.nightlight_run([False, False])
        self.assertEqual(reply, "Night light did not change.")

    def test_nightlight_already_in_state_is_left_alone(self):
        reply, popen = self.nightlight_run([True])
        self.assertEqual(reply, "Night light on.")
        popen.assert_not_called()

    def close_with(self, spoken):
        """Run close against fake windows while on workspace 3. Returns (reply, addresses closed)."""
        windows = [
            {"class": "zen", "address": "0xa1", "workspace": {"id": 3}},
            {"class": "zen", "address": "0xa2", "workspace": {"id": 3}},
            {"class": "zen", "address": "0xa3", "workspace": {"id": 4}},
            {"class": "foot", "address": "0xb1", "workspace": {"id": 3}},
            {"class": "discord", "address": "0xc1", "workspace": {"id": 2}},
        ]
        closed = []

        def fake(command, **kwargs):
            if command[1] == "dispatch":
                closed.extend(w["address"] for w in windows if w["address"] in command[2])
                return mock.Mock(stdout="ok")
            data = {"clients": windows, "activeworkspace": {"id": 3}, "activewindow": windows[3]}
            return mock.Mock(stdout=json.dumps(data[command[1]]))

        with mock.patch("subprocess.run", side_effect=fake):
            return loaded["close"].run(app=spoken), closed

    def test_close_only_on_this_workspace(self):
        for spoken in ["browser", "browser windows", "all browser windows", "browsers"]:
            self.assertEqual(self.close_with(spoken)[1], ["0xa1", "0xa2"], spoken)

    def test_close_everywhere_or_by_number(self):
        for spoken in ["browser everywhere", "the browser on all workspaces"]:
            self.assertEqual(self.close_with(spoken)[1], ["0xa1", "0xa2", "0xa3"], spoken)
        self.assertEqual(self.close_with("browser on workspace 4")[1], ["0xa3"])
        self.assertEqual(route("close the browser everywhere")[0], "close")

    def test_close_says_where_it_is_instead(self):
        reply, closed = self.close_with("discord")
        self.assertEqual(closed, [])
        self.assertIn("It's on workspace 2", reply)

    def test_close_the_window_never_closes_a_terminal(self):
        reply, closed = self.close_with("window")
        self.assertIn("terminals alone", reply)
        self.assertEqual(closed, [])

    def test_close_refuses_terminals(self):
        with mock.patch("subprocess.run") as run:
            self.assertIn("terminals alone", loaded["close"].run(app="terminal"))
        run.assert_not_called()

    def test_volume_uses_wpctl(self):
        with mock.patch("subprocess.run", return_value=mock.Mock(stdout="Volume: 0.50\n")) as run:
            self.assertEqual(loaded["volume"].run(action="up"), "Volume 50%.")
        self.assertEqual(run.call_args_list[0].args[0],
                         ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "10%+"])

    def test_volume_falls_back_to_pactl(self):
        calls = []

        def fake(command, **kwargs):
            calls.append(command)
            if command[0] == "wpctl":
                raise FileNotFoundError("wpctl")
            return mock.Mock(stdout="Volume: front-left: 26214 /  40% / -23.94 dB,   front-right: 26214 /  40%\n")

        with mock.patch("subprocess.run", side_effect=fake):
            self.assertEqual(loaded["volume"].run(level="40"), "Volume 40%.")
            self.assertEqual(loaded["volume"].run(action="mute"), "Muted.")
            self.assertEqual(loaded["volume"].run(action="down"), "Volume 40%.")
        pactl = [c for c in calls if c[0] == "pactl"]
        self.assertIn(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "40%"], pactl)
        self.assertIn(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1"], pactl)
        self.assertIn(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "30%"], pactl)  # 10 below the 40 it read

    def test_weather_location_comes_from_config_without_omarchy(self):
        weather = loaded["weather"].run.__globals__
        urls = []

        def fake_open(request, timeout):
            urls.append(request.full_url)
            return mock.MagicMock(**{"__enter__.return_value.read.return_value": b"+5C|Clear|->3km/h"})

        with mock.patch.object(platform, "_backend", platform.Backend()), \
                mock.patch.object(weather["config"], "weather_location", return_value="Leeds"), \
                mock.patch.dict(weather, {"place": ""}), \
                mock.patch("urllib.request.urlopen", side_effect=fake_open):
            self.assertIn("Leeds:", loaded["weather"].run())
        self.assertIn("/Leeds?", urls[0])

    def test_cosmic_says_what_it_cannot_do(self):
        with mock.patch.object(platform, "_backend", platform.Cosmic()):
            self.assertIn("COSMIC", loaded["window"].run(action="list"))
            self.assertIn("COSMIC", loaded["workspace"].run(number="3"))
            self.assertIn("COSMIC", loaded["close"].run(app="spotify"))
            self.assertIn("COSMIC", loaded["settings"].run(setting="night light", state="on"))

    def test_other_desktops_skip_omarchy_only_things(self):
        with mock.patch.object(platform, "_backend", platform.Cinnamon()), mock.patch("subprocess.Popen") as popen:
            self.assertIn("only work on Omarchy", loaded["omarchyplugin"].run())
        popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
