"""One Claude Code process kept open, so questions don't wait for it to start.

It costs nothing in tokens while idle. A fresh one replaces it when the
conversation ends, so the context never grows large.
"""
import json
import os
import queue
import subprocess
import tempfile
import threading
import time

from . import config

MAX_TURNS = 20


class Session:
    def __init__(self, system):
        self.system = system
        self.turns = 0
        self.seen = set()  # things the user said that this session already knows
        # An API key in the environment would be billed instead of the subscription.
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        self.process = subprocess.Popen(
            [
                "claude", "-p",
                "--model", config.CLAUDE_CODE_MODEL,
                # With the prompt's "respond immediately", this stops hidden thinking
                # that added 1-2 seconds to replies.
                "--effort", "low",
                "--system-prompt", system,
                # Text answers only: no tools, MCP servers, hooks or project files.
                "--tools", "",
                "--strict-mcp-config",
                "--safe-mode",
                "--no-session-persistence",
                "--input-format", "stream-json",
                "--output-format", "stream-json",
                "--verbose",
            ],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, env=env, cwd=tempfile.gettempdir(),
        )
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.process.stdout:
            self.lines.put(line)
        self.lines.put(None)  # the process ended

    def alive(self):
        return self.process.poll() is None

    def ask(self, message, timeout=60):
        """Send one message and return the reply. Raises RuntimeError on any failure."""
        event = {"type": "user", "message": {"role": "user", "content": message}}
        try:
            self.process.stdin.write(json.dumps(event) + "\n")
            self.process.stdin.flush()
            deadline = time.monotonic() + timeout
            while True:
                line = self.lines.get(timeout=max(0, deadline - time.monotonic()))
                if line is None:
                    raise RuntimeError("Claude Code exited")
                reply = json.loads(line)
                if reply.get("type") == "result":
                    break
        except queue.Empty:
            raise RuntimeError("Claude Code timed out") from None
        except (OSError, ValueError) as e:
            raise RuntimeError(str(e)) from e
        answer = str(reply.get("result", "")).strip()
        if reply.get("is_error") or not answer:
            raise RuntimeError(answer[:300] or "no reply from Claude Code")
        self.turns += 1
        return answer

    def close(self):
        self.process.kill()
        self.process.wait()


_current = None


def get(system, history):
    """The open session, or a new one if it's gone, outdated or the conversation ended."""
    global _current
    s = _current
    if s is None or not s.alive() or s.system != system or s.turns >= MAX_TURNS or (s.turns and not history):
        close()
        _current = Session(system)
    return _current


def close():
    global _current
    if _current is not None:
        _current.close()
        _current = None
