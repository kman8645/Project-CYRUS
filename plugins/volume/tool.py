from cyrus import platform


def run(action=None, level=None):
    if level:
        platform.set_volume(max(0, min(100, int(str(level).rstrip("%")))))
    elif action in ("up", "down"):
        platform.change_volume(10 if action == "up" else -10)
    elif action == "mute":
        platform.set_mute(True)
        return "Muted."
    elif action != "unmute":
        return "Up, down, mute, or a number."
    platform.set_mute(False)
    return f"Volume {platform.volume()}%."
