"""Keep CYRUS in step with its git origin, so two machines can share one copy of the code.

    plan()   fetch origin and compare, changing nothing
    pull()   fast-forward to origin and restart (voice asks for a yes first)
    push()   send an approved self-change to origin
"""
import os
import shutil
import subprocess
import time
from collections import namedtuple

from . import config

Plan = namedtuple("Plan", "branch behind ahead subjects public public_subjects", defaults=(0, []))
PUBLIC = "public/master"  # an optional second remote this copy is built on top of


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
        public, public_subjects = 0, []
        if "public" in git("remote").split():
            try:
                git("fetch", "--quiet", "public")
            except (subprocess.SubprocessError, OSError):
                raise ValueError("I couldn't reach public, so I can't check.") from None
            public = int(git("rev-list", "--count", f"HEAD..{PUBLIC}"))
            public_subjects = git("log", "-5", "--format=%s", f"HEAD..{PUBLIC}").splitlines()
    except (subprocess.SubprocessError, OSError):
        raise ValueError("Git wouldn't answer, so I can't check.") from None
    if ahead and behind:
        raise ValueError("My code and origin have both changed, so I can't pull cleanly. Sort that out in a terminal.")
    return Plan(branch, behind, ahead, subjects, public, public_subjects)


def describe(found):
    parts = []
    if found.behind:
        parts.append(f"Origin has {found.behind} update{'s' if found.behind != 1 else ''}: {'; '.join(found.subjects)}.")
    if found.public:
        parts.append(f"Public has {found.public} update{'s' if found.public != 1 else ''}: "
                     f"{'; '.join(found.public_subjects)}.")
    return " ".join(parts) or f"Origin has {found.behind} updates: ."


def check():
    """Say whether origin has anything new. Changes nothing."""
    try:
        found = plan()
    except ValueError as e:
        return str(e)
    if found.behind or found.public:
        return describe(found)
    unsent = f" I have {found.ahead} change{'s' if found.ahead != 1 else ''} origin doesn't have yet." if found.ahead else ""
    return "I'm up to date." + unsent


def set_pending(count):
    """Tell the bar widgets how many updates are waiting (0 clears the badge)."""
    try:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        (config.DATA_DIR / "update-pending").write_text(f"{count}\n")
    except OSError:
        pass


def notify_if_new():
    """Fetch and compare (changes nothing), record the count, and notify once per distinct set of new commits.
    Silent if anything fails or there's nothing new."""
    try:
        found = plan()
        count = found.behind + found.public
        set_pending(count)
        if not count:
            return
        heads = [git("rev-parse", f"origin/{found.branch}").strip()]
        if found.public:
            heads.append(git("rev-parse", PUBLIC).strip())
        key = " ".join(heads)
        seen = config.DATA_DIR / "update-notified"
        if seen.exists() and seen.read_text().strip() == key:
            return
        if not shutil.which("notify-send"):
            return
        subprocess.run(["notify-send", "CYRUS", f"CYRUS has {count} update{'s' if count != 1 else ''}. Say update yourself."],
                       capture_output=True, timeout=10)
        seen.write_text(f"{key}\n")
    except (ValueError, subprocess.SubprocessError, OSError):
        pass


def watch(first_delay=60, every=6 * 3600):
    """Check shortly after starting, then every few hours. Runs forever; start it in a daemon thread."""
    time.sleep(first_delay)
    while True:
        notify_if_new()
        time.sleep(every)


def restart():
    # A few seconds' delay so the reply gets spoken first.
    subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--on-active=6",
                    "systemctl", "--user", "restart", "cyrus"], capture_output=True, timeout=10)


def pull():
    """Fast-forward to origin, then (if there's a public remote) merge public/master, then restart.
    Never forces or overwrites anything; a conflicting public merge is aborted."""
    note = ""
    try:
        found = plan()
        if not found.behind and not found.public:
            return "I'm already up to date."
        if found.behind:
            git("merge", "--ff-only", "--quiet", f"origin/{found.branch}")
    except ValueError as e:
        return str(e)
    except (subprocess.SubprocessError, OSError):
        return "I couldn't pull that cleanly. Nothing changed."
    if found.public:
        try:
            git("merge", "--no-edit", "--quiet", PUBLIC)
            note = f" Merged {found.public} from public: {'; '.join(found.public_subjects)}."
        except (subprocess.SubprocessError, OSError):
            try:
                git("merge", "--abort")
            except (subprocess.SubprocessError, OSError):
                pass
            if not found.behind:
                return "Merging public conflicted, so I aborted the merge. Nothing changed."
            note = " Merging public conflicted, so I aborted that merge."
    done = f"Pulled {found.behind} update{'s' if found.behind != 1 else ''}." if found.behind else ""
    set_pending(0)
    try:
        restart()
    except (subprocess.SubprocessError, OSError):
        return f"{done}{note} I couldn't restart myself. Restart me to use it.".strip()
    return f"{done}{note} Restarting.".strip()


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
