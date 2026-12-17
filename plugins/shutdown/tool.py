"""The router only calls this after the user has said yes."""
import subprocess

from cyrus import platform

COMMANDS = {
    "shut down": ("shutdown", "Shutting down."),
    "shutdown": ("shutdown", "Shutting down."),
    "power off": ("shutdown", "Shutting down."),
    "turn off": ("shutdown", "Shutting down."),
    "restart": ("reboot", "Restarting."),
    "reboot": ("reboot", "Restarting."),
}


def run(action=""):
    if action.lower() not in COMMANDS:
        return "Shut down, or restart?"
    command, reply = COMMANDS[action.lower()]
    # A short delay so CYRUS can finish talking first.
    subprocess.run(
        ["systemd-run", "--user", "--quiet", "--on-active=4", *platform.backend().power_command(command)],
        capture_output=True, timeout=10, check=True,
    )
    return reply
