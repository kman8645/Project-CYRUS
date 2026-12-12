"""Keep CYRUS in step with its git origin, so two machines can share one copy of the code.

    plan()   fetch origin and compare, changing nothing
    pull()   fast-forward to origin and restart (voice asks for a yes first)
    push()   send an approved self-change to origin
"""
import os
import subprocess
from collections import namedtuple

from . import config

Plan = namedtuple("Plan", "branch behind ahead subjects")


def git(*args):
    # Never stop to ask for a password: a failed login is just a failure.
    return subprocess.run(["git", "-C", str(config.ROOT), *args], capture_output=True, text=True, errors="replace",
                          timeout=60, check=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).stdout


def plan():
    """Fetch origin and compare. Returns a Plan. Raises ValueError with what to say."""
    try:
        if "origin" not in git("remote").split():
            raise ValueError("There's no origin set up to update from.")
        if git("status", "--porcelain").strip():
            raise ValueError("My folder has changes that aren't saved to git yet, so I won't pull.")
        branch = git("rev-parse", "--abbrev-ref", "HEAD").strip()
        try:
            git("fetch", "--quiet", "origin")
        except (subprocess.SubprocessError, OSError):
            raise ValueError("I couldn't reach origin, so I can't check.") from None
        upstream = f"origin/{branch}"
        ahead, behind = (int(n) for n in git("rev-list", "--left-right", "--count", f"HEAD...{upstream}").split())
        subjects = git("log", "-5", "--format=%s", f"HEAD..{upstream}").splitlines()
    except (subprocess.SubprocessError, OSError):
        raise ValueError("Git wouldn't answer, so I can't check.") from None
    if ahead and behind:
        raise ValueError("My code and origin have both changed, so I can't pull cleanly. Sort that out in a terminal.")
    return Plan(branch, behind, ahead, subjects)


def describe(found):
    count = f"{found.behind} update{'s' if found.behind != 1 else ''}"
    return f"Origin has {count}: {'; '.join(found.subjects)}."


def check():
    """Say whether origin has anything new. Changes nothing."""
    try:
        found = plan()
    except ValueError as e:
        return str(e)
    if found.behind:
        return describe(found)
    unsent = f" I have {found.ahead} change{'s' if found.ahead != 1 else ''} origin doesn't have yet." if found.ahead else ""
    return "I'm up to date." + unsent


def restart():
    # A few seconds' delay so the reply gets spoken first.
    subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--on-active=6",
                    "systemctl", "--user", "restart", "cyrus"], capture_output=True, timeout=10)


def pull():
    """Fast-forward to origin, then restart. Never merges or overwrites anything."""
    try:
        found = plan()
        if not found.behind:
            return "I'm already up to date."
        git("merge", "--ff-only", "--quiet", f"origin/{found.branch}")
    except ValueError as e:
        return str(e)
    except (subprocess.SubprocessError, OSError):
        return "I couldn't pull that cleanly. Nothing changed."
    try:
        restart()
    except (subprocess.SubprocessError, OSError):
        return "Pulled, but I couldn't restart myself. Restart me to use it."
    return f"Pulled {found.behind} update{'s' if found.behind != 1 else ''}. Restarting."


def push():
    """Send the code to origin after an approved change, only if data/auto-push exists.
    Returns a message if it didn't work, else ''."""
    if not (config.DATA_DIR / "auto-push").exists():
        return ""
    try:
        if "origin" not in git("remote").split():
            return ""
        git("push", "--quiet", "origin", "HEAD")
    except (subprocess.SubprocessError, OSError):
        return "I couldn't push that change to origin. It's saved here."
    return ""
