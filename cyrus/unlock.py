"""Watches the lock screen. When you unlock, asks CYRUS to greet you."""
import os
import subprocess
import time
from pathlib import Path

from . import reminders

GREET_FILE = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "cyrus-greet"
LOCKED, UNLOCKED = 0, 1


def watch(check, on_unlock, pause=lambda: time.sleep(1.5)):
    was_locked = False
    while True:
        state = check()
        if state == LOCKED:
            was_locked = True
        elif state == UNLOCKED and was_locked:
            was_locked = False
            on_unlock()
        pause()


def lock_state():
    return subprocess.run(["omarchy-hyprland-session-locked"], capture_output=True, timeout=10).returncode


def is_locked():
    """True unless the screen is known to be unlocked."""
    try:
        return lock_state() != UNLOCKED
    except (OSError, subprocess.SubprocessError):
        return True


def greet():
    GREET_FILE.touch()
    subprocess.run(["systemctl", "--user", "start", "cyrus"], timeout=30)


if __name__ == "__main__":
    reminders.restore()  # this service starts at login
    watch(lock_state, greet)
