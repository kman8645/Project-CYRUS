"""Facts CYRUS keeps between conversations, stored in data/memory.json."""
import json

from . import config

LIMIT = 100


def _file():
    return config.DATA_DIR / "memory.json"


def facts():
    try:
        return [str(f) for f in json.loads(_file().read_text())]
    except (OSError, ValueError, TypeError):
        return []


def _save(items):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _keep_broken_file()
    # Written whole then swapped in, so the other side never reads half a file.
    tmp = _file().with_name("memory.json.tmp")
    tmp.write_text(json.dumps(items, indent=1))
    tmp.replace(_file())


def _keep_broken_file():
    """A typo made while editing by hand shouldn't cost every fact: set that file aside."""
    try:
        if isinstance(json.loads(_file().read_text()), list):
            return
    except OSError:
        return
    except ValueError:
        pass
    _file().replace(_file().with_name("memory.json.bak"))


def editable_file():
    """The memory file's path, creating an empty one if there isn't one yet."""
    if not _file().exists():
        _save([])
    return _file()


def add(fact):
    fact = " ".join(fact.split())[:300]
    _save([f for f in facts() if f.lower() != fact.lower()][-(LIMIT - 1):] + [fact])


def forget(about):
    """Remove facts mentioning all the words in `about`. Returns the removed ones."""
    words = [w for w in about.lower().split() if w not in ("my", "the", "that", "about", "is", "a")]
    gone = [f for f in facts() if words and all(w in f.lower() for w in words)]
    _save([f for f in facts() if f not in gone])
    return gone


def about_me():
    """A short profile in data/about-me.txt that you can edit by hand."""
    try:
        return (config.DATA_DIR / "about-me.txt").read_text()[:2000].strip()
    except OSError:
        return ""


def prompt():
    parts = []
    if about_me():
        parts.append("About the user:\n" + about_me())
    if facts():
        parts.append("Things the user asked you to remember:\n" + "\n".join(f"- {f}" for f in facts()))
    return "\n\n".join(parts)
