import subprocess

from cyrus import platform

# The link is typed into the terminal by the user, never taken from speech or Claude.
# No --yes: Omarchy's own checks and questions still apply.
SCRIPT = """
echo "Omarchy plugins can do anything you can, so only add ones you trust."
printf "Paste the plugin's git link, or press Enter to cancel: "
read -r link
case "$link" in
    "") echo "Cancelled." ;;
    https://*|git@*) omarchy plugin add "$link" ;;
    *) echo "That isn't a git link. It should start with https:// or git@" ;;
esac
printf "\\nPress Enter to close."
read -r _
"""


def run():
    if not platform.is_omarchy():
        return "Omarchy plugins only work on Omarchy."
    # uwsm-app gives the terminal its own unit, so it stays open if CYRUS restarts.
    subprocess.Popen(
        [*platform.backend().terminal_command(), "sh", "-c", SCRIPT],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return "I opened a terminal. Paste the plugin's link there."
