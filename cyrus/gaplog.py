"""Requests CYRUS could not handle, saved so new plugins can be written for them."""
import json
from datetime import datetime

from . import config, shared


def record(request, error):
    shared.log_event("error", request, error)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    entry = {"time": datetime.now().isoformat(timespec="seconds"), "request": request, "error": error}
    with open(config.DATA_DIR / "gaps.jsonl", "a") as f:
        f.write(json.dumps(entry) + "\n")
