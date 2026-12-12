import subprocess

SINK = "@DEFAULT_AUDIO_SINK@"


def wpctl(*args):
    return subprocess.run(["wpctl", *args], capture_output=True, text=True, timeout=5, check=True).stdout


def run(action=None, level=None):
    if level:
        percent = max(0, min(100, int(str(level).rstrip("%"))))
        wpctl("set-volume", SINK, f"{percent}%")
    elif action in ("up", "down"):
        wpctl("set-volume", "-l", "1.0", SINK, "10%" + ("+" if action == "up" else "-"))
    elif action == "mute":
        wpctl("set-mute", SINK, "1")
        return "Muted."
    elif action != "unmute":
        return "Up, down, mute, or a number."
    wpctl("set-mute", SINK, "0")
    current = round(float(wpctl("get-volume", SINK).split()[1]) * 100)
    return f"Volume {current}%."
