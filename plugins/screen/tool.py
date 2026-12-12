import subprocess


def start(*command):
    subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def run(action=""):
    action = action.lower().replace(" ", "")
    if action == "screenshot":
        start("uwsm-app", "--", "omarchy-capture-screenshot", "fullscreen", "save")
        return "Screenshot taken."
    if action == "lock":
        start("omarchy-system-lock")
        return "Locking."
    if action in ("sleep", "suspend"):
        # A short delay so CYRUS can finish talking first.
        start("systemd-run", "--user", "--quiet", "--on-active=4", "systemctl", "suspend")
        return "Going to sleep."
    return "Screenshot, lock, or sleep."
