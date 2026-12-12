"""Changes to CYRUS's personality that you asked for. Saved, so they stay until you reset."""
import json

from . import config

MAX_CHANGES = 5


def _file():
    return config.DATA_DIR / "personality.json"


def changes():
    try:
        return [str(c) for c in json.loads(_file().read_text())]
    except (OSError, ValueError, TypeError):
        return []


def _save(items):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(items))


def replace(style):
    """A whole new personality."""
    _save([style[:200]])


def adjust(style):
    """A tweak on top of the current one. The oldest tweaks drop off."""
    _save((changes() + [style[:200]])[-MAX_CHANGES:])


def reset():
    _file().unlink(missing_ok=True)


def prompt():
    if not changes():
        return ""
    return (
        "The user changed your personality. Follow this over the manner, tone and examples described above "
        "(later items win):\n" + "\n".join(f"- {c}" for c in changes()) + "\n"
        "This changes only how you talk. Your tools, tags and safety rules stay exactly the same."
    )
