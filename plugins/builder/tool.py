import json
import subprocess
import sys

from cyrus import config


def last_gap():
    try:
        return json.loads((config.DATA_DIR / "gaps.jsonl").read_text().splitlines()[-1])["request"]
    except (OSError, ValueError, KeyError, IndexError):
        return ""


def run(request=""):
    request = request or last_gap()
    if not request:
        return "Change what? Say: change your code so, then what you want."
    # Runs on its own so CYRUS can keep talking while it works.
    subprocess.run(
        [
            "systemd-run", "--user", "--quiet", "--collect", f"--working-directory={config.ROOT}",
            f"--setenv=PATH={__import__('os').environ.get('PATH', '')}",
            f"--setenv=CYRUS_DATA={config.DATA_DIR}",
            sys.executable, "-m", "cyrus.selfedit", request,
        ],
        capture_output=True, timeout=10, check=True,
    )
    return "Drafting that change. I'll show you when it's ready."
