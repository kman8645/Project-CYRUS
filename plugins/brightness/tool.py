import subprocess


def set_brightness(value):
    subprocess.run(["omarchy-brightness-display", value], capture_output=True, timeout=10, check=True)


def run(action=None, level=None):
    if level:
        # Never fully dark: you couldn't see to undo it.
        percent = max(5, min(100, int(str(level).rstrip("%"))))
        set_brightness(f"{percent}%")
        return f"Brightness {percent}%."
    if action == "up":
        set_brightness("+10%")
        return "Brighter."
    if action == "down":
        set_brightness("10%-")
        return "Dimmer."
    return "Up, down, or a number."
