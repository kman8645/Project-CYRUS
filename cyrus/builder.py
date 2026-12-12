"""Has Claude Code draft a new plugin into data/drafts. Nothing here runs the draft."""
import os
import subprocess
import sys
import time

from . import config

INSTRUCTIONS = """You write one plugin for CYRUS, a voice assistant on Omarchy Linux (Hyprland).
Create exactly two files in a new subfolder of the current directory, named with lowercase letters:
<name>/manifest.json and <name>/tool.py.

manifest.json keys: "name" (same as the folder), "description" (one sentence),
"parameters" (object: argument name -> description), "permissions" (non-empty list saying
what it touches, only from: audio, browser, calendar-read, close-windows, compute, display,
drive-read, drive-write, filesystem, install-software, keyboard, launch-apps, mail-read,
media, network, notifications, power-off, screen, screen-read, suspend, system-read,
system-settings, timers, windows, write-code, write-settings), "patterns" (list of Python regexes matched against the whole spoken
sentence, lowercase or not, without trailing punctuation; named groups become arguments).

tool.py defines run(**args) -> str returning a short sentence to be spoken.
Use only the Python standard library. Never use shell=True. Do not delete files, send
messages, spend money, or touch credentials. Validate arguments.

If the request can't be done within these rules (it needs a login or API key, extra
libraries, sending or deleting things, or changing how CYRUS already works), write no
files and reply with only this: CANNOT: <one short, plain sentence telling the user why>"""

TIME_LIMIT = 300


def notify(message):
    subprocess.run(["notify-send", "--urgency=critical", "--", "CYRUS", message], timeout=10)


def say(message):
    """Speak out loud. This runs apart from the main CYRUS, so it loads its own voice."""
    try:
        from .voice import Mouth

        Mouth().say(message)
    except Exception as e:  # no audio is not a reason to lose the draft
        print(f"couldn't speak: {e}")


def fail(reason):
    message = f"I couldn't build that. {reason}"
    notify(message)
    say(message)
    return 1


def why_not(output):
    """The explanation Claude gave for writing nothing."""
    text = " ".join(output.split())
    reason = text.partition("CANNOT:")[2].strip() or text
    return reason[:250] or "Claude Code didn't write anything, and didn't say why."


def open_review():
    """Open a terminal running the review, where you approve or delete the draft."""
    script = 'cd "$1" && "$2" -m cyrus.drafts; printf "\\nPress Enter to close."; read -r _'
    subprocess.Popen(
        ["uwsm-app", "--", "xdg-terminal-exec", "sh", "-c", script, "review", str(config.ROOT), sys.executable],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    ).wait()


def main(request):
    folder = config.DATA_DIR / "drafts" / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    (folder / "request.txt").write_text(request + "\n")
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    try:
        result = subprocess.run(
            [
                "claude", "-p", "--model", "sonnet",
                "--system-prompt", INSTRUCTIONS,
                # It can only write files, and only inside this draft folder.
                "--tools", "Write", "--permission-mode", "acceptEdits",
                "--strict-mcp-config", "--safe-mode", "--no-session-persistence",
            ],
            input=f"Write a plugin for this request: {request}",
            cwd=folder, env=env, capture_output=True, text=True, timeout=TIME_LIMIT, check=True,
        )
    except subprocess.TimeoutExpired:
        return fail("It took more than five minutes, so I gave up. Try asking for something smaller.")
    except subprocess.CalledProcessError as e:
        detail = " ".join((e.stderr or e.stdout or "").split())[:200]
        return fail(f"Claude Code hit an error: {detail or 'no details given'}")
    except OSError:
        return fail("I couldn't start Claude Code.")
    if not list(folder.glob("*/tool.py")):
        return fail(why_not(result.stdout))
    say("Done. Have a look in the terminal.")
    try:
        open_review()
    except OSError:
        notify(f"New tool drafted. To review it, run: cd {config.ROOT} && .venv/bin/python -m cyrus.drafts")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
