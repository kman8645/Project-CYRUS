"""Plugin loader: one folder per tool, with manifest.json and tool.py."""
import importlib.util
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import gaplog

REQUIRED = ("name", "description", "parameters", "permissions", "patterns")

# Every permission name a plugin may declare. A plugin must declare at least one, and
# only these. This checks what a plugin says about itself; it is not a sandbox.
PERMISSIONS = {
    "audio", "browser", "calendar-read", "close-windows", "compute", "display",
    "drive-read", "drive-write", "filesystem", "install-software", "keyboard",
    "launch-apps", "mail-read", "media", "network", "notifications", "power-off",
    "screen", "screen-read", "suspend", "system-read", "system-settings", "timers",
    "windows", "write-code", "write-settings",
}


class PermissionDenied(ValueError):
    pass


@dataclass
class Plugin:
    name: str
    description: str
    parameters: dict
    permissions: list
    patterns: list
    run: Callable[..., str]
    confirm: str = ""  # a question to ask before running, for risky tools
    claude: bool = True  # False: only your own words can run it, never Claude
    untrusted_output: bool = False  # replies quote outside content, such as the screen
    private_output: bool = False  # replies are spoken but never kept in the conversation
    prepare: Callable = None  # for risky tools: describes the exact change before asking


def load_plugin(folder: Path) -> Plugin:
    manifest = json.loads((folder / "manifest.json").read_text())
    missing = [key for key in REQUIRED if key not in manifest]
    if missing:
        raise ValueError(f"manifest is missing {', '.join(missing)}")
    declared = manifest["permissions"]
    if not isinstance(declared, list) or not declared:
        raise PermissionDenied("it declares no permissions")
    unknown = [p for p in declared if p not in PERMISSIONS]
    if unknown:
        raise PermissionDenied(f"it declares unknown permissions: {', '.join(map(str, unknown))}")
    spec = importlib.util.spec_from_file_location(f"plugin_{folder.name}", folder / "tool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return Plugin(
        **{key: manifest[key] for key in REQUIRED if key != "patterns"},
        patterns=[re.compile(p, re.IGNORECASE) for p in manifest["patterns"]],
        run=module.run,
        prepare=getattr(module, "prepare", None),
        confirm=manifest.get("confirm", ""),
        claude=manifest.get("claude", True),
        untrusted_output=manifest.get("untrusted_output", False),
        private_output=manifest.get("private_output", False),
    )


def load_all(directory: Path):
    """Return (plugins by name, error messages). A broken plugin never stops CYRUS."""
    plugins, errors = {}, []
    for folder in sorted(directory.iterdir()):
        if not (folder / "manifest.json").exists():
            continue
        try:
            plugin = load_plugin(folder)
            plugins[plugin.name] = plugin
        except PermissionDenied as e:
            message = f"{folder.name}: refused, {e}"
            errors.append(message)
            gaplog.record(f"load plugin {folder.name}", message)
        except Exception as e:
            errors.append(f"{folder.name}: {e}")
    return plugins, errors
