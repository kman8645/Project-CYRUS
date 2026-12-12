"""Run by a systemd timer when a reminder is due."""
import subprocess
import sys

from . import reminders


def main(item_id):
    item = reminders.take(item_id)
    if not item:
        return
    text = f"Reminder: {item['message']}." if item["message"] else "Timer's done."
    subprocess.run(["notify-send", "--urgency=critical", "--", "CYRUS", text], timeout=10)
    from .voice import Mouth

    Mouth().say(text)


if __name__ == "__main__":
    main(sys.argv[1])
