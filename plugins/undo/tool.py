import subprocess

from cyrus import selfedit


def run():
    try:
        what = selfedit.undo()
    except (OSError, subprocess.SubprocessError):
        return "I couldn't undo it cleanly. Nothing changed."
    if not what:
        return "I haven't changed my code, so there's nothing to undo."
    # A few seconds' delay so this reply gets spoken first.
    subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--on-active=6",
                    "systemctl", "--user", "restart", "cyrus"], capture_output=True, timeout=10)
    return f"Undone: {what}. Restarting."
