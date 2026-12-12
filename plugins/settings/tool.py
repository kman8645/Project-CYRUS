import json
import subprocess


def output(*command):
    return subprocess.run(command, capture_output=True, text=True, timeout=15, check=True).stdout


def nightlight_enabled():
    try:
        return json.loads(output("omarchy-toggle-nightlight", "--status"))["enabled"]
    except (subprocess.SubprocessError, OSError, ValueError, KeyError):
        return None


def toggle_nightlight():
    # When hyprsunset isn't running yet, the first run starts it and can take a while.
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


def run(setting="", state=""):
    name = setting.lower().replace(" ", "").replace("_", "")
    state = state.lower()
    if state not in ("on", "off"):
        return "On or off?"
    if name == "nightlight":
        wanted = state == "on"
        if nightlight_enabled() != wanted:
            toggle_nightlight()
            if nightlight_enabled() != wanted:
                return "Night light did not change."
        return f"Night light {state}."
    if name == "donotdisturb":
        output("omarchy-shell", "notifications", "setDnd", state)
        output("omarchy-shell", "-q", "omarchy.indicators", "refresh")
        return f"Do not disturb {state}."
    if name == "bluetooth":
        output("omarchy-bluetooth-power", state)
        return f"Bluetooth {state}."
    return "I can switch night light, do not disturb, or bluetooth."
