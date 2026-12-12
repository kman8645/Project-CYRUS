"""How often CYRUS jokes, 0 to 100. Saved, so it stays how you left it."""
from . import config

DEFAULT = 75


def _file():
    return config.DATA_DIR / "humor"


def level():
    try:
        return max(0, min(int(_file().read_text()), 100))
    except (OSError, ValueError):
        return DEFAULT


def set_level(value):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _file().write_text(str(max(0, min(int(value), 100))))
