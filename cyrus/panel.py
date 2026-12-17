"""What the control panel widget runs. Only the fixed choices below, nothing free-form.

    python -m cyrus.panel state
    python -m cyrus.panel humor 50
    python -m cyrus.panel swearing off
    python -m cyrus.panel personality pirate
    python -m cyrus.panel tool weather
    python -m cyrus.panel edit memory
"""
import json
import sys
import time

from . import config, desktop, humor, memory, personality, platform, selfedit, swearing
from .plugins import load_plugin

PERSONALITIES = {
    "cheerful": "Be more cheerful.",
    "serious": "Be more serious, with no jokes.",
    "pirate": "like a pirate",
    "butler": "like a very formal butler",
}
# Button name: (plugin, arguments). Nothing here changes anything.
TOOLS = {
    "briefing": ("briefing", {}),
    "weather": ("weather", {}),
    "battery": ("system", {"what": "battery"}),
    "reminders": ("reminders", {"action": "list"}),
}


def state():
    changes = personality.changes()
    mode = "normal" if not changes else "custom"
    for name, style in PERSONALITIES.items():
        if changes == [style]:
            mode = name
    draft = selfedit.drafting()
    drafting = {"elapsed": max(0, int(time.time() - draft["started"])), "request": draft["request"]} if draft else False
    return {"humor": humor.level(), "swearing": swearing.enabled(), "personality": mode, "drafting": drafting,
            "ready": (config.DATA_DIR / "draft-ready").exists()}


def run_tool(name):
    plugin, args = TOOLS[name]
    try:
        return load_plugin(config.PLUGIN_DIR / plugin).run(**args)
    except Exception:
        return f"{name} failed."


def edit_memory():
    """Open the memory file in the default text editor."""
    try:
        desktop.spawn(platform.backend().editor_command(memory.editable_file()))
    except OSError:
        return "Couldn't open the memory file."
    return "Opening the memory file."


def main(args):
    match args:
        case ["state"]:
            pass
        case ["humor", value] if value.isdigit():
            humor.set_level(value)
        case ["swearing", ("on" | "off") as value]:
            swearing.set_enabled(value == "on")
        case ["personality", "normal"]:
            personality.reset()
        case ["personality", name] if name in PERSONALITIES:
            personality.replace(PERSONALITIES[name])
        case ["tool", name] if name in TOOLS:
            print(run_tool(name))
            return 0
        case ["edit", "memory"]:
            print(edit_memory())
            return 0
        case _:
            print("Unknown panel command.", file=sys.stderr)
            return 1
    print(json.dumps(state()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
