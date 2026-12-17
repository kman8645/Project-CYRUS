import subprocess

from cyrus import platform


def start(*command):
    subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def run(action=""):
    action = action.lower().replace(" ", "")
    desk = platform.backend()
    try:
        if action == "screenshot":
            start(*desk.screenshot_command())
            return "Screenshot taken."
        if action == "lock":
            start(*desk.lock_command())
            return "Locking."
        if action in ("sleep", "suspend"):
            # A short delay so CYRUS can finish talking first.
            start("systemd-run", "--user", "--quiet", "--on-active=4", *desk.power_command("suspend"))
            return "Going to sleep."
    except platform.Unsupported as e:
        return str(e)
    return "Screenshot, lock, or sleep."
