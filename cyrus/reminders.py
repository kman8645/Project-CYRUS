"""Timers and reminders. Each one is a systemd timer, so it fires even if CYRUS is off."""
import json
import subprocess
import time
import uuid

from . import config


def _file():
    return config.DATA_DIR / "reminders.json"


def saved():
    try:
        return json.loads(_file().read_text())
    except (OSError, ValueError):
        return []


def pending():
    return sorted((i for i in saved() if i["due"] > time.time() - 60), key=lambda i: i["due"])


def _save(items):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(items))


def _schedule(item):
    subprocess.run(
        [
            "systemd-run", "--user", "--quiet", "--collect",
            f"--unit=cyrus-reminder-{item['id']}",
            f"--on-calendar=@{item['due']}", "--timer-property=AccuracySec=1s",
            f"--working-directory={config.ROOT}", f"--setenv=CYRUS_DATA={config.DATA_DIR}",
            str(config.ROOT / ".venv" / "bin" / "python"), "-m", "cyrus.remind", item["id"],
        ],
        capture_output=True, timeout=10, check=True,
    )


def add(seconds, message):
    item = {"id": uuid.uuid4().hex[:8], "due": int(time.time() + seconds), "message": message}
    _schedule(item)
    _save(saved() + [item])
    return item


def _is_scheduled(item):
    unit = f"cyrus-reminder-{item['id']}.timer"
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit], timeout=10).returncode == 0


def restore():
    """Re-create timers lost in a reboot. Ones that came due while off fire shortly."""
    items = saved()
    for item in items:
        if _is_scheduled(item):
            continue
        if item["due"] < time.time() + 20:
            item["due"] = int(time.time() + 20)
        try:
            _schedule(item)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"Couldn't restore reminder {item['id']}: {e}")
    _save(items)


def take(item_id):
    """Remove and return one reminder."""
    items = saved()
    found = next((i for i in items if i["id"] == item_id), None)
    _save([i for i in items if i["id"] != item_id])
    return found


def cancel_all():
    items = pending()
    for item in items:
        subprocess.run(
            ["systemctl", "--user", "stop", f"cyrus-reminder-{item['id']}.timer"],
            capture_output=True, timeout=10,
        )
    _save([])
    return len(items)
